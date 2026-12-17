"""Memory Explorer, analytics, learning timeline, profile/settings, system status and guided demo.

Every query is restricted to the caller's active workspace via deps.in_scope(). Analytics read only
light columns (JSON fields are extracted in SQL), run their queries concurrently on separate pooled
connections and are cached per workspace until the next write in that workspace (lib.cache.bump).
"""
import asyncio
import statistics
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from deps import Principal, ai_rate_limit, current_user, in_scope, invalidate_principal, require
from lib import cache
from lib.pg import ReadSessionLocal, get_read_session, get_session
from models.schemas import (ActivityOut, AnalyticsOut, Comparison, CountItem, DemoState, IncidentCreate, IncidentOut,
                            InvestigationOut, InvestigationPoint, LearningOut, MemoryEventOut, MemoryStatus, ModeStats,
                            RecallRequest, RecallResponse, ReflectRequest, ReflectResponse, ResolutionOut, ResolvedPoint,
                            ServiceStatus, SystemStatus, TrendPoint, UserOut, UserUpdate, WeekPoint)
from models.tables import Incident, Investigation, MemoryEvent, ResolutionAttempt, User
from routers.incidents import create_incident_row
from services import agent, hindsight
from services.demo_data import SCENARIOS

router = APIRouter()
MIN_SAMPLE = 3  # minimum data points per compared period before a change is reported as measured
ANALYTICS_WINDOW_DAYS = 365  # analytics and the learning timeline cover the last year — bounds memory on large workspaces


# ---------------- profile & settings ----------------
@router.get("/me", response_model=UserOut, tags=["users"])
async def me(user: User = Depends(current_user)):
    return user


