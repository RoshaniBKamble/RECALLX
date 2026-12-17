// Hand-written mirrors of backend/models/schemas.py — keep in sync.
export type Severity = "critical" | "high" | "medium" | "low";
export type Status = "new" | "investigating" | "resolved" | "closed";
export type Environment = "production" | "staging" | "development" | "qa";
export type Outcome = "suggested" | "approved" | "verified_success" | "failed";
export type Budget = "low" | "mid" | "high";

export interface UserOut {
  id: string;
  email: string | null;
  display_name: string;
  team: string;
  role_title: string;
  recall_budget: Budget;
  auto_retain_reports: boolean;
  created_at: string;
}
export type UserUpdate = Partial<Pick<UserOut, "display_name" | "team" | "role_title" | "recall_budget" | "auto_retain_reports">>;

export interface ActivityOut {
  incidents: number;
  investigations: number;
  resolutions_verified: number;
  memories_retained: number;
  recalls: number;
  reflections: number;
}

export interface IncidentCreate {
  title: string;
  description: string;
  error_message: string;
  logs: string;
  service: string;
  environment: Environment;
  severity: Severity;
  occurred_at: string | null;
}
export type IncidentUpdate = Partial<IncidentCreate> & { status?: Status };

export interface IncidentOut {
  id: string;
  ref: number;
  team_id: string | null;
  owner_id: string;
  assignee_id: string | null;
  title: string;
  description: string;
  error_message: string;
  logs: string;
  service: string;
  environment: Environment;
  severity: Severity;
  status: Status;
  error_signature: string;
  occurred_at: string;
  root_cause: string | null;
  resolution_summary: string | null;
  is_demo: boolean;
  demo_key: string | null;
  created_at: string;
  updated_at: string;
}
export interface IncidentList {
  items: IncidentOut[];
  total: number;
}

export interface MemoryScores {
  final?: number | null;
  reranker?: number | null;
  semantic?: number | null;
  keyword?: number | null;
}
export interface Memory {
  id: string;
  text: string;
  type: string;
  context: string | null;
  entities: string[];
  metadata: Record<string, string>;
  document_id: string | null;
  mentioned_at: string | null;
  occurred_start: string | null;
  scores: MemoryScores;
  proof_count: number | null;
}

export interface RootCause {
  cause: string;
  likelihood: "low" | "medium" | "high";
  supporting_evidence: string[];
  basis: "log_evidence" | "memory" | "inference";
}
export interface LogEvidence {
  excerpt: string;
  interpretation: string;
  verified_in_input: boolean;
}
export interface RelatedRef {
  incident_ref: string;
  memory_ids: string[];
  relationship: "same_failure" | "similar_symptoms" | "different_failure";
  explanation: string;
}
export interface InvestigationResult {
  summary: string;
  error_signature: string;
  possible_root_causes: RootCause[];
  log_evidence: LogEvidence[];
  related_incidents: RelatedRef[];
  diagnostic_steps: string[];
  suggested_resolution: string;
  resolution_basis: "verified_past_resolution" | "inferred" | "insufficient_evidence";
  confidence_percent: number;
  uncertainty: string[];
  assumptions: string[];
  memory_influence: string;
}
export interface ToolCall {
  tool: string;
  arguments: Record<string, unknown>;
  result_count: number;
}
export interface InvestigationOut {
  id: string;
  incident_id: string;
  mode: "memory" | "baseline";
  result: InvestigationResult;
  memories_used: Memory[];
  recall_query: string;
  tool_calls: ToolCall[];
  model: string;
  latency_ms: number;
  created_at: string;
}
export interface InvestigateResponse {
  investigation: InvestigationOut;
  retained_report: boolean;
  retain_error: string | null;
}

