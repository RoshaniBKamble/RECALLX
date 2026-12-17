"""Team memory, role permissions, invitations, workspace isolation, cache freshness and the learning
timeline — live against the real backend (Clerk, PostgreSQL, Hindsight; Groq for the one AI test).

Principals: alice = team owner, bob = engineer, carol = viewer (later admin), dave = outsider.
"""
import time
import uuid

import httpx
import pytest

import os, sys  # noqa: E401
sys.path.insert(0, os.path.dirname(__file__))
from test_recallx_live import API, INCIDENT, _token  # noqa: E402

EMAILS = {n: f"{n}+clerk_test@recallx.dev" for n in ("alice", "bob", "carol", "dave")}
_tokens: dict[str, str] = {}


def as_(name: str, ws: str | None = None) -> httpx.Client:
    if name not in _tokens:
        _tokens[name] = _token(EMAILS[name])
    h = {"Authorization": f"Bearer {_tokens[name]}"}
    if ws:
        h["X-Workspace"] = ws
    return httpx.Client(base_url=API, headers=h, timeout=300)


@pytest.fixture(scope="module")
def team():
    """alice creates a fresh team, invites bob (engineer) and carol (viewer); they join on next sign-in."""
    for n in EMAILS:  # make sure every principal is provisioned with its verified email
        assert as_(n).get("/workspaces").status_code == 200
    name = f"pytest-oncall-{uuid.uuid4().hex[:6]}"
    r = as_("alice").post("/teams", json={"name": name})
    assert r.status_code == 201 and r.json()["role"] == "owner"
    tid = r.json()["id"]
    assert as_("alice").post(f"/teams/{tid}/invites", json={"email": EMAILS["bob"], "role": "engineer"}).status_code == 201
    assert as_("alice").post(f"/teams/{tid}/invites", json={"email": EMAILS["carol"].upper(), "role": "viewer"}).status_code == 201
    # duplicate pending invite is rejected
    assert as_("alice").post(f"/teams/{tid}/invites", json={"email": EMAILS["bob"], "role": "viewer"}).status_code == 409
    for n, role in (("bob", "engineer"), ("carol", "viewer")):
        ws = as_(n).get("/workspaces").json()
        assert name in ws["joined"]
        assert any(t["id"] == tid and t["role"] == role for t in ws["teams"])
    return {"id": tid, "name": name}


def test_invited_members_land_in_inviting_team_with_their_role(team):
    d = as_("alice").get(f"/teams/{team['id']}").json()
    roles = {m["email"]: m["role"] for m in d["members"]}
    assert roles[EMAILS["alice"]] == "owner" and roles[EMAILS["bob"]] == "engineer" and roles[EMAILS["carol"]] == "viewer"
    assert d["invites"] == []  # both invites were accepted
    cur = as_("carol", team["id"]).get("/workspace").json()
    assert cur["role"] == "viewer" and "ai:use" not in cur["permissions"]


def test_outsider_and_forged_workspace_get_404(team):
    assert as_("dave", team["id"]).get("/incidents").status_code == 404
    assert as_("dave").get(f"/teams/{team['id']}").status_code == 404
    assert as_("alice", str(uuid.uuid4())).get("/incidents").status_code == 404
    assert as_("dave").post(f"/teams/{team['id']}/invites", json={"email": "x@y.dev", "role": "viewer"}).status_code == 404


def test_team_incidents_are_shared_and_isolated_from_personal(team):
    tid = team["id"]
    r = as_("bob", tid).post("/incidents", json={**INCIDENT, "title": "pytest team: shared incident"})
    assert r.status_code == 201
    inc = r.json()
    assert inc["team_id"] == tid  # stamped from the principal
    # every member sees it in the team workspace ...
    for n in ("alice", "carol"):
        assert as_(n, tid).get(f"/incidents/{inc['id']}").status_code == 200
    # ... but it never appears in anyone's personal workspace, and outsiders cannot load it
    assert as_("bob").get(f"/incidents/{inc['id']}").status_code == 404
    assert all(i["id"] != inc["id"] for i in as_("alice").get("/incidents?limit=500").json()["items"])
    assert as_("dave", None).get(f"/incidents/{inc['id']}").status_code == 404
    # a personal incident is invisible from the team workspace
    pers = as_("alice").post("/incidents", json={**INCIDENT, "title": "pytest personal: private"}).json()
    assert pers["team_id"] is None
    assert as_("bob", tid).get(f"/incidents/{pers['id']}").status_code == 404
    assert as_("alice", tid).get(f"/incidents/{pers['id']}").status_code == 404
    # body cannot inject a workspace
    assert as_("alice").post("/incidents", json={**INCIDENT, "team_id": tid}).status_code == 422
    as_("alice").delete(f"/incidents/{pers['id']}")


