"""Live end-to-end smoke of the RECALLX learning loop (real Clerk, PostgreSQL, Groq, Hindsight)."""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

import httpx

def _secret(name="CLERK_SECRET_KEY"):
    if os.environ.get(name):
        return os.environ[name]
    for line in open(os.path.join(os.path.dirname(__file__), "..", ".env")):
        if line.startswith(name + "="):
            return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit(name + " is not set")


SK = _secret()
API = os.environ.get("API", "http://localhost:8001/api")


def bapi(path, body):
    req = urllib.request.Request("https://api.clerk.com/v1" + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": "Bearer " + SK, "Content-Type": "application/json",
                                          "User-Agent": "recallx-test"})
    return json.load(urllib.request.urlopen(req))


def token_for(email):
    try:
        user = bapi("/users", {"email_address": [email], "password": "Recallx-test-pass-2026!", "skip_password_checks": True})
    except urllib.error.HTTPError:
        req = urllib.request.Request(f"https://api.clerk.com/v1/users?email_address={urllib.parse.quote(email)}",
                                     headers={"Authorization": "Bearer " + SK, "User-Agent": "recallx-test"})
        user = json.load(urllib.request.urlopen(req))[0]
    sess = bapi("/sessions", {"user_id": user["id"]})
    return bapi(f"/sessions/{sess['id']}/tokens", {"expires_in_seconds": 3600})["jwt"]


def main():
    email = sys.argv[1] if len(sys.argv) > 1 else "smoke+clerk_test@recallx.dev"
    c = httpx.Client(base_url=API, headers={"Authorization": f"Bearer {token_for(email)}"}, timeout=240)
    print("me", c.get("/me").json()["id"])
    c.post("/demo/reset")
    a = c.post("/demo/scenarios/walk-1-db-timeout").json()
    t = time.time(); r = c.post(f"/incidents/{a['id']}/investigate", json={"mode": "memory"})
    print("inv A", r.status_code, round(time.time() - t), "s", r.json().get("retained_report"), r.json().get("retain_error"))
    ia = r.json()["investigation"]
    print("  memories A:", len(ia["memories_used"]), "conf", ia["result"]["confidence_percent"], ia["result"]["resolution_basis"])
    r = c.post(f"/incidents/{a['id']}/resolutions", json={
        "action": "Raised pgbouncer default_pool_size from 20 to 60 on orders-db and reduced checkout-api SQLAlchemy pool to 5 per pod so 14 replicas fit.",
        "outcome": "verified_success", "root_cause": "Autoscaled checkout-api replicas exhausted the pgbouncer server pool (sv_active=20), so clients queued until the 30s QueuePool timeout.",
        "notes": "Error rate back to 0 within 2 minutes. Check pgbouncer cl_waiting first next time.", "investigation_id": ia["id"]})
    print("resolve A", r.status_code, r.json()["resolution"]["retained"], r.json().get("retain_error"))
    b = c.post("/demo/scenarios/walk-2-db-timeout-recurring").json()
    r = c.post(f"/incidents/{b['id']}/investigate", json={"mode": "baseline"}); ib0 = r.json()["investigation"]
    print("inv B baseline", r.status_code, "mem", len(ib0["memories_used"]), "conf", ib0["result"]["confidence_percent"], ib0["result"]["resolution_basis"])
    r = c.post(f"/incidents/{b['id']}/investigate", json={"mode": "memory"}); ib = r.json()["investigation"]
    print("inv B memory", r.status_code, "mem", len(ib["memories_used"]), "conf", ib["result"]["confidence_percent"], ib["result"]["resolution_basis"])
    print("  related:", [(x["incident_ref"], x["relationship"]) for x in ib["result"]["related_incidents"]])
    print("  tools:", ib["tool_calls"])
    print("  resolution:", ib["result"]["suggested_resolution"][:300])
    cc = c.post("/demo/scenarios/walk-3-db-different").json()
    r = c.post(f"/incidents/{cc['id']}/investigate", json={"mode": "memory"}); ic = r.json()["investigation"]
    print("inv C memory", r.status_code, "related:", [(x["incident_ref"], x["relationship"]) for x in ic["result"]["related_incidents"]])
    print("  resolution:", ic["result"]["suggested_resolution"][:300])
    r = c.post(f"/incidents/{b['id']}/chat", json={"message": "Why do you think this is the same failure as before, and what is still uncertain?"})
    print("chat", r.status_code, r.json().get("content", "")[:200])
    r = c.post("/memory/reflect", json={"query": "What recurring database failure patterns has the team seen and what fixed them?"})
    print("reflect", r.status_code, r.json().get("text", "")[:250], "based_on", len(r.json().get("based_on", [])))
    print("analytics", c.get("/analytics").json()["modes"])


if __name__ == "__main__":
    main()
