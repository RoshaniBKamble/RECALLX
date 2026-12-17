"""Incident management, AI investigation, resolution feedback and workspace chat."""
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from deps import Principal, ai_rate_limit, in_scope, require
import os

from lib import cache
from lib.audit import audit
from lib.pg import get_read_session, get_session
from models.schemas import (HandoffCreate, HandoffOut, SimilarFix, SimilarMatch, SimilarOut, ChatMessageOut, ChatRequest, IncidentCreate, IncidentDetail, IncidentList, IncidentOut,
                            IncidentUpdate, InvestigateRequest, InvestigateResponse, InvestigationOut, RelatedIncident,
                            ResolutionCreate, ResolutionOut, ResolutionResponse, TimelineOut)
from models.tables import Handoff, TeamMember, User, ChatMessage, Incident, Investigation, MemoryEvent, ResolutionAttempt, TimelineEvent
from services import agent, hindsight, learning

router = APIRouter(tags=["incidents"])
log = logging.getLogger("recallx.incidents")


async def scoped_incident(db: AsyncSession, p: Principal, incident_id: str) -> Incident:
    """Load an incident only if it is in the caller's active workspace (else 404 — existence is not leaked)."""
    inc = await db.scalar(select(Incident).where(Incident.id == incident_id, in_scope(Incident, p)))
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    return inc


async def create_incident_row(db: AsyncSession, p: Principal, body: IncidentCreate, **extra) -> Incident:
    data = body.model_dump()
    data["occurred_at"] = data["occurred_at"] or datetime.now(timezone.utc)
    user = p.user
    # owner and workspace are stamped from the server-side principal, never from the request body
    inc = Incident(owner_id=user.id, team_id=p.team_id, status="new", **data, **extra)
    db.add(inc)
    await db.flush()
    inc.error_signature = agent.extract_signature(inc)
    learning.timeline(db, inc, "created", f"Incident reported by {user.display_name or 'engineer'}")
    await db.commit()
    return inc


@router.get("/incidents", response_model=IncidentList)
async def list_incidents(
    q: str | None = Query(None, max_length=200), severity: str | None = None, status: str | None = None,
    service: str | None = None, assignee: str | None = Query(None, description='"me" or a user id'),
    limit: int = Query(100, le=500), offset: int = 0,
    p: Principal = Depends(require("incident:read")), db: AsyncSession = Depends(get_read_session),
):
    stmt = select(Incident).where(in_scope(Incident, p))
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Incident.title.ilike(like), Incident.description.ilike(like),
                              Incident.error_message.ilike(like), Incident.error_signature.ilike(like)))
    if assignee:
        stmt = stmt.where(Incident.assignee_id == (p.user.id if assignee == "me" else assignee))
    if severity:
        stmt = stmt.where(Incident.severity == severity)
    if status:
        stmt = stmt.where(Incident.status == status)
    if service:
        stmt = stmt.where(Incident.service == service)
    # one round trip: the window count gives the filtered total alongside the page
    res = (await db.execute(stmt.add_columns(func.count().over().label("total"))
                            .order_by(Incident.created_at.desc()).limit(limit).offset(offset))).all()
    total = res[0].total if res else (await db.scalar(select(func.count()).select_from(stmt.subquery())) if offset else 0)
    return IncidentList(items=[IncidentOut.model_validate(r[0]) for r in res], total=total or 0)


@router.get("/incidents/services", response_model=list[str])
async def list_services(p: Principal = Depends(require("incident:read")), db: AsyncSession = Depends(get_read_session)):
    rows = await db.scalars(select(Incident.service).where(in_scope(Incident, p)).distinct().limit(500))
    return sorted(rows.all())


@router.post("/incidents", response_model=IncidentOut, status_code=201)
async def create_incident(body: IncidentCreate, p: Principal = Depends(require("incident:write")),
                          db: AsyncSession = Depends(get_session)):
    inc = await create_incident_row(db, p, body)
    log.info("incident created ref=%s owner=%s team=%s", inc.ref, p.user.id, p.team_id)
    return inc


