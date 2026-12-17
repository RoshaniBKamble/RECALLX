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
    assignee_id: str | None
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


class HandoffOut(BaseModel):
    id: str
    from_user_id: str
    from_name: str
    to_user_id: str
    to_name: str
    note: str
    created_at: datetime


class IncidentDetail(BaseModel):
    incident: IncidentOut
    investigations: list[InvestigationOut]
    resolutions: list[ResolutionOut]
    timeline: list[TimelineOut]
    related: list[RelatedIncident]
    handoffs: list[HandoffOut]
    assignee_name: str | None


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
    status: Literal["active", "closed"] = "active"


class WorkspacesOut(BaseModel):
    teams: list[WorkspaceTeam]
    joined: list[str]  # team names joined just now via a pending email invite


class CurrentWorkspace(BaseModel):
    workspace: str  # "personal" or a team id
    team_name: str | None
    role: TeamRole
    permissions: list[str]
    closed: bool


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
    status: Literal["active", "closed"]
    closed_at: datetime | None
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


# ---------------- handoffs, ownership, closure, audit ----------------
class HandoffCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    to_user_id: str = Field(min_length=1, max_length=64)
    note: str = Field(min_length=3, max_length=2000)


class TransferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    new_owner_id: str = Field(min_length=1, max_length=64)
    confirm_name: str = Field(min_length=1, max_length=120)


class CloseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm_name: str = Field(min_length=1, max_length=120)


class CloseTeamOut(BaseModel):
    team_id: str
    status: Literal["active", "closed"]
    documents_found: int
    documents_deleted: int
    delete_failures: list[str]
    remaining_memory_units: int  # verified via Hindsight after deletion; 0 = no team memory left
    incidents_archived: int


class AuditOut(Orm):
    id: int
    actor_id: str
    actor_name: str | None = None
    action: str
    target_type: str | None
    target_id: str | None
    detail: dict
    created_at: datetime


# ---------------- similar-incident alerts ----------------
class SimilarFix(BaseModel):
    action: str
    root_cause: str | None
    verified_at: datetime
    verified_by: str


class SimilarMatch(BaseModel):
    incident_id: str
    ref: str
    title: str
    service: str
    status: str
    semantic: float  # best Hindsight semantic similarity among this incident's verified-outcome memories
    keyword: float | None
    memory_texts: list[str]
    fix: SimilarFix | None


class SimilarOut(BaseModel):
    threshold: float
    considered: int  # memories Hindsight returned for this incident
    below_threshold: int  # verified-outcome memories rejected by the relevance threshold
    matches: list[SimilarMatch]


# ---------------- weekly review ----------------
class ReviewFix(BaseModel):
    incident_id: str
    ref: str
    title: str
    service: str
    action: str
    root_cause: str | None
    notes: str | None
    by: str
    at: datetime
    ttr_minutes: float | None


class RecurringGroup(BaseModel):
    signature: str
    services: list[str]
    occurrences_total: int  # incidents with this signature up to the end of the week
    occurrences_in_week: int
    first_seen: datetime
    last_seen: datetime
    refs_in_week: list[str]
    has_verified_fix: bool


class AiLink(BaseModel):
    ref: str
    related_ref: str
    explanation: str


class ReviewTotals(BaseModel):
    opened: int
    verified_fixes: int
    failed_attempts: int
    handoffs: int
    still_open_from_week: int
    median_ttr_minutes: float | None


class WeeklyReview(BaseModel):
    week_start: str  # ISO Monday
    week_end: str  # ISO Sunday
    available_weeks: list[str]
    totals: ReviewTotals
    confirmed_fixes: list[ReviewFix]
    failed_attempts: list[ReviewFix]
    recurring: list[RecurringGroup]
    ai_links: list[AiLink]  # same_failure links the AI cited (unverified relationships)
