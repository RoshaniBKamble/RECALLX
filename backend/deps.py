"""Request dependencies: the signed-in user, the active workspace principal, permissions and AI rate limiting.

Authorization model (RBAC + workspace scope):
  * A workspace is either the caller's PERSONAL space (private to them) or a TEAM they belong to.
  * The active workspace comes from the `X-Workspace` header ("personal" or a team id) and is
    validated against the caller's membership in PostgreSQL — never trusted from the client.
  * Role is a property of the (user, team) membership. In the personal space the caller is owner.
  * Every route declares the permission it needs via `require(...)`; unknown permissions deny.
  * Rows outside the workspace are NOT_VISIBLE (404); visible rows the role may not act on are FORBIDDEN (403).
"""
import logging
import os
import time
from collections import defaultdict, deque
from dataclasses import dataclass

import httpx
from fastapi import Depends, HTTPException, Request
from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from clerk_auth import require_user
from lib import cache
from lib.pg import get_read_session, get_session
from models.tables import Team, TeamMember, User

log = logging.getLogger("recallx.authz")

ROLES = ("owner", "admin", "engineer", "viewer")
ROLE_RANK = {"viewer": 0, "engineer": 1, "admin": 2, "owner": 3}
_READ = {"incident:read", "memory:recall"}
_WORK = _READ | {"incident:write", "incident:delete_own", "ai:use", "resolution:record", "demo:run"}
PERMS: dict[str, set[str]] = {
    "viewer": _READ,
    "engineer": _WORK,
    "admin": _WORK | {"incident:delete_any", "team:invite", "team:manage"},
    "owner": _WORK | {"incident:delete_any", "team:invite", "team:manage"},
}


async def _clerk_profile(user_id: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get(f"https://api.clerk.com/v1/users/{user_id}", headers={
                "Authorization": f"Bearer {os.environ.get('CLERK_SECRET_KEY', '')}", "User-Agent": "recallx"})
        if r.status_code != 200:
            return {}
        d = r.json()
        primary = next((e for e in d.get("email_addresses", []) if e.get("id") == d.get("primary_email_address_id")), None)
        verified = bool(primary and (primary.get("verification") or {}).get("status") == "verified")
        email = primary["email_address"] if primary else None
        name = " ".join(x for x in [d.get("first_name"), d.get("last_name")] if x)
        return {"email": email.lower() if email and verified else None,
                "display_name": name or (email.split("@")[0] if email else "")}
    except httpx.HTTPError:
        return {}


async def _provision(db: AsyncSession, user_id: str) -> User:
    prof = await _clerk_profile(user_id)
    user = User(id=user_id, email=prof.get("email"), display_name=prof.get("display_name") or "Engineer")
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:  # concurrent first request created it
        await db.rollback()
        user = await db.get(User, user_id)
    log.info("user provisioned id=%s", user_id)
    return user


async def current_user(auth: dict = Depends(require_user), db: AsyncSession = Depends(get_read_session)) -> User:
    user = await db.get(User, auth["user_id"])
    return user or await _provision(db, auth["user_id"])


ARCHIVE_PERMS = {"incident:read"}  # a closed team is a read-only archive (its shared memory is deleted)


@dataclass(frozen=True)
class Principal:
    user: User
    team_id: str | None  # None = personal workspace
    team_name: str | None
    role: str
    closed: bool = False

    @property
    def scope_key(self) -> str:
        return cache.scope_key(self.user.id, self.team_id)

    @property
    def permissions(self) -> set[str]:
        perms = PERMS.get(self.role, set())
        return perms & ARCHIVE_PERMS if self.closed else perms

    def can(self, perm: str) -> bool:
        return perm in self.permissions


# Principal cache: (user_id, workspace) -> (expires, user, team_id, team_name, role). Every membership
# mutation calls invalidate_principal(), so role changes and removals take effect on the next request.
_principals: dict[tuple[str, str], tuple] = {}
_PRINCIPAL_TTL = 30.0


def invalidate_principal(user_id: str) -> None:
    for k in [k for k in _principals if k[0] == user_id]:
        _principals.pop(k, None)


async def principal(request: Request, auth: dict = Depends(require_user),
                    db: AsyncSession = Depends(get_read_session)) -> Principal:
    uid = auth["user_id"]
    ws = (request.headers.get("x-workspace") or "personal").strip()[:64]
    hit = _principals.get((uid, ws))
    if hit and hit[0] > time.monotonic():
        return Principal(hit[1], hit[2], hit[3], hit[4], hit[5])
    if ws == "personal":
        user = await db.get(User, uid) or await _provision(db, uid)
        p = Principal(user, None, None, "owner")
    else:
        # one round trip: user + membership + team, re-derived from PostgreSQL
        row = (await db.execute(
            select(User, TeamMember.role, Team.name, Team.status)
            .outerjoin(TeamMember, and_(TeamMember.user_id == User.id, TeamMember.team_id == ws))
            .outerjoin(Team, Team.id == TeamMember.team_id)
            .where(User.id == uid))).first()
        if not row:
            await _provision(db, uid)
            row = (None, None, None, None)
        if not row[1]:
            log.info("deny workspace user=%s team=%s reason=not_member", uid, ws)
            raise HTTPException(status_code=404, detail="Workspace not found")
        p = Principal(row[0], ws, row[2], row[1], row[3] == "closed")
    _principals[(uid, ws)] = (time.monotonic() + _PRINCIPAL_TTL, p.user, p.team_id, p.team_name, p.role, p.closed)
    return p


def require(perm: str):
    async def dep(p: Principal = Depends(principal)) -> Principal:
        if not p.can(perm):
            log.info("deny user=%s team=%s role=%s perm=%s", p.user.id, p.team_id, p.role, perm)
            if p.closed:
                raise HTTPException(status_code=403, detail="This team is closed — its incidents are a read-only archive")
            raise HTTPException(status_code=403, detail=f"Your role ({p.role}) cannot perform this action")
        return p
    return dep


def in_scope(model, p: Principal):
    """SQL predicate restricting `model` rows to the principal's active workspace."""
    if p.team_id:
        return model.team_id == p.team_id
    return and_(model.team_id.is_(None), model.owner_id == p.user.id)


_WINDOW = 60.0
_LIMIT = int(os.environ.get("AI_RATE_LIMIT_PER_MIN", "12"))
_hits: dict[str, deque] = defaultdict(deque)


def ai_rate_limit(p: Principal = Depends(require("ai:use"))) -> Principal:
    now = time.monotonic()
    q = _hits[p.user.id]
    while q and now - q[0] > _WINDOW:
        q.popleft()
    if len(q) >= _LIMIT:
        raise HTTPException(status_code=429, detail="Too many AI requests — wait a minute and retry")
    q.append(now)
    return p
