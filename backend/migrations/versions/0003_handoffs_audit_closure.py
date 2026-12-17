"""handoffs, audit log, team closure, incident assignee

Revision ID: 0003_handoffs_audit
Revises: 0002_teams
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_handoffs_audit"
down_revision = "0002_teams"
branch_labels = None
depends_on = None
TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.add_column("teams", sa.Column("status", sa.String(16), nullable=False, server_default="active"))
    op.add_column("teams", sa.Column("closed_at", TS, nullable=True))
    op.add_column("teams", sa.Column("closed_by", sa.String(64), nullable=True))
    op.add_column("incidents", sa.Column("assignee_id", sa.String(64), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.create_index("ix_incidents_assignee_id", "incidents", ["assignee_id"])
    op.create_table(
        "handoffs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("incident_id", sa.String(36), sa.ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("team_id", sa.String(36), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_user_id", sa.String(64), nullable=False),
        sa.Column("to_user_id", sa.String(64), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_index("ix_handoffs_incident_id", "handoffs", ["incident_id"])
    op.create_index("ix_handoffs_team_id", "handoffs", ["team_id"])
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
        sa.Column("team_id", sa.String(36), nullable=True),
        sa.Column("actor_id", sa.String(64), nullable=False),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("target_type", sa.String(32), nullable=True),
        sa.Column("target_id", sa.String(64), nullable=True),
        sa.Column("detail", sa.JSON(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_index("ix_audit_logs_team_created", "audit_logs", ["team_id", "created_at"])


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("handoffs")
    op.drop_index("ix_incidents_assignee_id", table_name="incidents")
    op.drop_column("incidents", "assignee_id")
    for c in ("closed_by", "closed_at", "status"):
        op.drop_column("teams", c)
