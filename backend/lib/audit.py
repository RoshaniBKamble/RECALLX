"""Audit logging for team actions. Rows are only ever inserted (no update/delete paths exist)."""
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from models.tables import AuditLog

log = logging.getLogger("recallx.audit")


def audit(db: AsyncSession, *, team_id: str | None, actor_id: str, action: str, target_type: str | None = None,
          target_id: str | None = None, detail: dict | None = None) -> None:
    """Stage an audit row in the caller's transaction, so it commits (or rolls back) with the action itself."""
    db.add(AuditLog(team_id=team_id, actor_id=actor_id, action=action, target_type=target_type, target_id=target_id,
                    detail=detail or {}))
    log.info("audit team=%s actor=%s action=%s target=%s:%s", team_id, actor_id, action, target_type, target_id)