@router.get("/incidents/{incident_id}", response_model=IncidentDetail)
async def get_incident(incident_id: str, p: Principal = Depends(require("incident:read")),
                       db: AsyncSession = Depends(get_read_session)):
    inc = await scoped_incident(db, p, incident_id)
    invs = (await db.scalars(select(Investigation).where(Investigation.incident_id == inc.id)
                             .order_by(Investigation.created_at.desc()))).all()
    res = (await db.scalars(select(ResolutionAttempt).where(ResolutionAttempt.incident_id == inc.id)
                            .order_by(ResolutionAttempt.created_at.desc()))).all()
    tl = (await db.scalars(select(TimelineEvent).where(TimelineEvent.incident_id == inc.id)
                           .order_by(TimelineEvent.created_at.asc()))).all()
    # Related incidents come only from what the agent actually cited in its latest memory-mode investigation.
    related: list[RelatedIncident] = []
    latest_mem = next((i for i in invs if i.mode == "memory"), None)
    if latest_mem:
        refs = [r.get("incident_ref", "") for r in latest_mem.result.get("related_incidents", [])]
        nums = [int(x.split("-")[1]) for x in refs if x.startswith("INC-") and x.split("-")[1].isdigit()]
        found = {i.ref: i for i in (await db.scalars(select(Incident).where(
            in_scope(Incident, p), Incident.ref.in_(nums)))).all()} if nums else {}
        for r in latest_mem.result.get("related_incidents", []):
            ref = r.get("incident_ref", "")
            num = int(ref.split("-")[1]) if ref.startswith("INC-") and ref.split("-")[1].isdigit() else None
            other = found.get(num) if num else None
            related.append(RelatedIncident(incident_id=other.id if other else None, ref=ref,
                                           title=other.title if other else None, status=other.status if other else None,
                                           relationship=r.get("relationship", ""), explanation=r.get("explanation", ""),
                                           memory_ids=r.get("memory_ids", [])))
    hos = (await db.scalars(select(Handoff).where(Handoff.incident_id == inc.id).order_by(Handoff.created_at.asc()))).all()
    ids = {h.from_user_id for h in hos} | {h.to_user_id for h in hos} | ({inc.assignee_id} if inc.assignee_id else set())
    names = dict((await db.execute(select(User.id, User.display_name).where(User.id.in_(ids)))).all()) if ids else {}
    return IncidentDetail(incident=IncidentOut.model_validate(inc),
                          investigations=[InvestigationOut.model_validate(i) for i in invs],
                          resolutions=[ResolutionOut.model_validate(r) for r in res],
                          timeline=[TimelineOut.model_validate(t) for t in tl], related=related,
                          handoffs=[HandoffOut(id=h.id, from_user_id=h.from_user_id, from_name=names.get(h.from_user_id, "former member"),
                                               to_user_id=h.to_user_id, to_name=names.get(h.to_user_id, "former member"),
                                               note=h.note, created_at=h.created_at) for h in hos],
                          assignee_name=names.get(inc.assignee_id) if inc.assignee_id else None)


@router.patch("/incidents/{incident_id}", response_model=IncidentOut)
async def update_incident(incident_id: str, body: IncidentUpdate, p: Principal = Depends(require("incident:write")),
                          db: AsyncSession = Depends(get_session)):
    inc = await scoped_incident(db, p, incident_id)
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        if v is not None:
            setattr(inc, k, v)
    if {"error_message", "logs", "title", "service"} & changes.keys():
        inc.error_signature = agent.extract_signature(inc)
    if "status" in changes:
        learning.timeline(db, inc, "status", f"Status changed to {inc.status}")
    elif changes:
        learning.timeline(db, inc, "edited", "Incident details edited: " + ", ".join(sorted(changes)))
    await db.commit()
    return inc


@router.delete("/incidents/{incident_id}", status_code=204)
async def delete_incident(incident_id: str, p: Principal = Depends(require("incident:read")),
                          db: AsyncSession = Depends(get_session)):
    inc = await scoped_incident(db, p, incident_id)
    if not (p.can("incident:delete_any") or (p.can("incident:delete_own") and inc.owner_id == p.user.id)):
        raise HTTPException(status_code=403, detail=f"Your role ({p.role}) cannot delete this incident")
    docs = (await db.scalars(select(MemoryEvent.document_id).where(
        MemoryEvent.incident_id == inc.id, MemoryEvent.operation == "retain",
        MemoryEvent.status == "success"))).all()
    for doc in set(d for d in docs if d):
        await hindsight.delete_document(db, owner_id=p.user.id, team_id=inc.team_id, document_id=doc)
    cache.bump(cache.scope_key(inc.owner_id, inc.team_id))
    await db.delete(inc)
    await db.commit()
    return Response(status_code=204)


