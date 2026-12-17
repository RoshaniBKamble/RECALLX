"""RECALLX integration tests — run against the live backend with REAL Clerk, PostgreSQL, Groq and Hindsight.

No external service is mocked. If a credential is missing the dependent test fails loudly (it is
reported as NOT EXECUTED in docs/TESTING.md rather than silently passing).
"""
import json
import os
import sys
import urllib.parse
import urllib.request
import uuid

import httpx
import pytest

API = os.environ.get("BACKEND_URL", "http://localhost:8001") + "/api"


def _secret(name):
    if os.environ.get(name):
        return os.environ[name]
    for line in open(os.path.join(os.path.dirname(__file__), "..", ".env")):
        if line.startswith(name + "="):
            return line.split("=", 1)[1].strip().strip('"')
    pytest.fail(f"{name} not set — Clerk-dependent tests NOT EXECUTED")


def _clerk(path, body=None):
    req = urllib.request.Request("https://api.clerk.com/v1" + path, data=json.dumps(body).encode() if body else None,
                                 method="POST" if body else "GET",
                                 headers={"Authorization": "Bearer " + _secret("CLERK_SECRET_KEY"),
                                          "Content-Type": "application/json", "User-Agent": "recallx-test"})
    return json.load(urllib.request.urlopen(req))


def _token(email):
    found = _clerk(f"/users?email_address={urllib.parse.quote(email)}")
    user = found[0] if found else _clerk("/users", {"email_address": [email], "password": "Recallx-test-pass-2026!",
                                                    "skip_password_checks": True})
    sess = _clerk("/sessions", {"user_id": user["id"]})
    return _clerk(f"/sessions/{sess['id']}/tokens", {"expires_in_seconds": 3600})["jwt"]


@pytest.fixture(scope="module")
def alice():
    return httpx.Client(base_url=API, headers={"Authorization": f"Bearer {_token('alice+clerk_test@recallx.dev')}"}, timeout=300)


@pytest.fixture(scope="module")
def bob():
    return httpx.Client(base_url=API, headers={"Authorization": f"Bearer {_token('bob+clerk_test@recallx.dev')}"}, timeout=300)


INCIDENT = {"title": "pytest: inventory-api Redis ECONNREFUSED", "description": "Cache unavailable after node restart.",
            "error_message": "Error: connect ECONNREFUSED 10.0.4.12:6379", "logs": "ERROR inventory-api redis connect ECONNREFUSED 10.0.4.12:6379",
            "service": "inventory-api", "environment": "staging", "severity": "medium"}


# ---------------- authentication & authorization ----------------
def test_protected_endpoint_requires_token():
    assert httpx.get(API + "/incidents").status_code == 401


def test_invalid_token_rejected():
    assert httpx.get(API + "/incidents", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401


def test_me_provisions_user(alice):
    r = alice.get("/me")
    assert r.status_code == 200 and r.json()["id"].startswith("user_")


# ---------------- database ----------------
def test_incident_crud_and_validation(alice):
    assert alice.post("/incidents", json={**INCIDENT, "severity": "urgent"}).status_code == 422
    r = alice.post("/incidents", json=INCIDENT)
    assert r.status_code == 201
    inc = r.json()
    assert "ECONNREFUSED" in inc["error_signature"]
    assert alice.patch(f"/incidents/{inc['id']}", json={"status": "investigating"}).json()["status"] == "investigating"
    # persistence: a brand-new client/connection reads the same row back from PostgreSQL
    fresh = httpx.Client(base_url=API, headers=dict(alice.headers), timeout=60)
    detail = fresh.get(f"/incidents/{inc['id']}").json()
    assert detail["incident"]["title"] == INCIDENT["title"]
    assert any(t["kind"] == "status" for t in detail["timeline"])
    assert alice.get("/incidents", params={"q": "ECONNREFUSED"}).json()["total"] >= 1
    assert alice.delete(f"/incidents/{inc['id']}").status_code == 204
    assert alice.get(f"/incidents/{inc['id']}").status_code == 404


def test_user_isolation(alice, bob):
    inc = alice.post("/incidents", json=INCIDENT).json()
    assert bob.get(f"/incidents/{inc['id']}").status_code == 404
    assert bob.patch(f"/incidents/{inc['id']}", json={"title": "hijack"}).status_code == 404
    assert bob.delete(f"/incidents/{inc['id']}").status_code == 404
    assert all(i["id"] != inc["id"] for i in bob.get("/incidents").json()["items"])
    alice.delete(f"/incidents/{inc['id']}")


# ---------------- Hindsight (live) ----------------
def test_hindsight_retain_recall_isolated(alice, bob):
    marker = f"zx{uuid.uuid4().hex[:6]}"
    inc = alice.post("/incidents", json={**INCIDENT, "title": f"pytest {marker} redis outage"}).json()
    r = alice.post(f"/incidents/{inc['id']}/resolutions", json={
        "action": f"Restarted redis sentinel {marker} and re-pointed inventory-api to the new primary",
        "outcome": "verified_success", "root_cause": f"Sentinel {marker} failover left clients on the old primary IP"})
    assert r.status_code == 201, r.text
    assert r.json()["resolution"]["retained"] is True, r.json().get("retain_error")
    # recall in a separate client session
    fresh = httpx.Client(base_url=API, headers={"Authorization": f"Bearer {_token('alice+clerk_test@recallx.dev')}"}, timeout=120)
    res = fresh.post("/memory/recall", json={"query": f"redis sentinel {marker} failover"}).json()["results"]
    assert any(marker in (m["text"] or "") or m["metadata"].get("incident_id") == inc["id"] for m in res)
    # Bob must never recall Alice's memory
    bres = bob.post("/memory/recall", json={"query": f"redis sentinel {marker} failover"}).json()["results"]
    assert all(m["metadata"].get("incident_id") != inc["id"] for m in bres)
    alice.delete(f"/incidents/{inc['id']}")


def test_hindsight_reflect(alice):
    r = alice.post("/memory/reflect", json={"query": "What incident resolutions have been verified?", "budget": "low"})
    assert r.status_code == 200 and isinstance(r.json()["text"], str) and r.json()["text"]


# ---------------- Groq (live) ----------------
def test_groq_investigation_structured(alice):
    inc = alice.post("/incidents", json=INCIDENT).json()
    r = alice.post(f"/incidents/{inc['id']}/investigate", json={"mode": "memory"})
    assert r.status_code == 200, r.text
    res = r.json()["investigation"]["result"]
    for k in ("summary", "possible_root_causes", "diagnostic_steps", "suggested_resolution", "confidence_percent", "uncertainty"):
        assert k in res
    assert 0 <= res["confidence_percent"] <= 100
    for ev in res["log_evidence"]:
        assert "verified_in_input" in ev
    alice.delete(f"/incidents/{inc['id']}")


# ---------------- analytics / status ----------------
def test_analytics_and_status(alice):
    a = alice.get("/analytics").json()
    assert {"total", "by_severity", "trend", "modes"} <= a.keys() and len(a["trend"]) == 30
    s = alice.get("/system/status").json()
    assert s["database"]["ok"] and s["hindsight"]["ok"]
