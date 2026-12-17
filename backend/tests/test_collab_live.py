"""Handoffs, similar-incident alerts, weekly reviews, ownership transfer and team closure — live against
Clerk + PostgreSQL + Hindsight Cloud (no Groq needed). Tests run in file order and share one team.

alice = owner (later admin) · bob = engineer · carol = viewer · dave = admin (later owner) · erin = outsider
"""
import os
import sys
import time
import uuid

import httpx
import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_recallx_live import API, INCIDENT, _token  # noqa: E402

EMAILS = {n: f"{n}+clerk_test@recallx.dev" for n in ("alice", "bob", "carol", "dave", "erin")}
_tok: dict[str, str] = {}
S: dict = {}  # state shared across ordered tests


def as_(name: str, ws: str | None = None) -> httpx.Client:
    if name not in _tok:
        _tok[name] = _token(EMAILS[name])
    h = {"Authorization": f"Bearer {_tok[name]}"}
    if ws:
        h["X-Workspace"] = ws
    return httpx.Client(base_url=API, headers=h, timeout=300)


def uid(name: str) -> str:
    return as_(name).get("/me").json()["id"]


@pytest.fixture(scope="module")
def team():
    for n in EMAILS:
        assert as_(n).get("/workspaces").status_code == 200
    name = f"collab-{uuid.uuid4().hex[:6]}"
    tid = as_("alice").post("/teams", json={"name": name}).json()["id"]
    for n, role in (("bob", "engineer"), ("carol", "viewer"), ("dave", "admin")):
        assert as_("alice").post(f"/teams/{tid}/invites", json={"email": EMAILS[n], "role": role}).status_code == 201
        assert name in as_(n).get("/workspaces").json()["joined"]
    return {"id": tid, "name": name}


def _found(client, query: str, incident_id: str) -> bool:
    """True when recall in the client's workspace returns a memory attributed to `incident_id`
    (Hindsight stores extracted facts, so matching on metadata is exact while raw tokens may be paraphrased)."""
    for _ in range(4):
        res = client.post("/memory/recall", json={"query": query, "budget": "mid"})
        if res.status_code == 200 and any((m.get("metadata") or {}).get("incident_id") == incident_id for m in res.json()["results"]):
            return True
        time.sleep(2)
    return False


# ---------------- handoffs ----------------
def test_handoff_rules_and_timeline(team):
    tid = team["id"]
    inc = as_("bob", tid).post("/incidents", json={**INCIDENT, "title": "collab: handoff target"}).json()
    S["handoff_inc"] = inc["id"]
    b = as_("bob", tid)
    assert b.post(f"/incidents/{inc['id']}/handoffs", json={"to_user_id": uid("carol"), "note": "please look"}).status_code == 400  # viewer
    assert b.post(f"/incidents/{inc['id']}/handoffs", json={"to_user_id": uid("bob"), "note": "self"}).status_code == 400
    assert b.post(f"/incidents/{inc['id']}/handoffs", json={"to_user_id": uid("erin"), "note": "outsider"}).status_code == 404
    assert b.post(f"/incidents/{inc['id']}/handoffs", json={"to_user_id": uid("dave"), "note": "x"}).status_code == 422  # note too short
    assert as_("carol", tid).post(f"/incidents/{inc['id']}/handoffs", json={"to_user_id": uid("dave"), "note": "viewer try"}).status_code == 403
    assert as_("erin", tid).post(f"/incidents/{inc['id']}/handoffs", json={"to_user_id": uid("dave"), "note": "nope"}).status_code == 404
    r = b.post(f"/incidents/{inc['id']}/handoffs", json={"to_user_id": uid("dave"), "note": "Pool still saturated; restart did not help"})
    assert r.status_code == 201, r.text
    h = r.json()
    assert h["from_user_id"] == uid("bob") and h["to_user_id"] == uid("dave") and h["note"].startswith("Pool still")
    d = as_("carol", tid).get(f"/incidents/{inc['id']}").json()  # teammates (even viewers) see the history
    assert d["incident"]["assignee_id"] == uid("dave") and d["assignee_name"]
    assert d["handoffs"][-1]["id"] == h["id"]
    assert any(t["kind"] == "handoff" and "Pool still saturated" in t["message"] for t in d["timeline"])
    mine = as_("dave", tid).get("/incidents?assignee=me").json()["items"]
    assert any(i["id"] == inc["id"] for i in mine)
    audit = as_("alice").get(f"/teams/{tid}/audit").json()
    assert any(a["action"] == "incident.handoff" and a["target_id"] == inc["id"] for a in audit)
    assert as_("bob").get(f"/teams/{tid}/audit").status_code == 403  # engineers cannot read the audit log