@router.post("/incidents/{incident_id}/investigate", response_model=InvestigateResponse)
async def investigate(incident_id: str, body: InvestigateRequest, p: Principal = Depends(ai_rate_limit),
                      db: AsyncSession = Depends(get_session)):
    inc = await scoped_incident(db, p, incident_id)
    user = p.user
    try:
        out = await agent.investigate(db, user, inc, body.mode)
    except agent.AgentError as exc:
        await db.commit()  # keep the memory audit trail
        raise HTTPException(status_code=exc.status, detail=str(exc))
    except hindsight.HindsightError as exc:
        await db.commit()
        raise HTTPException(status_code=502, detail=f"Memory recall failed: {exc}")
    inv = Investigation(incident_id=inc.id, owner_id=user.id, team_id=inc.team_id, mode=body.mode, result=out["result"],
                        memories_used=out["memories_used"], recall_query=out["recall_query"],
                        tool_calls=out["tool_calls"], model=out["model"], latency_ms=out["latency_ms"])
    db.add(inv)
    if inc.status == "new":
        inc.status = "investigating"
    await db.flush()
    learning.timeline(db, inc, "investigation",
                      f"{'Memory-informed' if body.mode == 'memory' else 'Baseline (no memory)'} investigation — "
                      f"{len(out['memories_used'])} memories recalled, confidence {out['result']['confidence_percent']}%")
    if out["result"].get("suggested_resolution"):
        db.add(ResolutionAttempt(incident_id=inc.id, owner_id=user.id, team_id=inc.team_id, investigation_id=inv.id,
                                 action=out["result"]["suggested_resolution"], outcome="suggested"))
    await db.commit()
    retained, retain_error = False, None
    if body.mode == "memory" and inc.team_id:
        learning.timeline(db, inc, "retain_skipped",
                          "Report not retained: team memory stores only engineer-verified or failed outcomes")
        await db.commit()
    elif body.mode == "memory" and learning.may_retain_report(inc, user):
        try:
            await learning.retain_report(db, user, inc, inv)
            learning.timeline(db, inc, "retain", "Incident report retained in Hindsight (marked unverified)")
            retained = True
        except hindsight.HindsightError as exc:
            retain_error = str(exc)
        await db.commit()
    return InvestigateResponse(investigation=InvestigationOut.model_validate(inv), retained_report=retained,
                               retain_error=retain_error)


@router.post("/incidents/{incident_id}/resolutions", response_model=ResolutionResponse, status_code=201)
async def add_resolution(incident_id: str, body: ResolutionCreate, p: Principal = Depends(require("resolution:record")),
                         db: AsyncSession = Depends(get_session)):
    inc = await scoped_incident(db, p, incident_id)
    user = p.user
    if body.outcome == "verified_success" and len(body.root_cause.strip()) < 3:
        raise HTTPException(status_code=422, detail="A verified resolution needs the confirmed root cause")
    att = ResolutionAttempt(incident_id=inc.id, owner_id=user.id, team_id=inc.team_id, **body.model_dump())
    db.add(att)
    label = {"approved": "approved for testing", "verified_success": "VERIFIED as successful", "failed": "marked FAILED"}
    learning.timeline(db, inc, f"resolution_{body.outcome}", f"Resolution {label[body.outcome]}: {body.action[:160]}")
    if body.outcome == "verified_success":
        inc.status = "resolved"
        inc.root_cause = body.root_cause.strip()
        inc.resolution_summary = body.action.strip()
    await db.commit()
    retain_error = None
    if body.outcome in ("verified_success", "failed"):
        try:
            att.hindsight_document_id = await learning.retain_outcome(db, user, inc, att)
            att.retained = True
            learning.timeline(db, inc, "retain", f"{'Verified resolution' if body.outcome == 'verified_success' else 'Failed attempt'} retained in Hindsight")
        except hindsight.HindsightError as exc:
            retain_error = str(exc)
        await db.commit()
    return ResolutionResponse(resolution=ResolutionOut.model_validate(att), retain_error=retain_error)