@router.patch("/me", response_model=UserOut, tags=["users"])
async def update_me(body: UserUpdate, me_: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    user = await db.get(User, me_.id)  # reload in the write session
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(user, k, v)
    db.add(user)
    await db.commit()
    invalidate_principal(user.id)  # recall budget / retention settings are read from the principal
    return user


@router.get("/me/activity", response_model=ActivityOut, tags=["users"])
async def activity(user: User = Depends(current_user), db: AsyncSession = Depends(get_read_session)):
    """The signed-in engineer's own actions across all workspaces."""
    row = (await db.execute(text("""
        select (select count(*) from incidents where owner_id = :u),
               (select count(*) from investigations where owner_id = :u),
               (select count(*) from resolution_attempts where owner_id = :u and outcome = 'verified_success'),
               (select count(*) from memory_events where owner_id = :u and status = 'success' and operation = 'retain'),
               (select count(*) from memory_events where owner_id = :u and status = 'success' and operation = 'recall'),
               (select count(*) from memory_events where owner_id = :u and status = 'success' and operation = 'reflect')
    """), {"u": user.id})).one()
    return ActivityOut(incidents=row[0], investigations=row[1], resolutions_verified=row[2],
                       memories_retained=row[3], recalls=row[4], reflections=row[5])


# ---------------- memory explorer ----------------
@router.get("/memory/events", response_model=list[MemoryEventOut], tags=["memory"])
async def memory_events(operation: str | None = None, incident_id: str | None = None, limit: int = Query(100, le=300),
                        p: Principal = Depends(require("incident:read")), db: AsyncSession = Depends(get_read_session)):
    stmt = select(MemoryEvent).where(in_scope(MemoryEvent, p))
    if operation:
        stmt = stmt.where(MemoryEvent.operation == operation)
    if incident_id:
        stmt = stmt.where(MemoryEvent.incident_id == incident_id)
    return (await db.scalars(stmt.order_by(MemoryEvent.created_at.desc()).limit(limit))).all()


@router.post("/memory/recall", response_model=RecallResponse, tags=["memory"])
async def memory_recall(body: RecallRequest, p: Principal = Depends(require("memory:recall")),
                        db: AsyncSession = Depends(get_session)):
    try:
        results = await hindsight.recall(db, owner_id=p.user.id, team_id=p.team_id, query=body.query,
                                         budget=body.budget, purpose="explorer")
    except hindsight.HindsightError as exc:
        await db.commit()
        raise HTTPException(status_code=502, detail=str(exc))
    ev = await db.scalar(select(MemoryEvent).where(in_scope(MemoryEvent, p), MemoryEvent.owner_id == p.user.id)
                         .order_by(MemoryEvent.created_at.desc()).limit(1))
    await db.commit()
    return RecallResponse(results=results, event_id=ev.id if ev else None)


@router.post("/memory/reflect", response_model=ReflectResponse, tags=["memory"])
async def memory_reflect(body: ReflectRequest, p: Principal = Depends(ai_rate_limit), db: AsyncSession = Depends(get_session)):
    try:
        out = await hindsight.reflect(db, owner_id=p.user.id, team_id=p.team_id, query=body.query, budget=body.budget)
    except hindsight.HindsightError as exc:
        await db.commit()
        raise HTTPException(status_code=502, detail=str(exc))
    await db.commit()
    return ReflectResponse(text=out["text"], based_on=out["based_on"])


_ping_cache: dict = {}


async def _hindsight_ping() -> dict:
    """Hindsight reachability, cached for 30 s (a remote call should not gate every dashboard load)."""
    if _ping_cache.get("exp", 0) > time.monotonic():
        return _ping_cache["v"]
    v = await hindsight.ping()
    _ping_cache.update(v=v, exp=time.monotonic() + 30)
    return v


@router.get("/memory/status", response_model=MemoryStatus, tags=["memory"])
async def memory_status(p: Principal = Depends(require("incident:read")), db: AsyncSession = Depends(get_read_session)):
    cached = cache.get(p.scope_key, "memory_status")
    ping = await _hindsight_ping()
    if cached is None:
        rows = (await db.execute(select(MemoryEvent.operation, MemoryEvent.status, func.count(),
                                        func.count(func.distinct(MemoryEvent.document_id)))
                                 .where(in_scope(MemoryEvent, p)).group_by(MemoryEvent.operation, MemoryEvent.status))).all()
        cached = {(o, s): (n, d) for o, s, n, d in rows}
        cache.put(p.scope_key, "memory_status", cached)
    c = cached
    return MemoryStatus(configured=hindsight.configured(), reachable=ping["ok"], bank_id=ping["bank_id"],
                        error=ping.get("error"), retained_documents=c.get(("retain", "success"), (0, 0))[1],
                        recalls=c.get(("recall", "success"), (0, 0))[0], reflections=c.get(("reflect", "success"), (0, 0))[0],
                        errors=sum(n for (o, s), (n, _) in c.items() if s == "error"))


# ---------------- analytics dataset (shared by /analytics and /analytics/learning) ----------------
async def _rows(stmt) -> list:
    async with ReadSessionLocal() as s:  # separate pooled connection so the queries run concurrently
        return (await s.execute(stmt)).all()


async def _dataset(p: Principal) -> dict:
    hit = cache.get(p.scope_key, "dataset")
    if hit is not None:
        return hit
    since = datetime.now(timezone.utc) - timedelta(days=ANALYTICS_WINDOW_DAYS)
    inv_conf = Investigation.result["confidence_percent"].as_integer()
    inv_basis = Investigation.result["resolution_basis"].as_string()
    incs, invs, atts, ops = await asyncio.gather(
        _rows(select(Incident.id, Incident.ref, Incident.title, Incident.severity, Incident.status, Incident.service,
                     Incident.error_signature, Incident.occurred_at, Incident.created_at)
              .where(in_scope(Incident, p), Incident.created_at >= since)),
        _rows(select(Investigation.incident_id, Investigation.mode, Investigation.created_at, inv_conf, inv_basis,
                     func.json_array_length(Investigation.memories_used), Investigation.result["related_incidents"])
              .where(in_scope(Investigation, p), Investigation.created_at >= since).order_by(Investigation.created_at)),
        _rows(select(ResolutionAttempt.incident_id, ResolutionAttempt.outcome, ResolutionAttempt.retained,
                     ResolutionAttempt.created_at).where(in_scope(ResolutionAttempt, p), ResolutionAttempt.created_at >= since)
              .order_by(ResolutionAttempt.created_at)),
        _rows(select(MemoryEvent.operation, MemoryEvent.status, func.count(), func.avg(MemoryEvent.latency_ms))
              .where(in_scope(MemoryEvent, p), MemoryEvent.created_at >= since).group_by(MemoryEvent.operation, MemoryEvent.status)),
    )
    data = {"incs": incs, "invs": invs, "atts": atts, "ops": ops}
    cache.put(p.scope_key, "dataset", data, ttl=60)
    return data


# ---------------- analytics ----------------
@router.get("/analytics", response_model=AnalyticsOut, tags=["analytics"])
async def analytics(days: int = Query(30, ge=7, le=180), p: Principal = Depends(require("incident:read"))):
    key = f"analytics:{days}"
    hit = cache.get(p.scope_key, key)
    if hit is not None:
        return hit
    d = await _dataset(p)
    incs, invs, atts, ops = d["incs"], d["invs"], d["atts"], d["ops"]

    def counts(values) -> list[CountItem]:
        return [CountItem(key=k, count=v) for k, v in Counter(values).most_common()]

    recurring_ids = {i[0] for i in invs if i[1] == "memory" and any(
        r.get("relationship") in ("same_failure", "similar_symptoms") and r.get("memory_ids") for r in (i[6] or []))}
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=days - 1)
    created = Counter(i.created_at.date() for i in incs if i.created_at.date() >= start)
    resolved = Counter(a.created_at.date() for a in atts if a.outcome == "verified_success" and a.created_at.date() >= start)
    trend = [TrendPoint(date=(start + timedelta(x)).isoformat(), created=created.get(start + timedelta(x), 0),
                        resolved=resolved.get(start + timedelta(x), 0)) for x in range(days)]
    sig_counts = Counter(i.error_signature.split("|")[-1].strip()[:80] for i in incs if i.error_signature)
    modes = []
    for m in ("baseline", "memory"):
        sel = [i for i in invs if i[1] == m]
        modes.append(ModeStats(
            mode=m, investigations=len(sel),
            avg_confidence=round(sum(i[3] or 0 for i in sel) / len(sel), 1) if sel else 0,
            avg_memories=round(sum(i[5] or 0 for i in sel) / len(sel), 1) if sel else 0,
            verified_basis=sum(1 for i in sel if i[4] == "verified_past_resolution")))
    recall_lat = [int(a or 0) for o, s, n, a in ops if o == "recall" and s == "success"]
    out = AnalyticsOut(
        total=len(incs), active=sum(1 for i in incs if i.status in ("new", "investigating")),
        resolved=sum(1 for i in incs if i.status in ("resolved", "closed")),
        critical=sum(1 for i in incs if i.severity == "critical"), recurring=len(recurring_ids),
        by_severity=counts(i.severity for i in incs), by_status=counts(i.status for i in incs),
        by_service=counts(i.service for i in incs)[:10], outcomes=counts(a.outcome for a in atts),
        memory_ops=[CountItem(key=f"{o}:{s}", count=n) for o, s, n, _ in ops], trend=trend,
        recurring_signatures=[CountItem(key=k, count=v) for k, v in sig_counts.most_common(8) if v > 1],
        modes=modes, avg_recall_latency_ms=recall_lat[0] if recall_lat else 0,
        computed_at=datetime.now(timezone.utc),
    )
    cache.put(p.scope_key, key, out, ttl=60)
    return out


