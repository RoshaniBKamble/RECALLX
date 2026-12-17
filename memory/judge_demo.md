# RECALLX Judge Demo team (seeded via backend/scripts/seed_judge_demo.py — real API calls only)
Team "RECALLX Judge Demo" (id 4778b8de-384d-4b08-a3a4-3759c68521ff). Owner alice, engineer bob, viewer carol (Clerk dev test accounts).
- INC-1085 [DEMO] Checkout API DB connection timeouts — Groq investigation (memory mode, report NOT retained: team memory takes only
  confirmed outcomes); fix recorded as verified_success by bob through the resolution workflow -> retained to Hindsight (team tag).
  This is a scripted demo scenario, not a fix verified on a real production system.
- INC-1086 [DEMO] Orders read replica replication lag — failed attempt ("restarted pods") recorded and retained as a failure.
- INC-1087 [DEMO] Payments worker Postgres connection timeouts — similar-incident alert matched INC-1085 (semantic 0.775 >= 0.70);
  Groq investigation linked INC-1085 as same_failure (basis labelled "inferred" by the model); handed off alice -> bob with a note.
- Weekly review (current week): opened 3, verified 1, failed 1, handoffs 1. Recurring signature groups: 0 (A/B signatures include
  different service names); the AI same-failure link appears in the review's AI-links section.
- Hindsight: 14 memory units tagged team:<id>; 2 successful retain events in PostgreSQL.
Production note: the live site uses production Clerk users. To let judges in, run
`python backend/scripts/seed_judge_demo.py --invite judge@example.com` (adds pending invites to the existing team; judges join when they
sign up with that verified email) — this only reaches production if the live DATABASE_URL points to the same Neon database.