@router.post("/resolutions/{resolution_id}/retain", response_model=ResolutionResponse)
async def retry_retain(resolution_id: str, p: Principal = Depends(require("resolution:record")),
                       db: AsyncSession = Depends(get_session)):
    user = p.user
    att = await db.scalar(select(ResolutionAttempt).where(ResolutionAttempt.id == resolution_id,
                                                          in_scope(ResolutionAttempt, p)))
    if not att:
        raise HTTPException(status_code=404, detail="Resolution not found")
    if att.outcome not in ("verified_success", "failed"):
        raise HTTPException(status_code=409, detail="Only verified or failed outcomes are retained")
    inc = await scoped_incident(db, p, att.incident_id)
    try:
        att.hindsight_document_id = await learning.retain_outcome(db, user, inc, att)
        att.retained = True
    except hindsight.HindsightError as exc:
        await db.commit()
        raise HTTPException(status_code=502, detail=str(exc))
    await db.commit()
    return ResolutionResponse(resolution=ResolutionOut.model_validate(att))


@router.get("/incidents/{incident_id}/chat", response_model=list[ChatMessageOut])
async def chat_history(incident_id: str, p: Principal = Depends(require("incident:read")),
                       db: AsyncSession = Depends(get_read_session)):
    inc = await scoped_incident(db, p, incident_id)
    rows = (await db.scalars(select(ChatMessage).where(ChatMessage.incident_id == inc.id)
                             .order_by(ChatMessage.created_at.desc()).limit(200))).all()
    return list(reversed(rows))  # latest 200 messages, oldest first


@router.post("/incidents/{incident_id}/chat", response_model=ChatMessageOut)
async def chat(incident_id: str, body: ChatRequest, p: Principal = Depends(ai_rate_limit),
               db: AsyncSession = Depends(get_session)):
    inc = await scoped_incident(db, p, incident_id)
    user = p.user
    history = [{"role": m.role, "content": m.content} for m in reversed((await db.scalars(
        select(ChatMessage).where(ChatMessage.incident_id == inc.id).order_by(ChatMessage.created_at.desc()).limit(40))).all())]
    latest = await db.scalar(select(Investigation).where(Investigation.incident_id == inc.id)
                             .order_by(Investigation.created_at.desc()).limit(1))
    db.add(ChatMessage(incident_id=inc.id, owner_id=user.id, role="user", content=body.message, payload={}))
    try:
        out = await agent.chat(db, user, inc, latest.result if latest else None, history, body.message)
    except (agent.AgentError, hindsight.HindsightError) as exc:
        await db.rollback()
        raise HTTPException(status_code=getattr(exc, "status", 502) or 502, detail=str(exc))
    msg = ChatMessage(incident_id=inc.id, owner_id=user.id, role="assistant", content=out["answer"],
                      payload={k: out[k] for k in ("evidence", "assumptions", "uncertainty", "referenced_memory_ids", "memories")})
    db.add(msg)
    await db.commit()
    return msg


# ---------------- handoffs ----------------
HANDOFF_RECEIVER_ROLES = ("owner", "admin", "engineer")
OPEN_STATUSES = ("new", "investigating")


@router.post("/incidents/{incident_id}/handoffs", response_model=HandoffOut, status_code=201)
async def create_handoff(incident_id: str, body: HandoffCreate, p: Principal = Depends(require("incident:write")),
                         db: AsyncSession = Depends(get_session)):
    """Hand an open team incident to a teammate who can act on it (owner/admin/engineer), with a note."""
    inc = await scoped_incident(db, p, incident_id)
    if not inc.team_id:
        raise HTTPException(status_code=400, detail="Handoffs are only available for team incidents")
    if inc.status not in OPEN_STATUSES:
        raise HTTPException(status_code=409, detail=f"Only open incidents can be handed off (this one is {inc.status})")
    if body.to_user_id == p.user.id:
        raise HTTPException(status_code=400, detail="You cannot hand an incident off to yourself")
    target = await db.get(TeamMember, (inc.team_id, body.to_user_id))
    if not target:
        raise HTTPException(status_code=404, detail="Recipient is not a member of this team")
    if target.role not in HANDOFF_RECEIVER_ROLES:
        raise HTTPException(status_code=400, detail=f"A {target.role} cannot receive incident assignments")
    to_user = await db.get(User, body.to_user_id)
    h = Handoff(incident_id=inc.id, team_id=inc.team_id, from_user_id=p.user.id, to_user_id=body.to_user_id,
                note=body.note.strip())
    db.add(h)
    inc.assignee_id = body.to_user_id
    learning.timeline(db, inc, "handoff", f"{p.user.display_name} handed this incident to {to_user.display_name}: {h.note}")
    await db.flush()
    audit(db, team_id=inc.team_id, actor_id=p.user.id, action="incident.handoff", target_type="incident", target_id=inc.id,
          detail={"ref": f"INC-{inc.ref}", "to_user_id": body.to_user_id, "handoff_id": h.id})
    await db.commit()
    return HandoffOut(id=h.id, from_user_id=p.user.id, from_name=p.user.display_name, to_user_id=to_user.id,
                      to_name=to_user.display_name, note=h.note, created_at=h.created_at)


