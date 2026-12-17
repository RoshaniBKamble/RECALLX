"""Memory Explorer, analytics, profile/settings, system status and guided demo."""
from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from deps import ai_rate_limit, current_user
from lib.pg import get_session
from models.schemas import (ActivityOut, AnalyticsOut, CountItem, DemoState, IncidentCreate, IncidentOut,
                            InvestigationOut, MemoryEventOut, MemoryStatus, ModeStats, RecallRequest, RecallResponse,
                            ReflectRequest, ReflectResponse, ResolutionOut, ServiceStatus, SystemStatus, TrendPoint,
                            UserOut, UserUpdate)
from models.tables import Incident, Investigation, MemoryEvent, ResolutionAttempt, User
from routers.incidents import create_incident_row
from services import agent, hindsight
from services.demo_data import SCENARIOS

router = APIRouter()


# ---------------- profile & settings ----------------
@router.get("/me", response_model=UserOut, tags=["users"])
async def me(user: User = Depends(current_user)):
    return user


@router.patch("/me", response_model=UserOut, tags=["users"])
async def update_me(body: UserUpdate, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(user, k, v)
    db.add(user)
    await db.commit()
    return user


@router.get("/me/activity", response_model=ActivityOut, tags=["users"])
async def activity(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    async def count(stmt):
        return await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    ev = select(MemoryEvent).where(MemoryEvent.owner_id == user.id, MemoryEvent.status == "success")
    return ActivityOut(
        incidents=await count(select(Incident).where(Incident.owner_id == user.id)),
        investigations=await count(select(Investigation).where(Investigation.owner_id == user.id)),
        resolutions_verified=await count(select(ResolutionAttempt).where(
            ResolutionAttempt.owner_id == user.id, ResolutionAttempt.outcome == "verified_success")),
        memories_retained=await count(ev.where(MemoryEvent.operation == "retain")),
        recalls=await count(ev.where(MemoryEvent.operation == "recall")),
        reflections=await count(ev.where(MemoryEvent.operation == "reflect")),
    )


# ---------------- memory explorer ----------------
@router.get("/memory/events", response_model=list[MemoryEventOut], tags=["memory"])
async def memory_events(operation: str | None = None, incident_id: str | None = None, limit: int = Query(100, le=300),
                        user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    stmt = select(MemoryEvent).where(MemoryEvent.owner_id == user.id)
    if operation:
        stmt = stmt.where(MemoryEvent.operation == operation)
    if incident_id:
        stmt = stmt.where(MemoryEvent.incident_id == incident_id)
    return (await db.scalars(stmt.order_by(MemoryEvent.created_at.desc()).limit(limit))).all()


@router.post("/memory/recall", response_model=RecallResponse, tags=["memory"])
async def memory_recall(body: RecallRequest, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    try:
        results = await hindsight.recall(db, owner_id=user.id, query=body.query, budget=body.budget, purpose="explorer")
    except hindsight.HindsightError as exc:
        await db.commit()
        raise HTTPException(status_code=502, detail=str(exc))
    ev = await db.scalar(select(MemoryEvent).where(MemoryEvent.owner_id == user.id)
                         .order_by(MemoryEvent.created_at.desc()).limit(1))
    await db.commit()
    return RecallResponse(results=results, event_id=ev.id if ev else None)


@router.post("/memory/reflect", response_model=ReflectResponse, tags=["memory"])
async def memory_reflect(body: ReflectRequest, user: User = Depends(ai_rate_limit), db: AsyncSession = Depends(get_session)):
    try:
        out = await hindsight.reflect(db, owner_id=user.id, query=body.query, budget=body.budget)
    except hindsight.HindsightError as exc:
        await db.commit()
        raise HTTPException(status_code=502, detail=str(exc))
    await db.commit()
    return ReflectResponse(text=out["text"], based_on=out["based_on"])


@router.get("/memory/status", response_model=MemoryStatus, tags=["memory"])
async def memory_status(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    ping = await hindsight.ping()
    rows = (await db.execute(select(MemoryEvent.operation, MemoryEvent.status, func.count()).where(
        MemoryEvent.owner_id == user.id).group_by(MemoryEvent.operation, MemoryEvent.status))).all()
    c = {(o, s): n for o, s, n in rows}
    docs = await db.scalar(select(func.count(func.distinct(MemoryEvent.document_id))).where(
        MemoryEvent.owner_id == user.id, MemoryEvent.operation == "retain", MemoryEvent.status == "success")) or 0
    return MemoryStatus(configured=hindsight.configured(), reachable=ping["ok"], bank_id=ping["bank_id"],
                        error=ping.get("error"), retained_documents=docs,
                        recalls=c.get(("recall", "success"), 0), reflections=c.get(("reflect", "success"), 0),
                        errors=sum(n for (o, s), n in c.items() if s == "error"))


# ---------------- analytics ----------------
@router.get("/analytics", response_model=AnalyticsOut, tags=["analytics"])
async def analytics(days: int = Query(30, ge=7, le=180), user: User = Depends(current_user),
                    db: AsyncSession = Depends(get_session)):
    incs = (await db.scalars(select(Incident).where(Incident.owner_id == user.id))).all()
    invs = (await db.scalars(select(Investigation).where(Investigation.owner_id == user.id))).all()
    atts = (await db.scalars(select(ResolutionAttempt).where(ResolutionAttempt.owner_id == user.id))).all()
    ops = (await db.execute(select(MemoryEvent.operation, MemoryEvent.status, func.count(), func.avg(MemoryEvent.latency_ms))
                            .where(MemoryEvent.owner_id == user.id).group_by(MemoryEvent.operation, MemoryEvent.status))).all()

    def counts(values) -> list[CountItem]:
        return [CountItem(key=k, count=v) for k, v in Counter(values).most_common()]

    recurring_ids = {i.incident_id for i in invs if i.mode == "memory" and any(
        r.get("relationship") in ("same_failure", "similar_symptoms") and r.get("memory_ids")
        for r in i.result.get("related_incidents", []))}
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=days - 1)
    created = Counter(i.created_at.date() for i in incs if i.created_at.date() >= start)
    resolved = Counter(a.created_at.date() for a in atts if a.outcome == "verified_success" and a.created_at.date() >= start)
    trend = [TrendPoint(date=(start + timedelta(d)).isoformat(), created=created.get(start + timedelta(d), 0),
                        resolved=resolved.get(start + timedelta(d), 0)) for d in range(days)]
    sig_counts = Counter(i.error_signature.split("|")[-1].strip()[:80] for i in incs if i.error_signature)
    modes = []
    for m in ("baseline", "memory"):
        sel = [i for i in invs if i.mode == m]
        modes.append(ModeStats(
            mode=m, investigations=len(sel),
            avg_confidence=round(sum(i.result.get("confidence_percent", 0) for i in sel) / len(sel), 1) if sel else 0,
            avg_memories=round(sum(len(i.memories_used) for i in sel) / len(sel), 1) if sel else 0,
            verified_basis=sum(1 for i in sel if i.result.get("resolution_basis") == "verified_past_resolution")))
    recall_lat = [int(a or 0) for o, s, n, a in ops if o == "recall" and s == "success"]
    return AnalyticsOut(
        total=len(incs), active=sum(1 for i in incs if i.status in ("new", "investigating")),
        resolved=sum(1 for i in incs if i.status in ("resolved", "closed")),
        critical=sum(1 for i in incs if i.severity == "critical"), recurring=len(recurring_ids),
        by_severity=counts(i.severity for i in incs), by_status=counts(i.status for i in incs),
        by_service=counts(i.service for i in incs)[:10], outcomes=counts(a.outcome for a in atts),
        memory_ops=[CountItem(key=f"{o}:{s}", count=n) for o, s, n, _ in ops], trend=trend,
        recurring_signatures=[CountItem(key=k, count=v) for k, v in sig_counts.most_common(8) if v > 1],
        modes=modes, avg_recall_latency_ms=recall_lat[0] if recall_lat else 0,
    )


# ---------------- system status ----------------
@router.get("/system/status", response_model=SystemStatus, tags=["system"])
async def system_status(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    try:
        rev = await db.scalar(text("select version_num from alembic_version"))
        dbs = ServiceStatus(ok=True, detail={"engine": "PostgreSQL", "migration": rev})
    except Exception as exc:  # noqa: BLE001
        dbs = ServiceStatus(ok=False, detail={"error": type(exc).__name__})
    g = await agent.ping()
    h = await hindsight.ping()
    return SystemStatus(database=dbs, groq=ServiceStatus(ok=g["ok"], detail=g), hindsight=ServiceStatus(ok=h["ok"], detail=h))


# ---------------- guided demo ----------------
@router.get("/demo/state", response_model=DemoState, tags=["demo"])
async def demo_state(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    incs = (await db.scalars(select(Incident).where(Incident.owner_id == user.id, Incident.is_demo.is_(True))
                             .order_by(Incident.created_at.asc()))).all()
    ids = [i.id for i in incs]
    invs = (await db.scalars(select(Investigation).where(Investigation.incident_id.in_(ids))
                             .order_by(Investigation.created_at.asc()))).all() if ids else []
    res = (await db.scalars(select(ResolutionAttempt).where(ResolutionAttempt.incident_id.in_(ids))
                            .order_by(ResolutionAttempt.created_at.asc()))).all() if ids else []
    return DemoState(incidents=[IncidentOut.model_validate(i) for i in incs],
                     investigations=[InvestigationOut.model_validate(i) for i in invs],
                     resolutions=[ResolutionOut.model_validate(r) for r in res])


@router.post("/demo/scenarios/{key}", response_model=IncidentOut, tags=["demo"])
async def demo_create(key: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    if key not in SCENARIOS:
        raise HTTPException(status_code=404, detail="Unknown demo scenario")
    existing = await db.scalar(select(Incident).where(Incident.owner_id == user.id, Incident.demo_key == key))
    if existing:
        return existing
    sc = SCENARIOS[key]
    occurred = datetime.now(timezone.utc) - timedelta(hours=sc.get("hours_ago", 0))
    body = IncidentCreate(**{k: v for k, v in sc.items() if k != "hours_ago"}, occurred_at=occurred)
    return await create_incident_row(db, user, body, is_demo=True, demo_key=key)


@router.post("/demo/seed", response_model=list[IncidentOut], tags=["demo"])
async def demo_seed(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    out = []
    for key in [k for k in SCENARIOS if k.startswith("sample-")]:
        out.append(await demo_create(key, user, db))
    return out


@router.post("/demo/reset", response_model=dict, tags=["demo"])
async def demo_reset(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    from routers.incidents import delete_incident
    incs = (await db.scalars(select(Incident.id).where(Incident.owner_id == user.id, Incident.is_demo.is_(True)))).all()
    for iid in incs:
        await delete_incident(iid, user, db)
    return {"deleted": len(incs)}
