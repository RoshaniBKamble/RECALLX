"""initial RECALLX schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-17
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("email", sa.String(320), nullable=True),
        sa.Column("display_name", sa.String(120), nullable=False, server_default=""),
        sa.Column("team", sa.String(120), nullable=False, server_default=""),
        sa.Column("role_title", sa.String(120), nullable=False, server_default="Engineer"),
        sa.Column("recall_budget", sa.String(8), nullable=False, server_default="mid"),
        sa.Column("auto_retain_reports", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", TS, nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", TS, nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "incidents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ref", sa.Integer, sa.Identity(start=1001), nullable=False, unique=True),
        sa.Column("owner_id", sa.String(64), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("error_message", sa.Text, nullable=False, server_default=""),
        sa.Column("logs", sa.Text, nullable=False, server_default=""),
        sa.Column("service", sa.String(120), nullable=False),
        sa.Column("environment", sa.String(40), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="new"),
        sa.Column("error_signature", sa.String(300), nullable=False, server_default=""),
        sa.Column("occurred_at", TS, nullable=False, server_default=sa.func.now()),
        sa.Column("root_cause", sa.Text, nullable=True),
        sa.Column("resolution_summary", sa.Text, nullable=True),
        sa.Column("is_demo", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("demo_key", sa.String(40), nullable=True),
        sa.Column("created_at", TS, nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", TS, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_incidents_owner_id", "incidents", ["owner_id"])
    op.create_index("ix_incidents_service", "incidents", ["service"])
    op.create_index("ix_incidents_owner_created", "incidents", ["owner_id", "created_at"])

    op.create_table(
        "investigations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("incident_id", sa.String(36), sa.ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.String(64), nullable=False),
        sa.Column("mode", sa.String(16), nullable=False),
        sa.Column("result", sa.JSON, nullable=False),
        sa.Column("memories_used", sa.JSON, nullable=False),
        sa.Column("recall_query", sa.Text, nullable=False, server_default=""),
        sa.Column("tool_calls", sa.JSON, nullable=False),
        sa.Column("model", sa.String(80), nullable=False),
        sa.Column("latency_ms", sa.Integer, nullable=False, server_default="0"),
        sa.Column("created_at", TS, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_investigations_incident_id", "investigations", ["incident_id"])
    op.create_index("ix_investigations_owner_id", "investigations", ["owner_id"])

    op.create_table(
        "resolution_attempts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("incident_id", sa.String(36), sa.ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.String(64), nullable=False),
        sa.Column("investigation_id", sa.String(36), nullable=True),
        sa.Column("action", sa.Text, nullable=False),
        sa.Column("outcome", sa.String(24), nullable=False),
        sa.Column("root_cause", sa.Text, nullable=False, server_default=""),
        sa.Column("notes", sa.Text, nullable=False, server_default=""),
        sa.Column("retained", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("hindsight_document_id", sa.String(120), nullable=True),
        sa.Column("created_at", TS, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_resolution_attempts_incident_id", "resolution_attempts", ["incident_id"])
    op.create_index("ix_resolution_attempts_owner_id", "resolution_attempts", ["owner_id"])

    op.create_table(
        "memory_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(64), nullable=False),
        sa.Column("incident_id", sa.String(36), sa.ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("operation", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("query", sa.Text, nullable=False, server_default=""),
        sa.Column("document_id", sa.String(120), nullable=True),
        sa.Column("result_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("latency_ms", sa.Integer, nullable=False, server_default="0"),
        sa.Column("detail", sa.JSON, nullable=False),
        sa.Column("error", sa.Text, nullable=True),
        sa.Column("created_at", TS, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_memory_events_owner_id", "memory_events", ["owner_id"])
    op.create_index("ix_memory_events_incident_id", "memory_events", ["incident_id"])
    op.create_index("ix_memory_events_owner_created", "memory_events", ["owner_id", "created_at"])

    op.create_table(
        "timeline_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("incident_id", sa.String(36), sa.ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("message", sa.Text, nullable=False),
        sa.Column("created_at", TS, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_timeline_events_incident_id", "timeline_events", ["incident_id"])

    op.create_table(
        "chat_messages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("incident_id", sa.String(36), sa.ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.String(64), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("payload", sa.JSON, nullable=False),
        sa.Column("created_at", TS, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_chat_messages_incident_id", "chat_messages", ["incident_id"])


def downgrade() -> None:
    for t in ["chat_messages", "timeline_events", "memory_events", "resolution_attempts", "investigations", "incidents", "users"]:
        op.drop_table(t)
