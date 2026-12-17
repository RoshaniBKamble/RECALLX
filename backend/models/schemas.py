"""Pydantic v2 request/response models. Mirrored by hand in frontend/src/lib/types.ts."""
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Severity = Literal["critical", "high", "medium", "low"]
Status = Literal["new", "investigating", "resolved", "closed"]
Environment = Literal["production", "staging", "development", "qa"]
Outcome = Literal["suggested", "approved", "verified_success", "failed"]
Budget = Literal["low", "mid", "high"]


class Orm(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserOut(Orm):
    id: str
    email: str | None
    display_name: str
    team: str
    role_title: str
    recall_budget: str
    auto_retain_reports: bool
    created_at: datetime


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str | None = Field(None, min_length=1, max_length=120)
    team: str | None = Field(None, max_length=120)
    role_title: str | None = Field(None, max_length=120)
    recall_budget: Budget | None = None
    auto_retain_reports: bool | None = None


class ActivityOut(BaseModel):
    incidents: int
    investigations: int
    resolutions_verified: int
    memories_retained: int
    recalls: int
    reflections: int


class IncidentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=1, max_length=20000)
    error_message: str = Field("", max_length=10000)
    logs: str = Field("", max_length=50000)
    service: str = Field(min_length=1, max_length=120)
    environment: Environment
    severity: Severity
    occurred_at: datetime | None = None


class IncidentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(None, min_length=3, max_length=200)
    description: str | None = Field(None, min_length=1, max_length=20000)
    error_message: str | None = Field(None, max_length=10000)
    logs: str | None = Field(None, max_length=50000)
    service: str | None = Field(None, min_length=1, max_length=120)
    environment: Environment | None = None
    severity: Severity | None = None
    status: Status | None = None
    occurred_at: datetime | None = None


class IncidentOut(Orm):
    id: str
    ref: int
    team_id: str | None
    owner_id: str
    title: str
    description: str
    error_message: str
    logs: str
    service: str
    environment: str
    severity: str
    status: str
    error_signature: str
    occurred_at: datetime
    root_cause: str | None
    resolution_summary: str | None
    is_demo: bool
    demo_key: str | None
    created_at: datetime
    updated_at: datetime


class IncidentList(BaseModel):
    items: list[IncidentOut]
    total: int


class InvestigateRequest(BaseModel):
    mode: Literal["memory", "baseline"] = "memory"


class InvestigationOut(Orm):
    id: str
    incident_id: str
    mode: str
    result: dict[str, Any]
    memories_used: list[dict[str, Any]]
    recall_query: str
    tool_calls: list[dict[str, Any]]
    model: str
    latency_ms: int
    created_at: datetime


class InvestigateResponse(BaseModel):
    investigation: InvestigationOut
    retained_report: bool
    retain_error: str | None = None


class ResolutionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: str = Field(min_length=3, max_length=5000)
    outcome: Literal["approved", "verified_success", "failed"]
    root_cause: str = Field("", max_length=5000)
    notes: str = Field("", max_length=5000)
    investigation_id: str | None = None


class ResolutionOut(Orm):
    id: str
    incident_id: str
    investigation_id: str | None
    action: str
    outcome: str
    root_cause: str
    notes: str
    retained: bool
    hindsight_document_id: str | None
    created_at: datetime


class ResolutionResponse(BaseModel):
    resolution: ResolutionOut
    retain_error: str | None = None


class TimelineOut(Orm):
    id: str
    kind: str
    message: str
    created_at: datetime


class RelatedIncident(BaseModel):
    incident_id: str | None
    ref: str
    title: str | None
    status: str | None
    relationship: str
    explanation: str
    memory_ids: list[str]


class IncidentDetail(BaseModel):
    incident: IncidentOut
    investigations: list[InvestigationOut]
    resolutions: list[ResolutionOut]
    timeline: list[TimelineOut]
    related: list[RelatedIncident]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class ChatMessageOut(Orm):
    id: str
    role: str
    content: str
    payload: dict[str, Any]
    created_at: datetime


class MemoryEventOut(Orm):
    id: str
    incident_id: str | None
    operation: str
    status: str
    query: str
    document_id: str | None
    result_count: int
    latency_ms: int
    detail: dict[str, Any]
    error: str | None
    created_at: datetime


class RecallRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    budget: Budget = "mid"


class RecallResponse(BaseModel):
    results: list[dict[str, Any]]
    event_id: str | None


class ReflectRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    budget: Budget = "low"


class ReflectResponse(BaseModel):
    text: str
    based_on: list[dict[str, Any]]


class MemoryStatus(BaseModel):
    configured: bool
    reachable: bool
    bank_id: str
    error: str | None
    retained_documents: int
    recalls: int
    reflections: int
    errors: int


class CountItem(BaseModel):
    key: str
    count: int


class TrendPoint(BaseModel):
    date: str
    created: int
    resolved: int


class ModeStats(BaseModel):
    mode: str
    investigations: int
    avg_confidence: float
    avg_memories: float
    verified_basis: int


class AnalyticsOut(BaseModel):
    total: int
    active: int
    resolved: int
    critical: int
    recurring: int
    by_severity: list[CountItem]
    by_status: list[CountItem]
    by_service: list[CountItem]
    outcomes: list[CountItem]
    memory_ops: list[CountItem]
    trend: list[TrendPoint]
    recurring_signatures: list[CountItem]
    modes: list[ModeStats]
    avg_recall_latency_ms: int
    computed_at: datetime


class ResolvedPoint(BaseModel):
    incident_id: str
    ref: str
    title: str
    resolved_at: datetime
    ttr_minutes: float  # occurred_at -> first engineer-verified fix
    learned_before: int  # confirmed outcomes retained in this workspace before the incident was reported
    confidence: int | None  # latest memory-mode investigation; None if never investigated with memory
    memories_used: int | None
    basis: str | None


class InvestigationPoint(BaseModel):
    ref: str
    created_at: datetime
    mode: str
    confidence: int
    memories_used: int
    basis: str
    learned_before: int


class WeekPoint(BaseModel):
    week: str  # ISO date of the Monday
    verified_fixes: int
    failed_fixes: int
    median_ttr_minutes: float | None
    avg_confidence_memory: float | None
    avg_confidence_baseline: float | None
    investigations: int


class Comparison(BaseModel):
    key: str
    label: str
    status: Literal["measured", "insufficient_data"]
    unit: str
    direction: Literal["lower_is_better", "higher_is_better"]
    n_before: int
    n_after: int
    before: float | None
    after: float | None
    delta: float | None
    change_pct: float | None
    note: str


class LearningOut(BaseModel):
    resolved: list[ResolvedPoint]
    investigations: list[InvestigationPoint]
    weeks: list[WeekPoint]
    comparisons: list[Comparison]
    learned_total: int
    excluded_invalid: int
    min_sample: int
    computed_at: datetime


class ServiceStatus(BaseModel):
    ok: bool
    detail: dict[str, Any]


class SystemStatus(BaseModel):
    database: ServiceStatus
    groq: ServiceStatus
    hindsight: ServiceStatus


class DemoState(BaseModel):
    incidents: list[IncidentOut]
    investigations: list[InvestigationOut]
    resolutions: list[ResolutionOut]


# ---------------- teams & workspaces ----------------
TeamRole = Literal["owner", "admin", "engineer", "viewer"]
GrantableRole = Literal["admin", "engineer", "viewer"]


class WorkspaceTeam(BaseModel):
    id: str
    name: str
    role: TeamRole
    member_count: int


class WorkspacesOut(BaseModel):
    teams: list[WorkspaceTeam]
    joined: list[str]  # team names joined just now via a pending email invite


class CurrentWorkspace(BaseModel):
    workspace: str  # "personal" or a team id
    team_name: str | None
    role: TeamRole
    permissions: list[str]


class TeamCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=120)


class MemberOut(BaseModel):
    user_id: str
    display_name: str
    email: str | None
    role: TeamRole
    joined_at: datetime


class InviteOut(Orm):
    id: str
    email: str
    role: str
    status: str
    created_at: datetime


class TeamDetail(BaseModel):
    id: str
    name: str
    my_role: TeamRole
    members: list[MemberOut]
    invites: list[InviteOut]  # pending invites; only visible to roles allowed to invite


class InviteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    role: GrantableRole


class RoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: GrantableRole