def test_handoff_rejects_personal_and_resolved(team):
    tid = team["id"]
    pers = as_("bob").post("/incidents", json={**INCIDENT, "title": "collab: personal"}).json()
    assert as_("bob").post(f"/incidents/{pers['id']}/handoffs", json={"to_user_id": uid("dave"), "note": "team only"}).status_code == 400
    as_("bob").delete(f"/incidents/{pers['id']}")
    inc = as_("bob", tid).post("/incidents", json={**INCIDENT, "title": "collab: resolved"}).json()
    as_("bob", tid).patch(f"/incidents/{inc['id']}", json={"status": "resolved"})
    assert as_("bob", tid).post(f"/incidents/{inc['id']}/handoffs", json={"to_user_id": uid("dave"), "note": "too late"}).status_code == 409


# ---------------- similar-incident alerts ----------------
def test_similar_alert_finds_teammates_verified_fix(team):
    tid = team["id"]
    tok = f"vq{uuid.uuid4().hex[:6]}"
    S["team_token"] = tok
    src = as_("bob", tid).post("/incidents", json={
        **INCIDENT, "service": "image-resizer", "title": f"Thumbnail jobs failing: libvips out of memory {tok}",
        "error_message": f"vips_image_new: out of memory allocating 2.1GB buffer ({tok})"}).json()
    S["similar_src"] = src["id"]
    r = as_("bob", tid).post(f"/incidents/{src['id']}/resolutions", json={
        "outcome": "verified_success", "root_cause": f"Unbounded source image size let libvips allocate huge buffers {tok}",
        "action": f"Cap input to 40MP and set VIPS_CONCURRENCY=2 on the resizer pods {tok}"})
    assert r.json()["resolution"]["retained"] is True
    new = as_("alice", tid).post("/incidents", json={
        **INCIDENT, "service": "media-pipeline", "title": "Image thumbnail generation crashing with libvips OOM",
        "error_message": "vips: out of memory while allocating buffer for large upload"}).json()
    for _ in range(4):
        s = as_("alice", tid).get(f"/incidents/{new['id']}/similar").json()
        if s["matches"]:
            break
        time.sleep(3)
    m = next((x for x in s["matches"] if x["incident_id"] == src["id"]), None)
    assert m, s
    assert m["semantic"] >= s["threshold"] and m["fix"]["action"].startswith("Cap input") and m["fix"]["verified_by"]
    assert as_("carol", tid).get(f"/incidents/{new['id']}/similar").status_code == 200  # viewers can see alerts
    unrelated = as_("alice", tid).post("/incidents", json={
        **INCIDENT, "service": "dns", "title": "Internal DNS resolution flapping for *.svc.cluster.local",
        "error_message": "SERVFAIL lookup kube-dns timeout"}).json()
    assert all(x["incident_id"] != src["id"] for x in as_("alice", tid).get(f"/incidents/{unrelated['id']}/similar").json()["matches"])
    pers = as_("alice").post("/incidents", json={**INCIDENT, "service": "media-pipeline",
                                                  "title": "Image thumbnail generation crashing with libvips OOM",
                                                  "error_message": "vips: out of memory while allocating buffer"}).json()
    assert all(x["incident_id"] != src["id"] for x in as_("alice").get(f"/incidents/{pers['id']}/similar").json()["matches"])
    as_("alice").delete(f"/incidents/{pers['id']}")


# ---------------- weekly review ----------------
def test_weekly_review_from_real_rows(team):
    tid = team["id"]
    a = as_("bob", tid)
    fail_inc = a.post("/incidents", json={**INCIDENT, "title": "collab: failed fix"}).json()
    a.post(f"/incidents/{fail_inc['id']}/resolutions", json={"outcome": "failed", "action": "Restarted the pods",
                                                             "notes": "lag returned after 5 minutes"})
    sig_body = {**INCIDENT, "service": "ledger", "error_message": f"ERROR deadlock detected on table ledger_entries {uuid.uuid4().hex[:4]}"}
    r1 = a.post("/incidents", json={**sig_body, "title": "collab: ledger deadlock #1"}).json()
    r2 = a.post("/incidents", json={**sig_body, "title": "collab: ledger deadlock #2"}).json()
    assert r1["error_signature"] == r2["error_signature"]
    rv = as_("carol", tid).get("/reviews/weekly").json()
    assert rv["totals"]["verified_fixes"] >= 1 and rv["totals"]["failed_attempts"] >= 1 and rv["totals"]["handoffs"] >= 1
    assert any(f["incident_id"] == S["similar_src"] for f in rv["confirmed_fixes"])
    assert any(f["incident_id"] == fail_inc["id"] and f["notes"] for f in rv["failed_attempts"])
    g = next(g for g in rv["recurring"] if g["signature"] == r1["error_signature"][:200])
    assert g["occurrences_total"] >= 2 and set(g["refs_in_week"]) >= {f"INC-{r1['ref']}", f"INC-{r2['ref']}"}
    assert rv["week_start"] in rv["available_weeks"]
    empty = as_("carol", tid).get("/reviews/weekly?week=2020-01-08").json()
    assert empty["week_start"] == "2020-01-06" and empty["totals"]["opened"] == 0 and empty["confirmed_fixes"] == []
    assert as_("carol", tid).get("/reviews/weekly?week=notadate").status_code == 422
    assert as_("erin", tid).get("/reviews/weekly").status_code == 404


