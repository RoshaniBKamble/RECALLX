"""Self-learning: turning investigations and engineer feedback into Hindsight memories."""
from sqlalchemy.ext.asyncio import AsyncSession

from models.tables import Incident, Investigation, ResolutionAttempt, TimelineEvent, User
from services import hindsight


def _meta(inc: Incident, kind: str, outcome: str) -> dict:
    return {"incident_id": inc.id, "incident_ref": f"INC-{inc.ref}", "kind": kind, "outcome": outcome,
            "service": inc.service, "severity": inc.severity, "environment": inc.environment,
            "demo": "true" if inc.is_demo else "false"}


def _tags(inc: Incident) -> list[str]:
    return [f"incident:{inc.id}", f"service:{inc.service.lower()}"]


def report_doc_id(inc: Incident) -> str:
    return f"recallx-{inc.id}-report"


async def retain_report(db: AsyncSession, user: User, inc: Incident, inv: Investigation) -> None:
    r = inv.result
    causes = "; ".join(f"{c['cause']} (likelihood {c['likelihood']})" for c in r.get("possible_root_causes", [])[:4])
    content = (
        f"RECALLX incident report INC-{inc.ref} — root cause NOT yet verified by an engineer.\n"
        f"Title: {inc.title}\nService: {inc.service}\nEnvironment: {inc.environment}\nSeverity: {inc.severity}\n"
        f"Occurred at: {inc.occurred_at.isoformat()}\nError signature: {inc.error_signature}\n"
        f"Error message: {inc.error_message[:800]}\nDescription: {inc.description[:1500]}\n"
        f"Log excerpt: {inc.logs[:1500]}\n"
        f"Unverified AI hypotheses: {causes}\n"
        f"Suggested diagnostics: {'; '.join(r.get('diagnostic_steps', [])[:5])}"
    )
    await hindsight.retain(db, owner_id=user.id, incident_id=inc.id, document_id=report_doc_id(inc), content=content,
                           context="engineering incident report (unverified investigation)",
                           metadata=_meta(inc, "report", "unverified"), extra_tags=_tags(inc),
                           timestamp=inc.occurred_at.isoformat())


async def retain_outcome(db: AsyncSession, user: User, inc: Incident, att: ResolutionAttempt) -> str:
    doc_id = f"recallx-{inc.id}-outcome-{att.id[:8]}"
    who = user.display_name or "an engineer"
    if att.outcome == "verified_success":
        content = (
            f"VERIFIED SUCCESSFUL RESOLUTION for incident INC-{inc.ref} on service {inc.service} ({inc.environment}).\n"
            f"Symptom: {inc.title}\nError signature: {inc.error_signature}\nError message: {inc.error_message[:600]}\n"
            f"Confirmed root cause (verified by {who}): {att.root_cause}\n"
            f"Resolution that fixed it: {att.action}\nLesson learned / notes: {att.notes or 'none'}"
        )
        ctx = "engineer-verified incident resolution"
    else:
        content = (
            f"FAILED RESOLUTION ATTEMPT for incident INC-{inc.ref} on service {inc.service} ({inc.environment}).\n"
            f"Symptom: {inc.title}\nError signature: {inc.error_signature}\n"
            f"Action tried that DID NOT resolve the incident: {att.action}\n"
            f"Engineer notes on why it failed: {att.notes or 'none'}"
        )
        ctx = "failed incident resolution attempt"
    await hindsight.retain(db, owner_id=user.id, incident_id=inc.id, document_id=doc_id, content=content, context=ctx,
                           metadata=_meta(inc, "outcome", att.outcome), extra_tags=_tags(inc))
    return doc_id


def timeline(db: AsyncSession, inc: Incident, kind: str, message: str) -> None:
    db.add(TimelineEvent(incident_id=inc.id, owner_id=inc.owner_id, kind=kind, message=message))