def test_viewer_can_read_but_not_act(team):
    tid = team["id"]
    inc = as_("bob", tid).post("/incidents", json={**INCIDENT, "title": "pytest team: viewer target"}).json()
    v = as_("carol", tid)
    assert v.get(f"/incidents/{inc['id']}").status_code == 200
    assert v.post("/memory/recall", json={"query": "redis ECONNREFUSED"}).status_code == 200
    assert v.post("/incidents", json=INCIDENT).status_code == 403
    assert v.patch(f"/incidents/{inc['id']}", json={"severity": "low"}).status_code == 403
    assert v.post(f"/incidents/{inc['id']}/investigate", json={"mode": "memory"}).status_code == 403
    assert v.post(f"/incidents/{inc['id']}/resolutions", json={"action": "restart", "outcome": "verified_success",
                                                               "root_cause": "x y z"}).status_code == 403
    assert v.post(f"/incidents/{inc['id']}/chat", json={"message": "hi"}).status_code == 403
    assert v.post("/memory/reflect", json={"query": "patterns"}).status_code == 403
    assert v.delete(f"/incidents/{inc['id']}").status_code == 403
    assert v.post(f"/teams/{tid}/invites", json={"email": "z@recallx.dev", "role": "viewer"}).status_code == 403


def test_engineer_permissions(team):
    tid = team["id"]
    alice_inc = as_("alice", tid).post("/incidents", json={**INCIDENT, "title": "pytest team: owner's incident"}).json()
    bob_inc = as_("bob", tid).post("/incidents", json={**INCIDENT, "title": "pytest team: bob's incident"}).json()
    e = as_("bob", tid)
    assert e.patch(f"/incidents/{alice_inc['id']}", json={"severity": "high"}).status_code == 200
    assert e.delete(f"/incidents/{alice_inc['id']}").status_code == 403  # engineers delete only their own
    assert e.delete(f"/incidents/{bob_inc['id']}").status_code == 204
    assert e.post(f"/teams/{tid}/invites", json={"email": "z@recallx.dev", "role": "viewer"}).status_code == 403
    assert e.patch(f"/teams/{tid}/members/{as_('carol').get('/me').json()['id']}", json={"role": "engineer"}).status_code == 403
    assert as_("alice", tid).delete(f"/incidents/{alice_inc['id']}").status_code == 204  # owner may delete any


def test_role_grants_and_immediate_revocation(team):
    tid = team["id"]
    ids = {n: as_(n).get("/me").json()["id"] for n in ("alice", "carol")}
    owner = as_("alice")
    assert owner.patch(f"/teams/{tid}/members/{ids['alice']}", json={"role": "viewer"}).status_code == 403  # not self
    assert owner.patch(f"/teams/{tid}/members/{ids['carol']}", json={"role": "admin"}).status_code == 200
    admin = as_("carol")
    assert as_("carol", tid).get("/workspace").json()["role"] == "admin"  # takes effect immediately
    assert admin.post(f"/teams/{tid}/invites", json={"email": "newhire+clerk_test@recallx.dev", "role": "admin"}).status_code == 403
    r = admin.post(f"/teams/{tid}/invites", json={"email": "newhire+clerk_test@recallx.dev", "role": "engineer"})
    assert r.status_code == 201
    assert admin.delete(f"/teams/{tid}/invites/{r.json()['id']}").status_code == 204
    assert admin.patch(f"/teams/{tid}/members/{ids['alice']}", json={"role": "viewer"}).status_code == 403  # cannot touch owner
    assert admin.delete(f"/teams/{tid}/members/{ids['alice']}").status_code == 403
    # owner demotes carol back to viewer: her next privileged call is denied
    assert owner.patch(f"/teams/{tid}/members/{ids['carol']}", json={"role": "viewer"}).status_code == 200
    assert admin.post(f"/teams/{tid}/invites", json={"email": "late+clerk_test@recallx.dev", "role": "viewer"}).status_code == 403
    assert as_("alice").delete(f"/teams/{tid}/members/{ids['alice']}").status_code == 403  # owner cannot leave


