# RECALLX — living spec
Self-learning AI incident investigation. Stack: FastAPI + PostgreSQL (Neon, SQLAlchemy async, Alembic auto-upgrade on startup) +
Groq `openai/gpt-oss-120b` + Hindsight Cloud (bank `recallx-incidents`) + React/Vite/TS. Mongo from the template is NOT used.

## Auth & authorization
Emergent-managed Clerk (email + password). Backend `require_user` verifies the Bearer session JWT; `deps.current_user` upserts a
`users` row (Clerk id). Workspaces: personal (private, role=owner) or a team. Frontend sends `X-Workspace: personal|<team id>`;
`deps.principal` re-validates membership (404 if not a member). Roles owner/admin/engineer/viewer, permission map `deps.PERMS`
(incident:read/write/delete_own/delete_any, ai:use, resolution:record, memory:recall, demo:run, team:invite/manage). Viewer = read +
recall only. `deps.in_scope(model, p)` filters every query. Grants only below own role; owner immutable. Invites by email auto-accept
on GET /workspaces when the user's verified Clerk email matches.
Hindsight: personal memories tagged `user:<id>`, team memories `team:<id>` (never both); recall/reflect `tags_match=all_strict`.
Team memory receives ONLY verified_success / failed outcomes (no AI reports, no "approved").

## Data model (PostgreSQL)
users, teams, team_members(team_id,user_id,role), team_invites(email lower, role, status), incidents (ref INC-1001+, status new|investigating|resolved|closed, severity critical|high|medium|low, error_signature,
root_cause, is_demo/demo_key), investigations (mode memory|baseline, result JSON, memories_used, tool_calls), resolution_attempts
(outcome suggested|approved|verified_success|failed, retained, hindsight_document_id), memory_events (every Hindsight call),
timeline_events, chat_messages. team_id (NULL=personal) on incidents/investigations/resolution_attempts/memory_events.

## Key flows
- Create incident → POST /api/incidents → workspace /incidents/:id/investigate.
- Investigate (memory): recall → Groq tool round (search_incident_memory, get_service_history) → strict JSON → evidence checks →
  saves investigation + "suggested" resolution → retains report (unverified). Baseline skips memory.
- Resolution feedback: verified_success (needs root_cause; sets status resolved) / failed → retained in Hindsight; approved → DB only.
- Workspace chat: recall + Groq structured answer (evidence / assumptions / uncertainty / cited memory ids).
- Memory Explorer: live recall, reflect, retained list, activity log. Analytics: all DB-derived, cached per workspace (lib/cache.py,
  bumped on every write); frontend persists last responses per user+workspace (lib/persist.ts) for instant render.
- Learning timeline /learning: TTR, confidence series, weekly outcomes, 4 comparisons measured only with >=3 points per half.
- Teams /team: create team, invite, change role, remove, leave; header switcher remounts the shell on switch (no stale data).
- Demo (/demo): scenario keys walk-1-db-timeout, walk-2-db-timeout-recurring, walk-3-db-different, sample-* (labelled [DEMO]).

## Seed / test facts
No pre-seeded rows; demo incidents are created per user from the /demo page. Test users: see memory/test_credentials.md.
Groq free tier limits: 8k TPM, ~100 requests/window — run AI tests one at a time with ≥60 s timeouts; 429 is a quota artefact.

## Collaboration (iteration 3)
- handoffs table (incident, team, from, to, note, created_at) + incidents.assignee_id; POST /api/incidents/{id}/handoffs
  (open team incidents; receiver role owner/admin/engineer). Timeline kind "handoff".
- teams.status active|closed (+closed_at, closed_by). Closed team => principal permissions = {incident:read} (deps.ARCHIVE_PERMS).
- POST /api/teams/{id}/transfer (owner -> admin, confirm_name), POST /api/teams/{id}/close (owner, confirm_name; deletes Hindsight docs
  tagged team:<id>, verifies 0 units via /graph before marking closed), GET /api/teams/{id}/audit (owner/admin). audit_logs table.
- GET /api/incidents/{id}/similar: Hindsight recall, verified_success memories only, semantic >= 0.70 (SIMILAR_MIN_SEMANTIC).
- GET /api/reviews/weekly?week=: DB-only weekly summary. Pages: /reviews, Team page owner controls, SimilarAlert banner, HandoffDialog.
- Incidents page: "Assigned to me" toggle (team workspaces only) -> GET /api/incidents?assignee=me; rows assigned to the viewer are tagged. Similar alerts stay on created incidents only (no recall on the create form).
