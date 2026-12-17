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
from lib.pg import get_session
from models.schemas import (CurrentWorkspace, InviteCreate, InviteOut, MemberOut, RoleUpdate, TeamCreate, TeamDetail,
                            WorkspacesOut, WorkspaceTeam)
from models.tables import Team, TeamInvite, TeamMember, User

router = APIRouter(tags=["teams"])
log = logging.getLogger("recallx.authz")


def can_grant(actor_role: str, target_role: str) -> bool:
    return target_role != "owner" and ROLE_RANK[target_role] < ROLE_RANK[actor_role]


async def team_membership(db: AsyncSession, user: User, team_id: str) -> TeamMember:
    m = await db.get(TeamMember, (team_id, user.id))
    if not m:
        raise HTTPException(status_code=404, detail="Team not found")
    return m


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
        select(Team.id, Team.name, TeamMember.role, counts.c.n)
        .join(TeamMember, TeamMember.team_id == Team.id).join(counts, counts.c.team_id == Team.id)
        .where(TeamMember.user_id == user.id).order_by(Team.name))).all()
    return WorkspacesOut(teams=[WorkspaceTeam(id=i, name=n, role=r, member_count=c) for i, n, r, c in rows], joined=joined)


@router.get("/workspace", response_model=CurrentWorkspace)
async def current_workspace(p: Principal = Depends(principal)):
    return CurrentWorkspace(workspace=p.team_id or "personal", team_name=p.team_name, role=p.role,
                            permissions=sorted(PERMS[p.role]))


@router.post("/teams", response_model=WorkspaceTeam, status_code=201)
async def create_team(body: TeamCreate, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    team = Team(name=body.name.strip(), created_by=user.id)
    db.add(team)
    await db.flush()
    db.add(TeamMember(team_id=team.id, user_id=user.id, role="owner"))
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
    return TeamDetail(id=team.id, name=team.name, my_role=me.role, members=members,
                      invites=[InviteOut.model_validate(i) for i in invites])


@router.post("/teams/{team_id}/invites", response_model=InviteOut, status_code=201)
async def invite(team_id: str, body: InviteCreate, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    me = await team_membership(db, user, team_id)
    _need(me, "team:invite")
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
    target = await _target(db, me, team_id, user_id)
    if not can_grant(me.role, body.role):
        raise HTTPException(status_code=403, detail=f"A {me.role} cannot grant the {body.role} role")
    target.role = body.role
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
    await db.delete(target)
    await db.commit()
    invalidate_principal(user_id)
    log.info("member removed team=%s target=%s by=%s", team_id, user_id, user.id)
    return Response(status_code=204)
