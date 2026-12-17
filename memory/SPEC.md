# RECALLX — living spec
Self-learning AI incident investigation. Stack: FastAPI + PostgreSQL (Neon, SQLAlchemy async, Alembic auto-upgrade on startup) +
Groq `openai/gpt-oss-120b` + Hindsight Cloud (bank `recallx-incidents`) + React/Vite/TS. Mongo from the template is NOT used.

## Auth
Emergent-managed Clerk (email + password). Backend `require_user` verifies the Bearer session JWT; `deps.current_user` upserts a
`users` row (Clerk id). Single-role app: each engineer sees only their own data (owner_id filter → 404 for foreign ids).
Hindsight isolation: tag `user:<clerk id>` on retain; recall/reflect with `tags_match=all_strict`.

## Data model (PostgreSQL)
users, incidents (ref INC-1001+, status new|investigating|resolved|closed, severity critical|high|medium|low, error_signature,
root_cause, is_demo/demo_key), investigations (mode memory|baseline, result JSON, memories_used, tool_calls), resolution_attempts
(outcome suggested|approved|verified_success|failed, retained, hindsight_document_id), memory_events (every Hindsight call),
timeline_events, chat_messages.

## Key flows
- Create incident → POST /api/incidents → workspace /incidents/:id/investigate.
- Investigate (memory): recall → Groq tool round (search_incident_memory, get_service_history) → strict JSON → evidence checks →
  saves investigation + "suggested" resolution → retains report (unverified). Baseline skips memory.
- Resolution feedback: verified_success (needs root_cause; sets status resolved) / failed → retained in Hindsight; approved → DB only.
- Workspace chat: recall + Groq structured answer (evidence / assumptions / uncertainty / cited memory ids).
- Memory Explorer: live recall, reflect, retained list, activity log. Analytics: all DB-derived.
- Demo (/demo): scenario keys walk-1-db-timeout, walk-2-db-timeout-recurring, walk-3-db-different, sample-* (labelled [DEMO]).

## Seed / test facts
No pre-seeded rows; demo incidents are created per user from the /demo page. Test users: see memory/test_credentials.md.
Groq free tier limits: 8k TPM, ~100 requests/window — run AI tests one at a time with ≥60 s timeouts; 429 is a quota artefact.