def test_team_memory_shared_only_inside_team(team):
    """A verified fix confirmed by bob is retained to TEAM memory and recalled by alice — never outside the team."""
    tid = team["id"]
    token = f"zq{uuid.uuid4().hex[:8]}"
    inc = as_("bob", tid).post("/incidents", json={**INCIDENT, "title": f"pytest team memory {token}",
                                                    "error_message": f"Error: {token} handshake failure"}).json()
    r = as_("bob", tid).post(f"/incidents/{inc['id']}/resolutions", json={
        "action": f"Rotated the {token} TLS certificate on the cache proxy", "outcome": "verified_success",
        "root_cause": f"Expired {token} certificate on the proxy"})
    assert r.status_code == 201 and r.json()["resolution"]["retained"] is True, r.text
    approved = as_("bob", tid).post(f"/incidents/{inc['id']}/resolutions", json={
        "action": "Try restarting the proxy", "outcome": "approved"}).json()
    assert approved["resolution"]["retained"] is False  # untested fixes never become team learning

    def found(client) -> bool:
        res = client.post("/memory/recall", json={"query": f"{token} certificate fix", "budget": "low"}).json()["results"]
        return any(token in (m.get("text") or "") for m in res)

    for _ in range(4):  # retain is synchronous; allow brief indexing lag
        if found(as_("alice", tid)):
            break
        time.sleep(3)
    assert found(as_("alice", tid)), "teammate could not recall the team's verified fix"
    assert found(as_("carol", tid))  # viewers read team memory
    assert not found(as_("alice"))  # not in alice's personal memory
    assert not found(as_("bob"))  # not in the author's personal memory either
    assert not found(as_("dave"))  # outsider
    ev = as_("alice", tid).get("/memory/events?operation=retain&limit=20").json()
    assert any(e["detail"].get("tags", [None])[0] == f"team:{tid}" for e in ev)


def test_analytics_cache_invalidates_on_write(team):
    tid = team["id"]
    c = as_("alice", tid)
    before = c.get("/analytics").json()["total"]
    inc = c.post("/incidents", json={**INCIDENT, "title": "pytest team: cache freshness"}).json()
    assert c.get("/analytics").json()["total"] == before + 1
    c.delete(f"/incidents/{inc['id']}")
    assert c.get("/analytics").json()["total"] == before


def test_learning_timeline_reports_insufficient_data_honestly():
    c = as_("dave")
    tid = c.post("/teams", json={"name": f"pytest-empty-{uuid.uuid4().hex[:6]}"}).json()["id"]
    d = as_("dave", tid).get("/analytics/learning").json()
    assert d["resolved"] == [] and d["investigations"] == []
    assert all(x["status"] == "insufficient_data" and x["change_pct"] is None and x["before"] is None
               for x in d["comparisons"])


def test_learning_timeline_measures_from_real_rows(team):
    d = as_("alice", team["id"]).get("/analytics/learning").json()
    assert d["learned_total"] >= 1  # bob's verified fix above
    assert any(r["title"].startswith("pytest team memory") and r["ttr_minutes"] >= 0 for r in d["resolved"])
    for x in d["comparisons"]:
        if x["status"] == "measured":
            assert x["n_before"] >= d["min_sample"] and x["n_after"] >= d["min_sample"]


def test_removed_member_loses_access_immediately(team):
    tid = team["id"]
    bob_id = as_("bob").get("/me").json()["id"]
    assert as_("bob", tid).get("/incidents").status_code == 200
    assert as_("alice").delete(f"/teams/{tid}/members/{bob_id}").status_code == 204
    assert as_("bob", tid).get("/incidents").status_code == 404
    assert all(t["id"] != tid for t in as_("bob").get("/workspaces").json()["teams"])