# ---------------- ownership transfer ----------------
def test_ownership_transfer(team):
    tid, name = team["id"], team["name"]
    assert as_("alice").post(f"/teams/{tid}/transfer", json={"new_owner_id": uid("bob"), "confirm_name": name}).status_code == 400  # engineer
    assert as_("alice").post(f"/teams/{tid}/transfer", json={"new_owner_id": uid("dave"), "confirm_name": "wrong"}).status_code == 400
    assert as_("dave").post(f"/teams/{tid}/transfer", json={"new_owner_id": uid("dave"), "confirm_name": name}).status_code == 403
    r = as_("alice").post(f"/teams/{tid}/transfer", json={"new_owner_id": uid("dave"), "confirm_name": name})
    assert r.status_code == 200 and r.json()["my_role"] == "admin"
    assert as_("dave", tid).get("/workspace").json()["role"] == "owner"
    assert as_("alice", tid).get("/workspace").json()["role"] == "admin"
    assert as_("alice").post(f"/teams/{tid}/close", json={"confirm_name": name}).status_code == 403  # no longer owner
    audit = as_("dave").get(f"/teams/{tid}/audit").json()
    t = next(a for a in audit if a["action"] == "team.ownership_transferred")
    assert t["actor_id"] == uid("alice") and t["target_id"] == uid("dave")


# ---------------- closure ----------------
def test_close_team_removes_only_its_memory(team):
    tid, name = team["id"], team["name"]
    # memories that must survive: alice's personal memory and another team's memory
    ptok, otok = f"pk{uuid.uuid4().hex[:6]}", f"ok{uuid.uuid4().hex[:6]}"
    pinc = as_("alice").post("/incidents", json={**INCIDENT, "title": f"collab personal {ptok}"}).json()
    as_("alice").post(f"/incidents/{pinc['id']}/resolutions", json={"outcome": "verified_success", "root_cause": f"cause {ptok}",
                                                                    "action": f"Personal fix {ptok} applied"})
    other = as_("alice").post("/teams", json={"name": f"collab-other-{uuid.uuid4().hex[:4]}"}).json()["id"]
    oinc = as_("alice", other).post("/incidents", json={**INCIDENT, "title": f"other team {otok}"}).json()
    as_("alice", other).post(f"/incidents/{oinc['id']}/resolutions", json={"outcome": "verified_success", "root_cause": f"cause {otok}",
                                                                          "action": f"Other team fix {otok} applied"})
    assert _found(as_("dave", tid), "libvips out of memory thumbnail fix", S["similar_src"])  # team memory exists before closing
    assert as_("dave").post(f"/teams/{tid}/close", json={"confirm_name": "nope"}).status_code == 400
    r = as_("dave").post(f"/teams/{tid}/close", json={"confirm_name": name})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "closed" and out["documents_deleted"] >= 1 and out["delete_failures"] == []
    assert out["remaining_memory_units"] == 0 and out["incidents_archived"] >= 4
    # read-only archive: incidents still readable, every action blocked
    c = as_("bob", tid)
    assert c.get(f"/incidents/{S['handoff_inc']}").status_code == 200
    assert c.get("/reviews/weekly").status_code == 200
    assert c.post("/incidents", json=INCIDENT).status_code == 403
    assert c.patch(f"/incidents/{S['handoff_inc']}", json={"severity": "low"}).status_code == 403
    assert c.post(f"/incidents/{S['handoff_inc']}/handoffs", json={"to_user_id": uid("dave"), "note": "after close"}).status_code == 403
    assert c.post("/memory/recall", json={"query": "anything"}).status_code == 403
    cur = c.get("/workspace").json()
    assert cur["closed"] is True and cur["permissions"] == ["incident:read"]
    assert as_("dave").post(f"/teams/{tid}/invites", json={"email": "z+clerk_test@recallx.dev", "role": "viewer"}).status_code == 409
    assert any(t["id"] == tid and t["status"] == "closed" for t in as_("bob").get("/workspaces").json()["teams"])
    # other scopes untouched
    assert _found(as_("alice"), f"collab personal {ptok} fix", pinc["id"])
    assert _found(as_("alice", other), f"other team {otok} fix", oinc["id"])
    audit = as_("dave").get(f"/teams/{tid}/audit").json()
    closed = next(a for a in audit if a["action"] == "team.closed")
    assert closed["detail"]["remaining_memory_units"] == 0
    as_("alice").delete(f"/incidents/{pinc['id']}")