export interface ResolutionCreate {
  action: string;
  outcome: "approved" | "verified_success" | "failed";
  root_cause: string;
  notes: string;
  investigation_id: string | null;
}
export interface ResolutionOut {
  id: string;
  incident_id: string;
  investigation_id: string | null;
  action: string;
  outcome: Outcome;
  root_cause: string;
  notes: string;
  retained: boolean;
  hindsight_document_id: string | null;
  created_at: string;
}
export interface ResolutionResponse {
  resolution: ResolutionOut;
  retain_error: string | null;
}
export interface TimelineOut {
  id: string;
  kind: string;
  message: string;
  created_at: string;
}
export interface RelatedIncident {
  incident_id: string | null;
  ref: string;
  title: string | null;
  status: string | null;
  relationship: string;
  explanation: string;
  memory_ids: string[];
}
export interface IncidentDetail {
  incident: IncidentOut;
  investigations: InvestigationOut[];
  resolutions: ResolutionOut[];
  timeline: TimelineOut[];
  related: RelatedIncident[];
  handoffs: HandoffOut[];
  assignee_name: string | null;
}

export interface ChatPayload {
  evidence?: string[];
  assumptions?: string[];
  uncertainty?: string;
  referenced_memory_ids?: string[];
  memories?: Memory[];
}
export interface ChatMessageOut {
  id: string;
  role: "user" | "assistant";
  content: string;
  payload: ChatPayload;
  created_at: string;
}

export interface MemoryEventOut {
  id: string;
  incident_id: string | null;
  operation: "retain" | "recall" | "reflect" | "delete";
  status: "success" | "error";
  query: string;
  document_id: string | null;
  result_count: number;
  latency_ms: number;
  detail: Record<string, unknown>;
  error: string | null;
  created_at: string;
}
export interface RecallResponse {
  results: Memory[];
  event_id: string | null;
}
export interface ReflectResponse {
  text: string;
  based_on: Memory[];
}
export interface MemoryStatus {
  configured: boolean;
  reachable: boolean;
  bank_id: string;
  error: string | null;
  retained_documents: number;
  recalls: number;
  reflections: number;
  errors: number;
}

export interface CountItem {
  key: string;
  count: number;
}
export interface TrendPoint {
  date: string;
  created: number;
  resolved: number;
}
export interface ModeStats {
  mode: string;
  investigations: number;
  avg_confidence: number;
  avg_memories: number;
  verified_basis: number;
}
export interface AnalyticsOut {
  total: number;
  active: number;
  resolved: number;
  critical: number;
  recurring: number;
  by_severity: CountItem[];
  by_status: CountItem[];
  by_service: CountItem[];
  outcomes: CountItem[];
  memory_ops: CountItem[];
  trend: TrendPoint[];
  recurring_signatures: CountItem[];
  modes: ModeStats[];
  avg_recall_latency_ms: number;
  computed_at: string;
}

export interface ServiceStatus {
  ok: boolean;
  detail: Record<string, unknown>;
}
export interface SystemStatus {
  database: ServiceStatus;
  groq: ServiceStatus;
  hindsight: ServiceStatus;
}
export interface DemoState {
  incidents: IncidentOut[];
  investigations: InvestigationOut[];
  resolutions: ResolutionOut[];
}

// ---------------- teams & workspaces (mirror backend/models/schemas.py) ----------------
export type TeamRole = "owner" | "admin" | "engineer" | "viewer";
export type GrantableRole = "admin" | "engineer" | "viewer";

export interface WorkspaceTeam {
  id: string;
  name: string;
  role: TeamRole;
  member_count: number;
  status: "active" | "closed";
}

export interface WorkspacesOut {
  teams: WorkspaceTeam[];
  joined: string[];
}

export interface CurrentWorkspace {
  workspace: string;
  team_name: string | null;
  role: TeamRole;
  permissions: string[];
  closed: boolean;
}

export interface TeamCreate {
  name: string;
}

export interface MemberOut {
  user_id: string;
  display_name: string;
  email: string | null;
  role: TeamRole;
  joined_at: string;
}

export interface InviteOut {
  id: string;
  email: string;
  role: string;
  status: string;
  created_at: string;
}

export interface TeamDetail {
  id: string;
  name: string;
  status: "active" | "closed";
  closed_at: string | null;
  my_role: TeamRole;
  members: MemberOut[];
  invites: InviteOut[];
}

