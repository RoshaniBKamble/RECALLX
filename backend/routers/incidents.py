"""Incident management, AI investigation, resolution feedback and workspace chat."""
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from deps import ai_rate_limit, current_user
from lib.pg import get_session
from models.schemas import (ChatMessageOut, ChatRequest, IncidentCreate, IncidentDetail, IncidentList, IncidentOut,
                            IncidentUpdate, InvestigateRequest, InvestigateResponse, InvestigationOut, RelatedIncident,
                            ResolutionCreate, ResolutionOut, ResolutionResponse, TimelineOut)
from models.tables import ChatMessage, Incident, Investigation, MemoryEvent, ResolutionAttempt, TimelineEvent, User
from services import agent, hindsight, learning

router = APIRouter(tags=["incidents"])
log = logging.getLogger("recallx.incidents")


async def owned_incident(db: AsyncSession, user: User, incident_id: str) -> Incident:
    inc = await db.scalar(select(Incident).where(Incident.id == incident_id, Incident.owner_id == user.id))
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    return inc


async def create_incident_row(db: AsyncSession, user: User, body: IncidentCreate, **extra) -> Incident:
    data = body.model_dump()
    data["occurred_at"] = data["occurred_at"] or datetime.now(timezone.utc)
    inc = Incident(owner_id=user.id, status="new", **data, **extra)
    db.add(inc)
    await db.flush()
    inc.error_signature = agent.extract_signature(inc)
    learning.timeline(db, inc, "created", f"Incident reported by {user.display_name or 'engineer'}")
    await db.commit()
    return inc


@router.get("/incidents", response_model=IncidentList)
async def list_incidents(
    q: str | None = Query(None, max_length=200), severity: str | None = None, status: str | None = None,
    service: str | None = None, limit: int = Query(100, le=500), offset: int = 0,
    user: User = Depends(current_user), db: AsyncSession = Depends(get_session),
):
    stmt = select(Incident).where(Incident.owner_id == user.id)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Incident.title.ilike(like), Incident.description.ilike(like),
                              Incident.error_message.ilike(like), Incident.error_signature.ilike(like)))
    if severity:
        stmt = stmt.where(Incident.severity == severity)
    if status:
        stmt = stmt.where(Incident.status == status)
    if service:
        stmt = stmt.where(Incident.service == service)
    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = (await db.scalars(stmt.order_by(Incident.created_at.desc()).limit(limit).offset(offset))).all()
    return IncidentList(items=[IncidentOut.model_validate(r) for r in rows], total=total or 0)


@router.get("/incidents/services", response_model=list[str])
async def list_services(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    rows = await db.scalars(select(Incident.service).where(Incident.owner_id == user.id).distinct())
    return sorted(rows.all())


@router.post("/incidents", response_model=IncidentOut, status_code=201)
async def create_incident(body: IncidentCreate, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    inc = await create_incident_row(db, user, body)
    log.info("incident created ref=%s owner=%s", inc.ref, user.id)
    return inc


@router.get("/incidents/{incident_id}", response_model=IncidentDetail)
async def get_incident(incident_id: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    inc = await owned_incident(db, user, incident_id)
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
            Incident.owner_id == user.id, Incident.ref.in_(nums)))).all()} if nums else {}
        for r in latest_mem.result.get("related_incidents", []):
            ref = r.get("incident_ref", "")
            num = int(ref.split("-")[1]) if ref.startswith("INC-") and ref.split("-")[1].isdigit() else None
            other = found.get(num) if num else None
            related.append(RelatedIncident(incident_id=other.id if other else None, ref=ref,
                                           title=other.title if other else None, status=other.status if other else None,
                                           relationship=r.get("relationship", ""), explanation=r.get("explanation", ""),
                                           memory_ids=r.get("memory_ids", [])))
    return IncidentDetail(incident=IncidentOut.model_validate(inc),
                          investigations=[InvestigationOut.model_validate(i) for i in invs],
                          resolutions=[ResolutionOut.model_validate(r) for r in res],
                          timeline=[TimelineOut.model_validate(t) for t in tl], related=related)