# ---------------- similar-incident alerts (Hindsight meaning-based recall) ----------------
SIMILAR_MIN_SEMANTIC = float(os.environ.get("SIMILAR_MIN_SEMANTIC", "0.70"))


@router.get("/incidents/{incident_id}/similar", response_model=SimilarOut)
async def similar_incidents(incident_id: str, p: Principal = Depends(require("memory:recall")),
                            db: AsyncSession = Depends(get_session)):
    """Verified fixes in this workspace's memory that are semantically close to this incident.

    Only `world`/`experience` memories whose metadata says outcome=verified_success count (observations are
    unattributed summaries). A memory must reach SIMILAR_MIN_SEMANTIC (Hindsight semantic score), calibrated on real
    recalls in this bank: the best memory of a genuinely related incident scored 0.77-0.78, while unrelated incidents
    reached up to 0.62-0.63 (incident write-ups share vocabulary), so 0.70 separates them.
    """
    inc = await scoped_incident(db, p, incident_id)
    key = f"similar:{inc.id}"
    hit = cache.get(p.scope_key, key)
    if hit is not None:
        return hit
    query = f"{inc.title}. {inc.error_message[:600]} Service {inc.service}."
    try:
        results = await hindsight.recall(db, owner_id=p.user.id, team_id=inc.team_id, query=query, budget="low",
                                         purpose="similar_alert")
    except hindsight.HindsightError as exc:
        await db.commit()
        raise HTTPException(status_code=502, detail=str(exc))
    await db.commit()
    verified = [r for r in results if r["type"] != "observation" and r["metadata"].get("outcome") == "verified_success"
                and r["metadata"].get("incident_id") and r["metadata"]["incident_id"] != inc.id]
    best: dict[str, dict] = {}
    below = 0
    for r in verified:
        sem = r["scores"].get("semantic") or 0.0
        if sem < SIMILAR_MIN_SEMANTIC:
            below += 1
            continue
        b = best.setdefault(r["metadata"]["incident_id"], {"semantic": 0.0, "keyword": None, "texts": []})
        if sem > b["semantic"]:
            b["semantic"], b["keyword"] = sem, r["scores"].get("keyword")
        if len(b["texts"]) < 2 and r.get("text"):
            b["texts"].append(r["text"][:400])
    matches: list[SimilarMatch] = []
    if best:
        # PostgreSQL is the source of truth: the incident must still exist in this workspace and have a verified fix
        rows = {i.id: i for i in (await db.scalars(select(Incident).where(in_scope(Incident, p), Incident.id.in_(best)))).all()}
        fixes = {}
        for a, name in (await db.execute(
                select(ResolutionAttempt, User.display_name).join(User, User.id == ResolutionAttempt.owner_id, isouter=True)
                .where(ResolutionAttempt.incident_id.in_(list(rows)), ResolutionAttempt.outcome == "verified_success")
                .order_by(ResolutionAttempt.created_at.desc()))).all():
            fixes.setdefault(a.incident_id, SimilarFix(action=a.action, root_cause=a.root_cause, verified_at=a.created_at,
                                                       verified_by=name or "former member"))
        for iid, b in sorted(best.items(), key=lambda kv: -kv[1]["semantic"]):
            other = rows.get(iid)
            if not other or iid not in fixes:
                continue
            matches.append(SimilarMatch(incident_id=iid, ref=f"INC-{other.ref}", title=other.title, service=other.service,
                                        status=other.status, semantic=round(b["semantic"], 3),
                                        keyword=round(b["keyword"], 3) if b["keyword"] is not None else None,
                                        memory_texts=b["texts"], fix=fixes[iid]))
    out = SimilarOut(threshold=SIMILAR_MIN_SEMANTIC, considered=len(results), below_threshold=below, matches=matches[:5])
    cache.put(p.scope_key, key, out, ttl=300)
    return out
