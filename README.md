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

## Teams & shared memory
- **Workspaces:** every engineer has a private *personal* workspace plus any number of *teams* (switcher in the header).
  The active workspace travels as the `X-Workspace` header (`personal` or a team id); the backend re-validates membership and
  role from PostgreSQL on every request (30 s principal cache, invalidated instantly on any role change or removal).
- **Roles:** Owner · Admin · Engineer · Viewer. Viewers read team incidents, investigations and memory (recall) only.
  Engineers report, edit, investigate, chat, reflect and confirm fixes, and delete only their own incidents. Admins also invite and manage
  engineers/viewers and delete any incident. Owners also manage admins. A role can only grant roles below itself; the owner can't be demoted, removed or leave.
- **Invites:** an admin/owner enters an email + role; the person joins automatically on their next sign-in with that *verified* Clerk email
  (the team comes from the invite row, never from the client). No email is sent.
- **Team memory (Hindsight):** team memories are tagged `team:<id>` only (never `user:`) and recalled with `tags_match=all_strict`,
  so personal memory, each team's memory and outsiders never mix. **Only engineer-confirmed outcomes (verified_success / failed) are
  retained to team memory**; AI reports in a team are logged as `retain_skipped`; "approved" (untested) fixes are never retained.
- **Isolation:** every query is filtered by `deps.in_scope()` (team rows by `team_id`; personal rows by `team_id IS NULL AND owner_id`);
  rows outside the workspace return 404, permitted-to-see but not-to-act returns 403.

