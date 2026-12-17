# RECALLX — Self-Learning AI Incident Intelligence and Resolution Platform

> **Every Incident Teaches. Every Resolution Makes Us Smarter.**
> Built for Hack with Hyderabad 4.0 — "AI Agents That Learn Using Hindsight".

RECALLX investigates production incidents with a Groq-powered agent whose persistent memory is
**Hindsight Cloud**. Verified fixes, failed attempts and incident reports are *retained*; new incidents
*recall* similar past knowledge; *reflect* synthesises recurring patterns. A built-in baseline mode
(no memory) makes the learning measurable.

## Architecture
```
React 19 + TS + Vite + Tailwind + Motion + Recharts  (frontend/)
        │  relative /api calls, Clerk session JWT (Bearer)
FastAPI + Pydantic v2  (backend/)
  ├─ PostgreSQL (Neon) via SQLAlchemy 2 async + Alembic migrations  — system of record
  ├─ Hindsight Cloud REST  /v1/default/banks/{bank}/memories | /memories/recall | /reflect | /documents/{id}
  └─ Groq  openai/gpt-oss-120b — tool calling + strict JSON-schema output
```
- `backend/services/hindsight.py` — retain / recall / reflect / delete; every call logged to `memory_events`.
- `backend/services/agent.py` — investigation agent (recall → Groq tool loop → strict structured output → server-side honesty checks).
- `backend/services/learning.py` — turns investigations and engineer feedback into memories.
- `backend/routers/` — incidents, investigations, resolutions, chat, memory, analytics, settings, demo.
- `backend/migrations/` — Alembic; applied automatically at startup (`alembic upgrade head`).

## How Hindsight is used (judging: 25%)
| Moment | Operation | Content | Tags / metadata |
|---|---|---|---|
| After a memory-mode investigation | **retain** (`document_id=recallx-{incident}-report`, idempotent upsert) | incident report, error signature, logs excerpt, hypotheses labelled **UNVERIFIED** | `user:{id}`, `incident:{id}`, `service:{svc}`; metadata `kind=report, outcome=unverified` |
| Engineer marks a fix verified | **retain** | "VERIFIED SUCCESSFUL RESOLUTION … confirmed root cause … fix" | metadata `kind=outcome, outcome=verified_success` |
| Engineer marks a fix failed | **retain** | "FAILED RESOLUTION ATTEMPT … did NOT resolve" | `outcome=failed` |
| New investigation | **recall** (`tags=[user:{id}]`, `tags_match=all_strict`) + agent tool `search_incident_memory` | — | results shown with semantic/keyword/rank scores |
| Workspace follow-up question | **recall** | — | memories shown next to the answer |
| Memory Explorer "Reflect" | **reflect** (`include.facts`) | pattern synthesis | `based_on` memories displayed |
| Incident deleted | **DELETE /documents/{id}** | — | — |

**Isolation:** every memory carries `user:<clerk id>`; every recall/reflect filters `all_strict` on it (tested: user B never recalls user A's memory).
**Honesty rules:** root causes are hypotheses unless verified; log excerpts are verified verbatim server-side (`verified_in_input`); cited memory IDs are filtered to the IDs actually recalled; baseline mode can never claim a verified past resolution.

## Setup
```bash
cp backend/.env.example backend/.env      # fill in values — never commit real keys
cd backend && pip install -r requirements.txt && uvicorn server:app --port 8001 --reload
cd frontend && yarn install && yarn dev   # http://localhost:3000 (proxies /api → :8001)
```
Environment variables (backend only): `DATABASE_URL`, `GROQ_API_KEY`, `GROQ_MODEL` (default `openai/gpt-oss-120b`),
`HINDSIGHT_API_KEY`, `HINDSIGHT_API_BASE` (default `https://api.hindsight.vectorize.io/v1/default`), `HINDSIGHT_BANK_ID`
(default `recallx-incidents`), `CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY`, `CORS_ORIGINS`, `AI_RATE_LIMIT_PER_MIN`.

## API (all under `/api`, Bearer Clerk session token; OpenAPI at `/docs`)
`GET/PATCH /me` · `GET /me/activity` · `GET/POST /incidents` (q, severity, status, service filters) · `GET /incidents/services` ·
`GET/PATCH/DELETE /incidents/{id}` · `POST /incidents/{id}/investigate {mode: memory|baseline}` ·
`POST /incidents/{id}/resolutions {action, outcome: approved|verified_success|failed, root_cause, notes}` · `POST /resolutions/{id}/retain` ·
`GET/POST /incidents/{id}/chat` · `GET /memory/events` · `POST /memory/recall` · `POST /memory/reflect` · `GET /memory/status` ·
`GET /analytics` · `GET /system/status` · `GET /demo/state` · `POST /demo/scenarios/{key}` · `POST /demo/seed` · `POST /demo/reset`.

## Database schema
`users` (Clerk id, profile, memory settings) · `incidents` (ref INC-1001+, owner, severity, status, signature, root cause) ·
`investigations` (mode, structured result JSON, memories used, tool calls, latency) · `resolution_attempts` (suggested/approved/verified_success/failed, retained, Hindsight doc id) ·
`memory_events` (audit of every Hindsight call) · `timeline_events` · `chat_messages`. See `backend/migrations/versions/0001_initial.py`.

## Security
Clerk handles registration, password hashing/validation, email verification and short-lived RS256 JWTs (verified server-side against JWKS).
Every query filters by `owner_id`; foreign records return 404. Pydantic validation (extra fields forbidden), per-user AI rate limit,
structured JSON request logs with request IDs, secrets only in backend environment.

## Testing
`cd backend && python -m pytest tests/test_recallx_live.py -n 0` — **live** tests (no mocks): auth (401 no/invalid token), CRUD + validation,
persistence via a fresh connection, cross-user isolation, Hindsight retain→recall in a new session + isolation, reflect, Groq structured
investigation, analytics/status. Last run: **9/9 passed** (across two runs). `scripts/live_smoke.py` runs the full 3-incident learning loop.
Frontend: `yarn typecheck`; Playwright workspace in `tests/`.

## Demo walkthrough (`/demo`)
1 create INC-A (checkout-api pool timeout) → 2 investigate (no prior knowledge) → 3–4 record verified fix → retained →
5–6 similar incident on payments-worker → 7a baseline (0 memories) → 7b memory-informed (recalls INC-A as `same_failure`, reuses the verified fix)
→ 9 replication-lag incident: agent does **not** reuse the pool fix. All steps call the live services.

## Deployment
Deploy frontend + backend behind one origin (FastAPI serves `/api`). Set the env vars above as platform secrets; use a hosted
PostgreSQL (`DATABASE_URL`, currently Neon). Migrations run on startup. Clerk production keys are injected on publish.

## Known limitations
- **Groq free tier**: 8,000 tokens/min and ~100 requests per window on `gpt-oss-120b`; an investigation uses 2–3 requests. Expect 429 retries under load — upgrade the Groq plan before live judging.
- Hindsight consolidated *observations* can outlive deleted documents, so a "reset" demo may still recall older observations.
- Gpt-oss occasionally emits malformed tool calls; the agent skips that tool round and continues (recorded in `tool_calls`).
- Responses are not streamed (Groq strict JSON output cannot be combined with streaming).
- Hosted DB latency (Neon, ap-southeast-1) adds ~1–3 s to first page loads.

See `docs/HACKATHON.md` for the Band AI checklist, presentation outline and content-deliverable drafts.