export interface InviteCreate {
  email: string;
  role: GrantableRole;
}

export interface RoleUpdate {
  role: GrantableRole;
}

// ---------------- learning timeline ----------------
export interface ResolvedPoint {
  incident_id: string;
  ref: string;
  title: string;
  resolved_at: string;
  ttr_minutes: number;
  learned_before: number;
  confidence: number | null;
  memories_used: number | null;
  basis: string | null;
}

export interface InvestigationPoint {
  ref: string;
  created_at: string;
  mode: string;
  confidence: number;
  memories_used: number;
  basis: string;
  learned_before: number;
}

export interface WeekPoint {
  week: string;
  verified_fixes: number;
  failed_fixes: number;
  median_ttr_minutes: number | null;
  avg_confidence_memory: number | null;
  avg_confidence_baseline: number | null;
  investigations: number;
}

export interface Comparison {
  key: string;
  label: string;
  status: "measured" | "insufficient_data";
  unit: string;
  direction: "lower_is_better" | "higher_is_better";
  n_before: number;
  n_after: number;
  before: number | null;
  after: number | null;
  delta: number | null;
  change_pct: number | null;
  note: string;
}

export interface LearningOut {
  resolved: ResolvedPoint[];
  investigations: InvestigationPoint[];
  weeks: WeekPoint[];
  comparisons: Comparison[];
  learned_total: number;
  excluded_invalid: number;
  min_sample: number;
  computed_at: string;
}

// ---------------- handoffs, ownership, closure, audit (mirror backend/models/schemas.py) ----------------
export interface HandoffOut {
  id: string;
  from_user_id: string;
  from_name: string;
  to_user_id: string;
  to_name: string;
  note: string;
  created_at: string;
}

export interface HandoffCreate {
  to_user_id: string;
  note: string;
}

export interface TransferRequest {
  new_owner_id: string;
  confirm_name: string;
}

export interface CloseRequest {
  confirm_name: string;
}

export interface CloseTeamOut {
  team_id: string;
  status: "active" | "closed";
  documents_found: number;
  documents_deleted: number;
  delete_failures: string[];
  remaining_memory_units: number;
  incidents_archived: number;
}

export interface AuditOut {
  id: number;
  actor_id: string;
  actor_name: string | null;
  action: string;
  target_type: string | null;
  target_id: string | null;
  detail: Record<string, unknown>;
  created_at: string;
}

// ---------------- similar-incident alerts ----------------
export interface SimilarFix {
  action: string;
  root_cause: string | null;
  verified_at: string;
  verified_by: string;
}

export interface SimilarMatch {
  incident_id: string;
  ref: string;
  title: string;
  service: string;
  status: string;
  semantic: number;
  keyword: number | null;
  memory_texts: string[];
  fix: SimilarFix | null;
}

export interface SimilarOut {
  threshold: number;
  considered: number;
  below_threshold: number;
  matches: SimilarMatch[];
}

// ---------------- weekly review ----------------
export interface ReviewFix {
  incident_id: string;
  ref: string;
  title: string;
  service: string;
  action: string;
  root_cause: string | null;
  notes: string | null;
  by: string;
  at: string;
  ttr_minutes: number | null;
}

export interface RecurringGroup {
  signature: string;
  services: string[];
  occurrences_total: number;
  occurrences_in_week: number;
  first_seen: string;
  last_seen: string;
  refs_in_week: string[];
  has_verified_fix: boolean;
}

export interface AiLink {
  ref: string;
  related_ref: string;
  explanation: string;
}

export interface ReviewTotals {
  opened: number;
  verified_fixes: number;
  failed_attempts: number;
  handoffs: number;
  still_open_from_week: number;
  median_ttr_minutes: number | null;
}

export interface WeeklyReview {
  week_start: string;
  week_end: string;
  available_weeks: string[];
  totals: ReviewTotals;
  confirmed_fixes: ReviewFix[];
  failed_attempts: ReviewFix[];
  recurring: RecurringGroup[];
  ai_links: AiLink[];
}
