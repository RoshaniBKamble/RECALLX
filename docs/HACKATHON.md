# RECALLX — Hackathon deliverables (Hack with Hyderabad 4.0)

## Band AI desktop — team preparation checklist
The official rules require **every participant** to download and use Band AI desktop. The RECALLX application does
**not** install or use Band AI automatically, and no Band AI integration is claimed.
- [ ] Member 1: download Band AI desktop from https://www.band.ai/ and sign in
- [ ] Member 2: download Band AI desktop from https://www.band.ai/ and sign in
- [ ] Each member uses Band AI during the hackathon as described in the official rules; keep screenshots as evidence
- [ ] Record in the submission how each member used it
- [ ] An official Band AI integration relevant to incident workflows was **not** identified; add one only if the organisers document it.

## Live judging presentation (outline)
1. Problem: engineers re-investigate recurring incidents; knowledge lives in people's heads and stale post-mortems.
2. Why stateless AI fails: each chat starts from zero; it cannot know which fix was *verified* last time.
3. RECALLX: incident intake → memory-informed Groq investigation → engineer-verified outcome → Hindsight retain.
4. Architecture slide (README diagram).
5. Hindsight: retain (reports, verified fixes, failed attempts), recall (scoped per engineer, scores shown), reflect (patterns, cited).
6. Live demo: `/demo` steps 1–9 on the deployed app.
7. Before vs after memory: baseline (0 memories, "inferred") vs memory (recalls INC-A as `same_failure`, reuses the verified fix).
8. Distinguishing a different DB failure (replication lag) — no blind reuse.
9. Technical depth: tool calling, strict JSON schema, server-side evidence verification, Alembic, isolation tests.
10. Impact: less repeated investigation effort, preserved team knowledge.
11. Future: team-shared memory banks with roles, PagerDuty/Slack intake, streamed reasoning.

## Content deliverables (article, social post, video) — PENDING OFFICIAL GUIDE
The official content guide was not provided and could not be verified, so its requirements are **not** invented here.
Please share the guide; the drafts below are starting points only.

### Member 1 — technical article draft (angle: the memory engine)
Title: "Teaching an incident agent to remember: Hindsight retain/recall/reflect in RECALLX" — sections: the recurring-incident problem;
why verified vs unverified memories matter; tagging for isolation; recall evidence and scores; measured baseline-vs-memory comparison; limitations.
Social post: "Our agent recalled last week's verified pgbouncer fix for a brand-new incident — and refused to reuse it for a replication-lag
problem. Built with Hindsight + Groq at #HackWithHyderabad." Video concept (60–90 s): split screen baseline vs memory on the same incident.

### Member 2 — product article draft (angle: the engineer's workflow)
Title: "From on-call chaos to compounding knowledge" — sections: intake, investigation workspace, resolution feedback, Memory Explorer, analytics.
Social post: "Every incident teaches. RECALLX turns each verified fix into memory the next on-call engineer gets for free." Video concept:
walk through `/demo` steps 1–9 with narration over the live app.
