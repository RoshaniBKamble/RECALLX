"""Teams: workspaces, memberships, email invitations and role management.

Grant rules (a principal can only grant roles below its own):
  owner -> admin | engineer | viewer     admin -> engineer | viewer
The owner role is never grantable and the owner can never be demoted or removed.
Non-members get 404 for every team route; members lacking a permission get 403.
"""
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from deps import PERMS, ROLE_RANK, Principal, _clerk_profile, current_user, invalidate_principal, principal
from lib.audit import audit
from lib.pg import get_session
from models.schemas import (AuditOut, CloseRequest, CloseTeamOut, CurrentWorkspace, InviteCreate, InviteOut, MemberOut,
                            RoleUpdate, TeamCreate, TeamDetail, TransferRequest, WorkspacesOut, WorkspaceTeam)
from models.tables import AuditLog, Incident, MemoryEvent, Team, TeamInvite, TeamMember, User
from services import hindsight

router = APIRouter(tags=["teams"])
log = logging.getLogger("recallx.authz")


def can_grant(actor_role: str, target_role: str) -> bool:
    return target_role != "owner" and ROLE_RANK[target_role] < ROLE_RANK[actor_role]


async def team_membership(db: AsyncSession, user: User, team_id: str) -> TeamMember:
    m = await db.get(TeamMember, (team_id, user.id))
    if not m:
        raise HTTPException(status_code=404, detail="Team not found")
    return m


async def _active_team(db: AsyncSession, team_id: str) -> Team:
    team = await db.get(Team, team_id)
    if team.status != "active":
        raise HTTPException(status_code=409, detail="This team is closed — it is a read-only archive")
    return team


def _need(m: TeamMember, perm: str) -> None:
    if perm not in PERMS.get(m.role, set()):
        log.info("deny user=%s team=%s role=%s perm=%s", m.user_id, m.team_id, m.role, perm)
        raise HTTPException(status_code=403, detail=f"Your role ({m.role}) cannot perform this action")


async def _accept_pending_invites(db: AsyncSession, user: User) -> list[str]:
    """Join teams whose pending invite matches the user's VERIFIED Clerk email (team context comes from the invite row)."""
    if not user.email:
        prof = await _clerk_profile(user.id)
        if prof.get("email"):
            row = await db.get(User, user.id)  # reload in the write session
            row.email = user.email = prof["email"]
            await db.commit()
    if not user.email:
        return []
    pending = (await db.scalars(select(TeamInvite).where(TeamInvite.email == user.email.lower(),
                                                         TeamInvite.status == "pending"))).all()
    if not pending:
        return []
    prof = await _clerk_profile(user.id)  # re-confirm the address is still the verified primary email
    if prof.get("email") != user.email.lower():
        return []
    joined = []
    for inv in pending:
        if not await db.get(TeamMember, (inv.team_id, user.id)):
            db.add(TeamMember(team_id=inv.team_id, user_id=user.id, role=inv.role))
            team = await db.get(Team, inv.team_id)
            joined.append(team.name if team else inv.team_id)
            audit(db, team_id=inv.team_id, actor_id=user.id, action="invite.accepted", target_type="invite",
                  target_id=inv.id, detail={"role": inv.role})
            log.info("invite accepted user=%s team=%s role=%s", user.id, inv.team_id, inv.role)
        inv.status, inv.accepted_at = "accepted", datetime.now(timezone.utc)
    await db.commit()
    invalidate_principal(user.id)
    return joined


