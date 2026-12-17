"""teams, memberships, invites; team_id scope on workspace data; dashboard indexes

Revision ID: 0002_teams
Revises: 0001_initial
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_teams"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)
SCOPED = ["incidents", "investigations", "resolution_attempts", "memory_events"]


def upgrade() -> None:
    op.create_table(
        "teams",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("created_by", sa.String(64), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_table(
        "team_members",
        sa.Column("team_id", sa.String(36), sa.ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_index("ix_team_members_user_id", "team_members", ["user_id"])
    op.create_table(
        "team_invites",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("team_id", sa.String(36), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("invited_by", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("accepted_at", TS, nullable=True),
    )
    op.create_index("ix_team_invites_team_id", "team_invites", ["team_id"])
    op.create_index("ix_team_invites_email", "team_invites", ["email"])
    op.create_index("uq_team_invites_pending", "team_invites", ["team_id", "email"], unique=True,
                    postgresql_where=sa.text("status = 'pending'"))
    for t in SCOPED:
        op.add_column(t, sa.Column("team_id", sa.String(36), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=True))
    op.create_index("ix_incidents_team_created", "incidents", ["team_id", "created_at"])
    op.create_index("ix_investigations_team_created", "investigations", ["team_id", "created_at"])
    op.create_index("ix_investigations_owner_created", "investigations", ["owner_id", "created_at"])
    op.create_index("ix_resolutions_team_created", "resolution_attempts", ["team_id", "created_at"])
    op.create_index("ix_resolutions_owner_created", "resolution_attempts", ["owner_id", "created_at"])
    op.create_index("ix_memory_events_team_created", "memory_events", ["team_id", "created_at"])


def downgrade() -> None:
    for ix, t in [("ix_memory_events_team_created", "memory_events"), ("ix_resolutions_owner_created", "resolution_attempts"),
                  ("ix_resolutions_team_created", "resolution_attempts"), ("ix_investigations_owner_created", "investigations"),
                  ("ix_investigations_team_created", "investigations"), ("ix_incidents_team_created", "incidents")]:
        op.drop_index(ix, table_name=t)
    for t in SCOPED:
        op.drop_column(t, "team_id")
    op.drop_table("team_invites")
    op.drop_table("team_members")
    op.drop_table("teams")