# ---------------- learning timeline ----------------
def _halves(values: list) -> tuple[list, list]:
    mid = len(values) // 2
    return values[:mid], values[mid:]


def _compare(key: str, label: str, unit: str, direction: str, before: list[float], after: list[float],
             agg, what: str, pct: bool) -> Comparison:
    if len(before) < MIN_SAMPLE or len(after) < MIN_SAMPLE:
        return Comparison(key=key, label=label, status="insufficient_data", unit=unit, direction=direction,
                          n_before=len(before), n_after=len(after), before=None, after=None, delta=None, change_pct=None,
                          note=f"Needs at least {MIN_SAMPLE} {what} in each period; currently {len(before)} earlier and {len(after)} later.")
    b, a = round(agg(before), 1), round(agg(after), 1)
    return Comparison(key=key, label=label, status="measured", unit=unit, direction=direction,
                      n_before=len(before), n_after=len(after), before=b, after=a, delta=round(a - b, 1),
                      change_pct=round((a - b) / b * 100, 1) if pct and b else None,
                      note=f"Measured from {len(before)} earlier vs {len(after)} later {what} in this workspace.")


@router.get("/analytics/learning", response_model=LearningOut, tags=["analytics"])
async def learning_timeline(p: Principal = Depends(require("incident:read"))):
    hit = cache.get(p.scope_key, "learning")
    if hit is not None:
        return hit
    d = await _dataset(p)
    incs = {i.id: i for i in d["incs"]}
    invs = [i for i in d["invs"] if i[0] in incs]
    atts = d["atts"]
    learned = sorted(a.created_at for a in atts if a.retained and a.outcome in ("verified_success", "failed"))

    def learned_before(ts: datetime) -> int:
        return sum(1 for t in learned if t < ts)

    latest_mem: dict[str, tuple] = {}
    latest_base: dict[str, tuple] = {}
    for i in invs:  # ordered by created_at, so the last write wins = latest
        (latest_mem if i[1] == "memory" else latest_base)[i[0]] = i

    first_verified: dict[str, datetime] = {}
    for a in atts:
        if a.outcome == "verified_success" and a.incident_id in incs:
            first_verified.setdefault(a.incident_id, a.created_at)
    resolved: list[ResolvedPoint] = []
    excluded = 0
    for iid, vt in sorted(first_verified.items(), key=lambda kv: kv[1]):
        inc = incs[iid]
        minutes = (vt - inc.occurred_at).total_seconds() / 60
        if minutes < 0:
            excluded += 1  # occurred_at entered after the fix was verified; not a valid duration
            continue
        mem = latest_mem.get(iid)
        resolved.append(ResolvedPoint(
            incident_id=iid, ref=f"INC-{inc.ref}", title=inc.title, resolved_at=vt, ttr_minutes=round(minutes, 1),
            learned_before=learned_before(inc.created_at), confidence=mem[3] if mem else None,
            memories_used=mem[5] if mem else None, basis=mem[4] if mem else None))

    points = [InvestigationPoint(ref=f"INC-{incs[i[0]].ref}", created_at=i[2], mode=i[1], confidence=i[3] or 0,
                                 memories_used=i[5] or 0, basis=i[4] or "", learned_before=learned_before(i[2]))
              for i in invs]

    weeks: dict = defaultdict(lambda: {"verified": 0, "failed": 0, "ttr": [], "cm": [], "cb": [], "inv": 0})
    wk = lambda t: (t.date() - timedelta(days=t.weekday())).isoformat()  # noqa: E731 - ISO week start (Monday)
    for a in atts:
        if a.outcome in ("verified_success", "failed"):
            weeks[wk(a.created_at)]["verified" if a.outcome == "verified_success" else "failed"] += 1
    for r in resolved:
        weeks[wk(r.resolved_at)]["ttr"].append(r.ttr_minutes)
    for i in invs:
        w = weeks[wk(i[2])]
        w["inv"] += 1
        (w["cm"] if i[1] == "memory" else w["cb"]).append(i[3] or 0)
    week_points = [WeekPoint(week=k, verified_fixes=v["verified"], failed_fixes=v["failed"],
                             median_ttr_minutes=round(statistics.median(v["ttr"]), 1) if v["ttr"] else None,
                             avg_confidence_memory=round(statistics.mean(v["cm"]), 1) if v["cm"] else None,
                             avg_confidence_baseline=round(statistics.mean(v["cb"]), 1) if v["cb"] else None,
                             investigations=v["inv"]) for k, v in sorted(weeks.items())]

    ttr_b, ttr_a = _halves([r.ttr_minutes for r in resolved])
    outcomes = [1.0 if a.outcome == "verified_success" else 0.0 for a in atts if a.outcome in ("verified_success", "failed")]
    out_b, out_a = _halves(outcomes)
    pairs = [(latest_base[k][3] or 0, latest_mem[k][3] or 0) for k in latest_mem if k in latest_base]
    mem_inv = [1.0 if i[4] == "verified_past_resolution" else 0.0 for i in invs if i[1] == "memory"]
    vb_b, vb_a = _halves(mem_inv)
    comparisons = [
        _compare("ttr", "Median time to verified fix", "minutes", "lower_is_better", ttr_b, ttr_a,
                 statistics.median, "resolved incidents", pct=True),
        _compare("confidence_pairs", "Confidence: baseline vs memory on the same incidents", "points", "higher_is_better",
                 [b for b, _ in pairs], [m for _, m in pairs], statistics.mean, "incidents investigated in both modes", pct=False),
        _compare("fix_success", "Share of confirmed outcomes that were successful", "percent", "higher_is_better",
                 [x * 100 for x in out_b], [x * 100 for x in out_a], statistics.mean, "confirmed outcomes", pct=False),
        _compare("verified_reuse", "Memory investigations reusing a verified past fix", "percent", "higher_is_better",
                 [x * 100 for x in vb_b], [x * 100 for x in vb_a], statistics.mean, "memory-mode investigations", pct=False),
    ]
    out = LearningOut(resolved=resolved, investigations=points, weeks=week_points, comparisons=comparisons,
                      learned_total=len(learned), excluded_invalid=excluded, min_sample=MIN_SAMPLE,
                      computed_at=datetime.now(timezone.utc))
    cache.put(p.scope_key, "learning", out, ttl=60)
    return out