@router.get("/workspaces", response_model=WorkspacesOut)
async def workspaces(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    joined = await _accept_pending_invites(db, user)
    counts = select(TeamMember.team_id, func.count().label("n")).group_by(TeamMember.team_id).subquery()
    rows = (await db.execute(
        select(Team.id, Team.name, TeamMember.role, counts.c.n, Team.status)
        .join(TeamMember, TeamMember.team_id == Team.id).join(counts, counts.c.team_id == Team.id)
        .where(TeamMember.user_id == user.id).order_by(Team.name))).all()
    return WorkspacesOut(teams=[WorkspaceTeam(id=i, name=n, role=r, member_count=c, status=st) for i, n, r, c, st in rows],
                         joined=joined)


@router.get("/workspace", response_model=CurrentWorkspace)
async def current_workspace(p: Principal = Depends(principal)):
    return CurrentWorkspace(workspace=p.team_id or "personal", team_name=p.team_name, role=p.role,
                            permissions=sorted(p.permissions), closed=p.closed)


@router.post("/teams", response_model=WorkspaceTeam, status_code=201)
async def create_team(body: TeamCreate, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    team = Team(name=body.name.strip(), created_by=user.id)
    db.add(team)
    await db.flush()
    db.add(TeamMember(team_id=team.id, user_id=user.id, role="owner"))
    audit(db, team_id=team.id, actor_id=user.id, action="team.created", target_type="team", target_id=team.id,
          detail={"name": team.name})
    await db.commit()
    log.info("team created id=%s owner=%s", team.id, user.id)
    return WorkspaceTeam(id=team.id, name=team.name, role="owner", member_count=1)


@router.get("/teams/{team_id}", response_model=TeamDetail)
async def team_detail(team_id: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    me = await team_membership(db, user, team_id)
    team = await db.get(Team, team_id)
    rows = (await db.execute(select(TeamMember, User).join(User, User.id == TeamMember.user_id)
                             .where(TeamMember.team_id == team_id))).all()
    members = sorted([MemberOut(user_id=u.id, display_name=u.display_name, email=u.email, role=m.role, joined_at=m.created_at)
                      for m, u in rows], key=lambda x: (-ROLE_RANK[x.role], x.display_name.lower()))
    invites = []
    if "team:invite" in PERMS[me.role]:
        invites = (await db.scalars(select(TeamInvite).where(TeamInvite.team_id == team_id, TeamInvite.status == "pending")
                                    .order_by(TeamInvite.created_at.desc()))).all()
    return TeamDetail(id=team.id, name=team.name, status=team.status, closed_at=team.closed_at, my_role=me.role, members=members,
                      invites=[InviteOut.model_validate(i) for i in invites])


@router.post("/teams/{team_id}/invites", response_model=InviteOut, status_code=201)
async def invite(team_id: str, body: InviteCreate, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    me = await team_membership(db, user, team_id)
    _need(me, "team:invite")
    await _active_team(db, team_id)
    if not can_grant(me.role, body.role):
        raise HTTPException(status_code=403, detail=f"A {me.role} cannot invite someone as {body.role}")
    email = body.email.strip().lower()
    already = await db.scalar(select(TeamMember).join(User, User.id == TeamMember.user_id)
                              .where(TeamMember.team_id == team_id, func.lower(User.email) == email))
    if already:
        raise HTTPException(status_code=409, detail="That person is already a member of this team")
    if await db.scalar(select(TeamInvite).where(TeamInvite.team_id == team_id, TeamInvite.email == email,
                                                TeamInvite.status == "pending")):
        raise HTTPException(status_code=409, detail="An invite for that email is already pending")
    inv = TeamInvite(team_id=team_id, email=email, role=body.role, invited_by=user.id, status="pending")
    db.add(inv)
    await db.flush()
    audit(db, team_id=team_id, actor_id=user.id, action="invite.created", target_type="invite", target_id=inv.id,
          detail={"email": email, "role": body.role})
    await db.commit()
    log.info("invite created team=%s by=%s role=%s", team_id, user.id, body.role)
    return inv


@router.delete("/teams/{team_id}/invites/{invite_id}", status_code=204)
async def revoke_invite(team_id: str, invite_id: str, user: User = Depends(current_user),
                        db: AsyncSession = Depends(get_session)):
    me = await team_membership(db, user, team_id)
    _need(me, "team:invite")
    inv = await db.scalar(select(TeamInvite).where(TeamInvite.id == invite_id, TeamInvite.team_id == team_id,
                                                   TeamInvite.status == "pending"))
    if not inv:
        raise HTTPException(status_code=404, detail="Invite not found")
    if not can_grant(me.role, inv.role):
        raise HTTPException(status_code=403, detail=f"A {me.role} cannot revoke a {inv.role} invite")
    inv.status = "revoked"
    audit(db, team_id=team_id, actor_id=user.id, action="invite.revoked", target_type="invite", target_id=inv.id,
          detail={"email": inv.email, "role": inv.role})
    await db.commit()
    return Response(status_code=204)


async def _target(db: AsyncSession, me: TeamMember, team_id: str, user_id: str) -> TeamMember:
    target = await db.get(TeamMember, (team_id, user_id))
    if not target:
        raise HTTPException(status_code=404, detail="Member not found")
    if target.user_id == me.user_id:
        raise HTTPException(status_code=403, detail="You cannot change your own role")
    if not (ROLE_RANK[target.role] < ROLE_RANK[me.role]):
        raise HTTPException(status_code=403, detail=f"A {me.role} cannot manage a {target.role}")
    return target


@router.patch("/teams/{team_id}/members/{user_id}", response_model=MemberOut)
async def change_role(team_id: str, user_id: str, body: RoleUpdate, user: User = Depends(current_user),
                      db: AsyncSession = Depends(get_session)):
    me = await team_membership(db, user, team_id)
    _need(me, "team:manage")
    await _active_team(db, team_id)
    target = await _target(db, me, team_id, user_id)
    if not can_grant(me.role, body.role):
        raise HTTPException(status_code=403, detail=f"A {me.role} cannot grant the {body.role} role")
    old_role, target.role = target.role, body.role
    audit(db, team_id=team_id, actor_id=user.id, action="member.role_changed", target_type="user", target_id=user_id,
          detail={"from": old_role, "to": body.role})
    await db.commit()
    invalidate_principal(user_id)  # takes effect on the member's next request
    log.info("role changed team=%s target=%s role=%s by=%s", team_id, user_id, body.role, user.id)
    u = await db.get(User, user_id)
    return MemberOut(user_id=u.id, display_name=u.display_name, email=u.email, role=target.role, joined_at=target.created_at)


@router.delete("/teams/{team_id}/members/{user_id}", status_code=204)
async def remove_member(team_id: str, user_id: str, user: User = Depends(current_user),
                        db: AsyncSession = Depends(get_session)):
    me = await team_membership(db, user, team_id)
    if user_id == user.id:  # leaving the team
        if me.role == "owner":
            raise HTTPException(status_code=403, detail="The owner cannot leave the team")
        target = me
    else:
        _need(me, "team:manage")
        target = await _target(db, me, team_id, user_id)
    audit(db, team_id=team_id, actor_id=user.id, action="member.left" if user_id == user.id else "member.removed",
          target_type="user", target_id=user_id, detail={"role": target.role})
    await db.delete(target)
    await db.commit()
    invalidate_principal(user_id)
    log.info("member removed team=%s target=%s by=%s", team_id, user_id, user.id)
    return Response(status_code=204)


@router.post("/teams/{team_id}/transfer", response_model=TeamDetail)
async def transfer_ownership(team_id: str, body: TransferRequest, user: User = Depends(current_user),
                             db: AsyncSession = Depends(get_session)):
    """Owner hands the team to an existing admin. The old owner becomes an admin. Requires typing the team name."""
    me = await team_membership(db, user, team_id)
    if me.role != "owner":
        raise HTTPException(status_code=403, detail="Only the team owner can transfer ownership")
    team = await _active_team(db, team_id)
    if body.confirm_name.strip() != team.name:
        raise HTTPException(status_code=400, detail="Confirmation does not match the team name")
    target = await db.get(TeamMember, (team_id, body.new_owner_id))
    if not target or target.user_id == user.id:
        raise HTTPException(status_code=404, detail="Member not found")
    if target.role != "admin":
        raise HTTPException(status_code=400, detail="Ownership can only be transferred to an admin")
    target.role, me.role = "owner", "admin"
    audit(db, team_id=team_id, actor_id=user.id, action="team.ownership_transferred", target_type="user",
          target_id=target.user_id, detail={"previous_owner": user.id, "previous_owner_new_role": "admin"})
    await db.commit()
    invalidate_principal(user.id)
    invalidate_principal(target.user_id)
    return await team_detail(team_id, user, db)


async def _team_documents(db: AsyncSession, team_id: str) -> set[str]:
    """Every Hindsight document carrying this team's tag: our retain log plus Hindsight's own tag index."""
    docs = set((await db.scalars(select(MemoryEvent.document_id).where(
        MemoryEvent.team_id == team_id, MemoryEvent.operation == "retain", MemoryEvent.status == "success",
        MemoryEvent.document_id.is_not(None)))).all())
    docs |= set(await hindsight.list_document_ids(tag=hindsight.scope_tag("", team_id)))
    return docs


@router.post("/teams/{team_id}/close", response_model=CloseTeamOut)
async def close_team(team_id: str, body: CloseRequest, user: User = Depends(current_user),
                     db: AsyncSession = Depends(get_session)):
    """Delete ONLY this team's shared Hindsight memory and freeze its incidents as a read-only archive.

    Personal memories (tag user:*) and other teams (tag team:<other>) are never touched: deletion targets
    documents tagged exactly team:<this id>. If any deletion fails the team stays active so the owner can retry.
    """
    me = await team_membership(db, user, team_id)
    if me.role != "owner":
        raise HTTPException(status_code=403, detail="Only the team owner can close the team")
    team = await _active_team(db, team_id)
    if body.confirm_name.strip() != team.name:
        raise HTTPException(status_code=400, detail="Confirmation does not match the team name")
    try:
        docs = await _team_documents(db, team_id)
    except hindsight.HindsightError as exc:
        raise HTTPException(status_code=502, detail=f"Could not list team memory: {exc}")
    failures: list[str] = []
    deleted = 0
    for doc in sorted(docs):
        if await hindsight.delete_document(db, owner_id=user.id, team_id=team_id, document_id=doc):
            deleted += 1
        else:
            failures.append(doc)
    try:
        remaining = await hindsight.count_units(tag=hindsight.scope_tag("", team_id))
    except hindsight.HindsightError:
        remaining = -1
    n_inc = await db.scalar(select(func.count()).select_from(Incident).where(Incident.team_id == team_id)) or 0
    detail = {"documents_found": len(docs), "documents_deleted": deleted, "delete_failures": failures,
              "remaining_memory_units": remaining, "incidents_archived": n_inc}
    if failures or remaining != 0:
        audit(db, team_id=team_id, actor_id=user.id, action="team.close_failed", target_type="team", target_id=team_id,
              detail=detail)
        await db.commit()
        raise HTTPException(status_code=502, detail=(
            f"Team memory was not fully removed ({deleted}/{len(docs)} documents deleted, "
            f"{remaining} memory units still tagged to the team). The team stays active — retry closing."))
    team.status, team.closed_at, team.closed_by = "closed", datetime.now(timezone.utc), user.id
    for inv in (await db.scalars(select(TeamInvite).where(TeamInvite.team_id == team_id, TeamInvite.status == "pending"))).all():
        inv.status = "revoked"
    audit(db, team_id=team_id, actor_id=user.id, action="team.closed", target_type="team", target_id=team_id, detail=detail)
    await db.commit()
    for uid in (await db.scalars(select(TeamMember.user_id).where(TeamMember.team_id == team_id))).all():
        invalidate_principal(uid)
    return CloseTeamOut(team_id=team_id, status="closed", **detail)


@router.get("/teams/{team_id}/audit", response_model=list[AuditOut])
async def team_audit(team_id: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    me = await team_membership(db, user, team_id)
    if me.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only owners and admins can read the audit log")
    rows = (await db.execute(select(AuditLog, User.display_name).outerjoin(User, User.id == AuditLog.actor_id)
                             .where(AuditLog.team_id == team_id).order_by(AuditLog.created_at.desc()).limit(200))).all()
    out = []
    for a, name in rows:
        o = AuditOut.model_validate(a)
        o.actor_name = name
        out.append(o)
    return out