## Handoffs, ownership, closure, alerts, weekly review
- **Handoffs** (`POST /incidents/{id}/handoffs {to_user_id, note}`): open team incidents only; sender needs `incident:write`; the
  recipient must be an owner/admin/engineer of the same team (viewers can't receive). Stores sender, recipient, note and timestamp
  (`handoffs` table), sets `incidents.assignee_id`, adds a timeline event and an audit row. `GET /incidents?assignee=me` lists your assignments.
- **Ownership transfer** (`POST /teams/{id}/transfer {new_owner_id, confirm_name}`): owner only, target must be an admin, team name must be
  typed exactly; the old owner becomes admin. Audited (`team.ownership_transferred`).
- **Team closure** (`POST /teams/{id}/close {confirm_name}`): owner only. Collects every Hindsight document tagged `team:<id>` (our retain log
  plus Hindsight's `GET /documents?tags=`), deletes each with `DELETE /documents/{id}`, then verifies with `GET /graph?tags=team:<id>`
  that **0 memory units** remain. Only then is the team marked closed; if anything remains it stays active and the attempt is audited as
  `team.close_failed`. A closed team is a read-only archive: members keep `incident:read` only. Personal (`user:*`) and other teams'
  memories are never touched (verified by tests).
- **Audit log** (`GET /teams/{id}/audit`, owner/admin): team created, invites created/revoked/accepted, role changes, removals/leaves,
  ownership transfers, closures, handoffs. Insert-only, written in the same transaction as the action.
- **Similar-incident alerts** (`GET /incidents/{id}/similar`): Hindsight meaning-based recall in the active workspace; keeps only
  `world`/`experience` memories whose metadata is `outcome=verified_success` from another incident, requires Hindsight semantic score
  ≥ `SIMILAR_MIN_SEMANTIC` (default **0.70**, calibrated on this bank: related incidents' best memory 0.77–0.81, unrelated up to 0.62–0.63),
  then confirms the incident and its verified fix in PostgreSQL. Shown as a banner on open incidents with score, previous incident and fix.
- **Weekly review** (`GET /reviews/weekly?week=YYYY-MM-DD`, page `/reviews`): incidents opened, verified fixes and failed attempts (with
  who/when/time to fix), handoffs, still-open count, median time to fix, recurring error signatures (≥ 2 occurrences, one this week) and
  AI-cited same-failure links (labelled unverified). Week picker lists only weeks with recorded activity.

## Dashboard performance (measured against the hosted Neon database, ~210 ms per round trip)
| Endpoint | Before | After (uncached) | After (cached) |
|---|---|---|---|
| `GET /analytics` | ~2,700 ms | ~485 ms | ~45 ms |
| `GET /incidents?limit=8` | ~1,100 ms | ~480 ms | — |
| `GET /analytics/learning` | — | ~480 ms | ~45 ms |
Changes: removed `pool_pre_ping` (cost ~900 ms per checkout; replaced with `pool_recycle=180` + a keep-warm ping every 120 s, which also stops
Neon compute from suspending, at the cost of continuous compute hours); autocommit read sessions for GET routes (no BEGIN round trip;
writes keep transactions); analytics select only light columns with JSON fields extracted in SQL and run 4 queries concurrently;
window-function count for incident lists; new indexes on `(team_id, created_at)` / `(owner_id, created_at)` for incidents, investigations,
resolutions, memory events; per-workspace in-process cache (60 s TTL, bumped on every write in that workspace, so numbers are never stale
after your own change); the browser keeps the last response per user + workspace and renders it instantly, then refreshes (wiped on sign-out).

## Learning timeline (`/learning`, `GET /analytics/learning`)
Built only from this workspace's rows: time to fix = incident `occurred_at` → first `verified_success` outcome (negative durations are
excluded and counted); confidence per investigation (memory vs baseline); weekly verified/failed outcomes; outcomes already in memory
before each incident. Four comparisons (median time to fix, baseline-vs-memory confidence on the same incidents, fix success share,
verified-fix reuse) split the history chronologically into halves and are reported as **measured** only when each half has ≥ 3 data
points; otherwise **insufficient data** with no number or percentage. No improvement figure is ever estimated.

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
`GET /analytics` · `GET /analytics/learning` · `GET /workspaces` · `GET /workspace` · `POST /teams` · `GET /teams/{id}` ·
`POST /teams/{id}/invites` · `DELETE /teams/{id}/invites/{invite_id}` · `PATCH|DELETE /teams/{id}/members/{user_id}` · `GET /system/status` · `GET /demo/state` · `POST /demo/scenarios/{key}` · `POST /demo/seed` · `POST /demo/reset`.

## Database schema
`users` (Clerk id, profile, memory settings) · `incidents` (ref INC-1001+, owner, severity, status, signature, root cause) ·
`investigations` (mode, structured result JSON, memories used, tool calls, latency) · `resolution_attempts` (suggested/approved/verified_success/failed, retained, Hindsight doc id) ·
`memory_events` (audit of every Hindsight call) · `timeline_events` · `chat_messages` · `teams` · `team_members` (role) · `team_invites`
(pending/accepted/revoked; one pending per team+email). `team_id` (NULL = personal) on incidents, investigations, resolutions, memory events.
See `backend/migrations/versions/0001_initial.py` and `0002_teams.py`.

## Security
Clerk handles registration, password hashing/validation, email verification and short-lived RS256 JWTs (verified server-side against JWKS).
Every query filters by `owner_id`; foreign records return 404. Pydantic validation (extra fields forbidden), per-user AI rate limit,
structured JSON request logs with request IDs, secrets only in backend environment.

## Testing
`cd backend && python -m pytest tests/test_recallx_live.py -n 0` — **live** tests (no mocks): auth (401 no/invalid token), CRUD + validation,
persistence via a fresh connection, cross-user isolation, Hindsight retain→recall in a new session + isolation, reflect, Groq structured
investigation, analytics/status. Last run: **9/9 passed**. `tests/test_teams_live.py` — invites, all four roles, grant rules,
immediate revocation/removal, forged/outsider workspace 404s, personal↔team↔cross-team isolation, team-only Hindsight retain→recall,
untested fixes never retained, cache freshness after writes, honest insufficient-data learning output. Last run: **11/11 passed**. `tests/test_collab_live.py` — handoff rules/timeline/audit,
similar alerts (match + unrelated rejection + personal isolation), weekly review from real rows, ownership transfer, closure deleting only
that team's memory (personal and other-team memory verified intact) and read-only archive. Last run: **6/6 passed**.
`scripts/timing.py` measures endpoint latency; `scripts/tickets.py` creates headless sign-in tickets. `scripts/live_smoke.py` runs the full 3-incident learning loop.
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
- Hosted DB latency (Neon, ap-southeast-1): uncached reads are ~0.5 s; the first load after a backend restart is slower while connections open.
- The analytics/principal caches are in-process — correct for the single backend process used here; multiple workers would need a shared cache.
- Invites do not send email; the invitee simply signs in. A closed team cannot be reopened.
- The similar-alert threshold (0.70) is calibrated on this bank's data; very short incident descriptions may fall below it.

See `docs/HACKATHON.md` for the Band AI checklist, presentation outline and content-deliverable drafts.