@router.patch("/incidents/{incident_id}", response_model=IncidentOut)
async def update_incident(incident_id: str, body: IncidentUpdate, user: User = Depends(current_user),
                          db: AsyncSession = Depends(get_session)):
    inc = await owned_incident(db, user, incident_id)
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
async def delete_incident(incident_id: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    inc = await owned_incident(db, user, incident_id)
    docs = (await db.scalars(select(MemoryEvent.document_id).where(
        MemoryEvent.incident_id == inc.id, MemoryEvent.operation == "retain",
        MemoryEvent.status == "success"))).all()
    for doc in set(d for d in docs if d):
        await hindsight.delete_document(db, owner_id=user.id, document_id=doc)
    await db.delete(inc)
    await db.commit()
    return Response(status_code=204)


@router.post("/incidents/{incident_id}/investigate", response_model=InvestigateResponse)
async def investigate(incident_id: str, body: InvestigateRequest, user: User = Depends(ai_rate_limit),
                      db: AsyncSession = Depends(get_session)):
    inc = await owned_incident(db, user, incident_id)
    try:
        out = await agent.investigate(db, user, inc, body.mode)
    except agent.AgentError as exc:
        await db.commit()  # keep the memory audit trail
        raise HTTPException(status_code=exc.status, detail=str(exc))
    except hindsight.HindsightError as exc:
        await db.commit()
        raise HTTPException(status_code=502, detail=f"Memory recall failed: {exc}")
    inv = Investigation(incident_id=inc.id, owner_id=user.id, mode=body.mode, result=out["result"],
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
        db.add(ResolutionAttempt(incident_id=inc.id, owner_id=user.id, investigation_id=inv.id,
                                 action=out["result"]["suggested_resolution"], outcome="suggested"))
    await db.commit()
    retained, retain_error = False, None
    if body.mode == "memory" and user.auto_retain_reports:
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
async def add_resolution(incident_id: str, body: ResolutionCreate, user: User = Depends(current_user),
                         db: AsyncSession = Depends(get_session)):
    inc = await owned_incident(db, user, incident_id)
    if body.outcome == "verified_success" and len(body.root_cause.strip()) < 3:
        raise HTTPException(status_code=422, detail="A verified resolution needs the confirmed root cause")
    att = ResolutionAttempt(incident_id=inc.id, owner_id=user.id, **body.model_dump())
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
async def retry_retain(resolution_id: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    att = await db.scalar(select(ResolutionAttempt).where(ResolutionAttempt.id == resolution_id,
                                                          ResolutionAttempt.owner_id == user.id))
    if not att:
        raise HTTPException(status_code=404, detail="Resolution not found")
    if att.outcome not in ("verified_success", "failed"):
        raise HTTPException(status_code=409, detail="Only verified or failed outcomes are retained")
    inc = await owned_incident(db, user, att.incident_id)
    try:
        att.hindsight_document_id = await learning.retain_outcome(db, user, inc, att)
        att.retained = True
    except hindsight.HindsightError as exc:
        await db.commit()
        raise HTTPException(status_code=502, detail=str(exc))
    await db.commit()
    return ResolutionResponse(resolution=ResolutionOut.model_validate(att))


@router.get("/incidents/{incident_id}/chat", response_model=list[ChatMessageOut])
async def chat_history(incident_id: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    inc = await owned_incident(db, user, incident_id)
    rows = (await db.scalars(select(ChatMessage).where(ChatMessage.incident_id == inc.id)
                             .order_by(ChatMessage.created_at.asc()))).all()
    return rows


@router.post("/incidents/{incident_id}/chat", response_model=ChatMessageOut)
async def chat(incident_id: str, body: ChatRequest, user: User = Depends(ai_rate_limit),
               db: AsyncSession = Depends(get_session)):
    inc = await owned_incident(db, user, incident_id)
    history = [{"role": m.role, "content": m.content} for m in (await db.scalars(
        select(ChatMessage).where(ChatMessage.incident_id == inc.id).order_by(ChatMessage.created_at.asc()))).all()]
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