# ---------------- system status ----------------
@router.get("/system/status", response_model=SystemStatus, tags=["system"])
async def system_status(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    try:
        rev = await db.scalar(text("select version_num from alembic_version"))
        dbs = ServiceStatus(ok=True, detail={"engine": "PostgreSQL", "migration": rev})
    except Exception as exc:  # noqa: BLE001
        dbs = ServiceStatus(ok=False, detail={"error": type(exc).__name__})
    g, h = await asyncio.gather(agent.ping(), hindsight.ping())
    return SystemStatus(database=dbs, groq=ServiceStatus(ok=g["ok"], detail=g), hindsight=ServiceStatus(ok=h["ok"], detail=h))


# ---------------- guided demo ----------------
@router.get("/demo/state", response_model=DemoState, tags=["demo"])
async def demo_state(p: Principal = Depends(require("incident:read")), db: AsyncSession = Depends(get_read_session)):
    incs = (await db.scalars(select(Incident).where(in_scope(Incident, p), Incident.is_demo.is_(True))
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
async def demo_create(key: str, p: Principal = Depends(require("demo:run")), db: AsyncSession = Depends(get_session)):
    if key not in SCENARIOS:
        raise HTTPException(status_code=404, detail="Unknown demo scenario")
    existing = await db.scalar(select(Incident).where(in_scope(Incident, p), Incident.demo_key == key))
    if existing:
        return existing
    sc = SCENARIOS[key]
    occurred = datetime.now(timezone.utc) - timedelta(hours=sc.get("hours_ago", 0))
    body = IncidentCreate(**{k: v for k, v in sc.items() if k != "hours_ago"}, occurred_at=occurred)
    return await create_incident_row(db, p, body, is_demo=True, demo_key=key)


@router.post("/demo/seed", response_model=list[IncidentOut], tags=["demo"])
async def demo_seed(p: Principal = Depends(require("demo:run")), db: AsyncSession = Depends(get_session)):
    return [await demo_create(key, p, db) for key in SCENARIOS if key.startswith("sample-")]


@router.post("/demo/reset", response_model=dict, tags=["demo"])
async def demo_reset(p: Principal = Depends(require("demo:run")), db: AsyncSession = Depends(get_session)):
    from routers.incidents import delete_incident
    if p.team_id and not p.can("incident:delete_any"):
        raise HTTPException(status_code=403, detail="Only team owners and admins can reset the team demo")
    incs = (await db.scalars(select(Incident.id).where(in_scope(Incident, p), Incident.is_demo.is_(True)))).all()
    for iid in incs:
        await delete_incident(iid, p, db)
    return {"deleted": len(incs)}
