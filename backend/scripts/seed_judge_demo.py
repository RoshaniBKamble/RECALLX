"""Seed the "RECALLX Judge Demo" team through the real API (Clerk auth, PostgreSQL, Groq, Hindsight).

Nothing is written to the database or Hindsight directly — every step is the same HTTP call the UI makes,
so the demo exercises the genuine workflow. Demo incidents come from the built-in [DEMO] scenarios
(is_demo=True). The "verified" fix is recorded by the demo engineer account through the resolution
workflow; it is a scripted demo scenario, not a fix verified on a real production system.

Usage:  python scripts/seed_judge_demo.py [--invite judge@example.com ...] [--judge-role engineer|viewer]
Actors (Clerk dev test accounts): alice = owner, bob = engineer, carol = viewer.
"""
import argparse
import asyncio
import json
import os
import sys
import time

import httpx

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from live_smoke import API, token_for  # noqa: E402

TEAM = "RECALLX Judge Demo"
EMAIL = {n: f"{n}+clerk_test@recallx.dev" for n in ("alice", "bob", "carol")}
_tok: dict[str, str] = {}


def c(name: str, ws: str | None = None) -> httpx.Client:
    _tok.setdefault(name, token_for(EMAIL[name]))
    h = {"Authorization": f"Bearer {_tok[name]}"}
    if ws:
        h["X-Workspace"] = ws
    return httpx.Client(base_url=API, headers=h, timeout=300)


def ok(r: httpx.Response, what: str) -> dict:
    if r.status_code >= 300:
        sys.exit(f"FAILED {what}: {r.status_code} {r.text[:300]}")
    return r.json() if r.content else {}


def investigate(name: str, tid: str, inc_id: str) -> dict:
    for attempt in range(3):  # Groq free tier can return 429 — wait and retry, never fake a result
        r = c(name, tid).post(f"/incidents/{inc_id}/investigate", json={"mode": "memory"})
        if r.status_code == 200:
            return r.json()
        print(f"  investigate {r.status_code}: {r.text[:160]} — retrying in 60s")
        time.sleep(60)
    sys.exit("FAILED: Groq investigation did not succeed after retries")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--invite", nargs="*", default=[], help="judge emails to invite (they join on sign-in)")
    ap.add_argument("--judge-role", default="engineer", choices=["engineer", "viewer"])
    args = ap.parse_args()

    for n in EMAIL:
        ok(c(n).get("/workspaces"), f"provision {n}")
    existing = [t for t in ok(c("alice").get("/workspaces"), "list")["teams"] if t["name"] == TEAM and t["status"] == "active"]
    if existing:
        tid = existing[0]["id"]
        print(f"Team already exists ({tid}); only adding invites.")
        for e in args.invite:
            r = c("alice").post(f"/teams/{tid}/invites", json={"email": e, "role": args.judge_role})
            print(" invite", e, r.status_code, r.json().get("detail", "") if r.status_code >= 300 else "")
        return

    tid = ok(c("alice").post("/teams", json={"name": TEAM}), "create team")["id"]
    for n, role in (("bob", "engineer"), ("carol", "viewer")):
        ok(c("alice").post(f"/teams/{tid}/invites", json={"email": EMAIL[n], "role": role}), f"invite {n}")
        assert TEAM in ok(c(n).get("/workspaces"), "accept")["joined"]
    for e in args.invite:
        ok(c("alice").post(f"/teams/{tid}/invites", json={"email": e, "role": args.judge_role}), f"invite {e}")
    print("team", tid)

    # 1. first incident: investigated by Groq, then a fix recorded as verified -> retained to TEAM memory
    a = ok(c("bob", tid).post("/demo/scenarios/walk-1-db-timeout"), "scenario A")
    ia = investigate("bob", tid, a["id"])
    print(f"A INC-{a['ref']} investigated: confidence {ia['investigation']['result']['confidence_percent']}%, "
          f"report retained to team memory: {ia['retained_report']} (expected False)")
    ra = ok(c("bob", tid).post(f"/incidents/{a['id']}/resolutions", json={
        "outcome": "verified_success",
        "root_cause": "Connection leak in checkout-api's payment-retry path held Postgres connections open until the PgBouncer pool (max 20) was exhausted",
        "action": "Released connections in a finally block on the retry path, raised the pool from 20 to 40, and added a pool-saturation alert at 80%",
        "notes": "[DEMO] Verified within the demo scenario: error rate and p99 latency returned to baseline after the deploy"}), "verify A")
    assert ra["resolution"]["retained"], ra
    print("A verified fix retained to Hindsight:", ra["resolution"]["hindsight_document_id"])

    # 2. a different failure: a failed attempt is recorded (and retained as a failure)
    cc = ok(c("bob", tid).post("/demo/scenarios/walk-3-db-different"), "scenario C")
    rc = ok(c("bob", tid).post(f"/incidents/{cc['id']}/resolutions", json={
        "outcome": "failed", "action": "Restarted the order-history-api pods",
        "notes": "[DEMO] Stale reads continued after the restart — the lag is on the read replica, not in the application"}), "fail C")
    print(f"C INC-{cc['ref']} failed attempt retained:", rc["resolution"]["retained"])

    # 3. recurring incident: similar alert from team memory, memory-informed investigation, handoff
    b = ok(c("alice", tid).post("/demo/scenarios/walk-2-db-timeout-recurring"), "scenario B")
    sim = {"matches": []}
    for _ in range(5):
        sim = ok(c("alice", tid).get(f"/incidents/{b['id']}/similar"), "similar")
        if sim["matches"]:
            break
        time.sleep(4)
    print(f"B INC-{b['ref']} similar alert:", [(m["ref"], m["semantic"]) for m in sim["matches"]], "threshold", sim["threshold"])
    ib = investigate("alice", tid, b["id"])
    res = ib["investigation"]["result"]
    print(f"B investigation: basis {res['resolution_basis']}, memories used {len(ib['investigation']['memories_used'])}, "
          f"confidence {res['confidence_percent']}%")
    bob_id = ok(c("bob").get("/me"), "me")["id"]
    ok(c("alice", tid).post(f"/incidents/{b['id']}/handoffs", json={
        "to_user_id": bob_id,
        "note": "[DEMO] Same pool-exhaustion signature as the verified checkout-api fix. Please apply the finally-block patch to payments-worker and confirm the pool recovers."}),
        "handoff B")
    print("B handed off alice -> bob")

    # 4. checks: weekly review, Hindsight team memory present, viewer can read
    rv = ok(c("carol", tid).get("/reviews/weekly"), "review")
    print("weekly review totals:", rv["totals"], "| recurring groups:", len(rv["recurring"]))
    ev = ok(c("alice", tid).get("/memory/events?operation=retain&limit=20"), "events")
    print("team retain events:", [(e["status"], e["document_id"]) for e in ev])

    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
    from services import hindsight
    units = asyncio.run(hindsight.count_units(tag=f"team:{tid}"))
    print("Hindsight memory units tagged to the team:", units)
    out = {"team_id": tid, "team": TEAM, "incidents": {"A_verified": a["ref"], "B_recurring_handoff": b["ref"], "C_failed": cc["ref"]},
           "similar_alert": [(m["ref"], m["semantic"]) for m in sim["matches"]], "hindsight_units": units,
           "review_totals": rv["totals"], "invited": args.invite}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
