"""Weekly incident review for the active workspace — every figure is computed from PostgreSQL rows."""
import statistics
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from deps import Principal, in_scope, require
from lib import cache
from lib.pg import get_read_session
from models.schemas import AiLink, RecurringGroup, ReviewFix, ReviewTotals, WeeklyReview
from models.tables import Handoff, Incident, Investigation, ResolutionAttempt, User

router = APIRouter(tags=["reviews"])


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


@router.get("/reviews/weekly", response_model=WeeklyReview)
async def weekly_review(week: str | None = Query(None, description="ISO date inside the week (defaults to this week)"),
                        p: Principal = Depends(require("incident:read")), db: AsyncSession = Depends(get_read_session)):
    try:
        day = date.fromisoformat(week) if week else datetime.now(timezone.utc).date()
    except ValueError:
        raise HTTPException(status_code=422, detail="week must be an ISO date (YYYY-MM-DD)")
    start_d = _monday(day)
    key = f"review:{start_d.isoformat()}"
    hit = cache.get(p.scope_key, key)
    if hit is not None:
        return hit
    start = datetime.combine(start_d, time.min, tzinfo=timezone.utc)
    end = start + timedelta(days=7)

    # weeks that have any activity in this workspace (for the week picker)
    wk_inc = select(func.date_trunc("week", Incident.created_at).label("w")).where(in_scope(Incident, p))
    wk_res = select(func.date_trunc("week", ResolutionAttempt.created_at).label("w")).where(
        in_scope(ResolutionAttempt, p), ResolutionAttempt.outcome.in_(("verified_success", "failed")))
    weeks = sorted({w.date().isoformat() for w in (await db.scalars(wk_inc.union(wk_res))).all() if w}, reverse=True)

    att_rows = (await db.execute(
        select(ResolutionAttempt, Incident, User.display_name)
        .join(Incident, Incident.id == ResolutionAttempt.incident_id)
        .outerjoin(User, User.id == ResolutionAttempt.owner_id)
        .where(in_scope(ResolutionAttempt, p), ResolutionAttempt.outcome.in_(("verified_success", "failed")),
               ResolutionAttempt.created_at >= start, ResolutionAttempt.created_at < end)
        .order_by(ResolutionAttempt.created_at))).all()

    def fix(a: ResolutionAttempt, inc: Incident, name: str | None) -> ReviewFix:
        ttr = (a.created_at - inc.occurred_at).total_seconds() / 60 if a.outcome == "verified_success" else None
        return ReviewFix(incident_id=inc.id, ref=f"INC-{inc.ref}", title=inc.title, service=inc.service, action=a.action,
                         root_cause=a.root_cause, notes=a.notes, by=name or "former member", at=a.created_at,
                         ttr_minutes=round(ttr, 1) if ttr is not None and ttr >= 0 else None)

    confirmed = [fix(a, i, n) for a, i, n in att_rows if a.outcome == "verified_success"]
    failed = [fix(a, i, n) for a, i, n in att_rows if a.outcome == "failed"]

    week_incs = (await db.scalars(select(Incident).where(in_scope(Incident, p), Incident.created_at >= start,
                                                         Incident.created_at < end))).all()
    # recurring: signatures seen in this week that also occurred before (or more than once) up to week end
    sigs = {i.error_signature for i in week_incs if i.error_signature}
    recurring: list[RecurringGroup] = []
    if sigs:
        hist = (await db.execute(select(Incident.id, Incident.ref, Incident.error_signature, Incident.service,
                                        Incident.created_at, Incident.status)
                                 .where(in_scope(Incident, p), Incident.error_signature.in_(sigs), Incident.created_at < end))).all()
        groups: dict[str, list] = defaultdict(list)
        for h in hist:
            groups[h.error_signature].append(h)
        verified_ids = set((await db.scalars(select(ResolutionAttempt.incident_id).where(
            in_scope(ResolutionAttempt, p), ResolutionAttempt.outcome == "verified_success",
            ResolutionAttempt.incident_id.in_([h.id for h in hist])))).all())
        for sig, rows in groups.items():
            if len(rows) < 2:
                continue
            in_week = [r for r in rows if r.created_at >= start]
            recurring.append(RecurringGroup(
                signature=sig[:200], services=sorted({r.service for r in rows}), occurrences_total=len(rows),
                occurrences_in_week=len(in_week), first_seen=min(r.created_at for r in rows),
                last_seen=max(r.created_at for r in rows), refs_in_week=[f"INC-{r.ref}" for r in in_week],
                has_verified_fix=any(r.id in verified_ids for r in rows)))
        recurring.sort(key=lambda g: (-g.occurrences_total, g.signature))

    # links the AI cited as the same failure in memory-mode investigations run this week (not engineer-verified)
    ai_links: list[AiLink] = []
    for ref, rel in (await db.execute(
            select(Incident.ref, Investigation.result["related_incidents"])
            .join(Incident, Incident.id == Investigation.incident_id)
            .where(in_scope(Investigation, p), Investigation.mode == "memory",
                   Investigation.created_at >= start, Investigation.created_at < end))).all():
        for r in rel or []:
            if r.get("relationship") == "same_failure" and r.get("incident_ref"):
                ai_links.append(AiLink(ref=f"INC-{ref}", related_ref=r["incident_ref"], explanation=(r.get("explanation") or "")[:300]))

    n_handoffs = await db.scalar(select(func.count()).select_from(Handoff).where(
        Handoff.team_id == p.team_id if p.team_id else Handoff.id.is_(None),
        Handoff.created_at >= start, Handoff.created_at < end)) or 0
    ttrs = [f.ttr_minutes for f in confirmed if f.ttr_minutes is not None]
    out = WeeklyReview(
        week_start=start_d.isoformat(), week_end=(start_d + timedelta(days=6)).isoformat(), available_weeks=weeks,
        totals=ReviewTotals(opened=len(week_incs), verified_fixes=len(confirmed), failed_attempts=len(failed), handoffs=n_handoffs,
                            still_open_from_week=sum(1 for i in week_incs if i.status in ("new", "investigating")),
                            median_ttr_minutes=round(statistics.median(ttrs), 1) if ttrs else None),
        confirmed_fixes=confirmed, failed_attempts=failed, recurring=recurring, ai_links=ai_links[:20])
    cache.put(p.scope_key, key, out, ttl=60)
    return out
