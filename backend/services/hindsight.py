"""Hindsight Cloud memory client (official REST API, https://docs.hindsight.ai/cloud/).

Scoping: a PERSONAL memory is tagged `user:<owner_id>`; a TEAM memory is tagged `team:<team_id>`
(never with a user tag). Every recall/reflect filters on exactly one of those tags with
`tags_match="all_strict"`, so personal memory, each team's memory and other users' memory never mix.
Every call is recorded in the memory_events table (the Memory Explorer's audit trail).
"""
import logging
import os
import time
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from lib import cache
from models.tables import MemoryEvent

log = logging.getLogger("recallx.hindsight")

DEFAULT_BASE = "https://api.hindsight.vectorize.io/v1/default"


class HindsightError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def _base() -> str:
    return os.environ.get("HINDSIGHT_API_BASE", DEFAULT_BASE).rstrip("/")


def bank_id() -> str:
    return os.environ.get("HINDSIGHT_BANK_ID", "recallx-incidents")


def user_tag(owner_id: str) -> str:
    return f"user:{owner_id}"


def scope_tag(owner_id: str, team_id: str | None) -> str:
    return f"team:{team_id}" if team_id else user_tag(owner_id)


def configured() -> bool:
    return bool(os.environ.get("HINDSIGHT_API_KEY"))


async def _request(method: str, path: str, body: dict | None = None, timeout: float = 90.0) -> dict:
    if not configured():
        raise HindsightError("Hindsight is not configured (HINDSIGHT_API_KEY missing)")
    headers = {"Authorization": f"Bearer {os.environ['HINDSIGHT_API_KEY']}"}
    url = f"{_base()}/banks/{bank_id()}{path}"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=10.0)) as c:
            r = await c.request(method, url, headers=headers, json=body)
    except httpx.HTTPError as exc:
        raise HindsightError(f"Hindsight unreachable: {type(exc).__name__}") from exc
    if r.status_code >= 400:
        msg = {401: "Hindsight API key rejected", 402: "Hindsight credits exhausted",
               403: "Hindsight key not allowed for this bank", 404: "Hindsight resource not found",
               429: "Hindsight rate limit reached"}.get(r.status_code, f"Hindsight error {r.status_code}")
        log.warning("hindsight %s %s -> %s", method, path, r.status_code)
        raise HindsightError(msg, r.status_code)
    return r.json() if r.content else {}


async def _log(db: AsyncSession, **kw) -> MemoryEvent:
    cache.bump(cache.scope_key(kw["owner_id"], kw.get("team_id")))
    ev = MemoryEvent(**kw)
    db.add(ev)
    await db.flush()
    return ev


def _slim_result(r: dict) -> dict:
    return {
        "id": r.get("id"),
        "text": r.get("text"),
        "type": r.get("type"),
        "context": r.get("context"),
        "entities": r.get("entities") or [],
        "metadata": r.get("metadata") or {},
        "document_id": r.get("document_id"),
        "mentioned_at": r.get("mentioned_at"),
        "occurred_start": r.get("occurred_start"),
        "scores": r.get("scores") or {},
        "proof_count": r.get("proof_count"),
    }


async def retain(
    db: AsyncSession, *, owner_id: str, incident_id: str | None, document_id: str, content: str,
    context: str, metadata: dict[str, str], extra_tags: list[str] | None = None, timestamp: str | None = None,
    team_id: str | None = None,
) -> dict:
    tags = [scope_tag(owner_id, team_id), *(extra_tags or [])]
    item: dict[str, Any] = {
        "content": content, "context": context, "document_id": document_id,
        "metadata": {k: str(v) for k, v in metadata.items() if v is not None}, "tags": tags,
    }
    if timestamp:
        item["timestamp"] = timestamp
    t0 = time.perf_counter()
    try:
        res = await _request("POST", "/memories", {"items": [item], "async": False})
    except HindsightError as exc:
        await _log(db, owner_id=owner_id, team_id=team_id, incident_id=incident_id, operation="retain", status="error",
                   query=context, document_id=document_id, latency_ms=int((time.perf_counter() - t0) * 1000),
                   detail={"content_preview": content[:400]}, error=str(exc))
        raise
    await _log(db, owner_id=owner_id, team_id=team_id, incident_id=incident_id, operation="retain", status="success",
               query=context, document_id=document_id, result_count=res.get("items_count", 0),
               latency_ms=int((time.perf_counter() - t0) * 1000),
               detail={"content_preview": content[:1200], "usage": res.get("usage"), "tags": tags,
                       "metadata": item["metadata"]})
    return res


async def recall(
    db: AsyncSession, *, owner_id: str, query: str, incident_id: str | None = None,
    budget: str = "mid", max_tokens: int = 3000, purpose: str = "recall", team_id: str | None = None,
) -> list[dict]:
    body = {"query": query[:2000], "tags": [scope_tag(owner_id, team_id)], "tags_match": "all_strict",
            "budget": budget, "max_tokens": max_tokens}
    t0 = time.perf_counter()
    try:
        res = await _request("POST", "/memories/recall", body, timeout=60)
    except HindsightError as exc:
        await _log(db, owner_id=owner_id, team_id=team_id, incident_id=incident_id, operation="recall", status="error",
                   query=query, latency_ms=int((time.perf_counter() - t0) * 1000), detail={"purpose": purpose},
                   error=str(exc))
        raise
    results = [_slim_result(r) for r in res.get("results", [])]
    await _log(db, owner_id=owner_id, team_id=team_id, incident_id=incident_id, operation="recall", status="success",
               query=query, result_count=len(results), latency_ms=int((time.perf_counter() - t0) * 1000),
               detail={"purpose": purpose, "budget": budget, "results": results[:15]})
    return results


async def reflect(
    db: AsyncSession, *, owner_id: str, query: str, incident_id: str | None = None, budget: str = "low",
    team_id: str | None = None,
) -> dict:
    body = {"query": query[:2000], "tags": [scope_tag(owner_id, team_id)], "tags_match": "all_strict",
            "budget": budget, "max_tokens": 1200, "include": {"facts": {}}}
    t0 = time.perf_counter()
    try:
        res = await _request("POST", "/reflect", body, timeout=120)
    except HindsightError as exc:
        await _log(db, owner_id=owner_id, team_id=team_id, incident_id=incident_id, operation="reflect", status="error",
                   query=query, latency_ms=int((time.perf_counter() - t0) * 1000), detail={}, error=str(exc))
        raise
    based_on = [_slim_result(m) for m in ((res.get("based_on") or {}).get("memories") or [])]
    out = {"text": res.get("text", ""), "based_on": based_on, "usage": res.get("usage")}
    await _log(db, owner_id=owner_id, team_id=team_id, incident_id=incident_id, operation="reflect", status="success",
               query=query, result_count=len(based_on), latency_ms=int((time.perf_counter() - t0) * 1000),
               detail=out)
    return out


async def delete_document(db: AsyncSession, *, owner_id: str, document_id: str, team_id: str | None = None) -> bool:
    t0 = time.perf_counter()
    try:
        await _request("DELETE", f"/documents/{document_id}")
        ok, err = True, None
    except HindsightError as exc:
        ok, err = (exc.status == 404), str(exc)  # already gone is fine
    await _log(db, owner_id=owner_id, team_id=team_id, incident_id=None, operation="delete", status="success" if ok else "error",
               document_id=document_id, latency_ms=int((time.perf_counter() - t0) * 1000), detail={}, error=err)
    return ok


async def list_document_ids(*, tag: str) -> list[str]:
    """Document ids carrying `tag` (Hindsight's documents index, paged)."""
    import urllib.parse
    ids: list[str] = []
    offset = 0
    while True:
        q = urllib.parse.urlencode([("tags", tag), ("tags_match", "all_strict"), ("limit", "100"), ("offset", str(offset))])
        page = await _request("GET", f"/documents?{q}", timeout=30)
        items = page.get("items", [])
        ids += [d.get("id") or d.get("document_id") for d in items if d.get("id") or d.get("document_id")]
        if len(items) < 100:
            return ids
        offset += 100


async def count_units(*, tag: str) -> int:
    """Memory units (facts and observations) still tagged `tag` — used to verify a deletion."""
    import urllib.parse
    q = urllib.parse.urlencode([("tags", tag), ("tags_match", "all_strict"), ("limit", "1")])
    return int((await _request("GET", f"/graph?{q}", timeout=30)).get("total_units", 0))


async def ping() -> dict:
    t0 = time.perf_counter()
    try:
        res = await _request("GET", "/stats", timeout=10)
        return {"ok": True, "bank_id": res.get("bank_id", bank_id()), "latency_ms": int((time.perf_counter() - t0) * 1000)}
    except HindsightError as exc:
        return {"ok": False, "bank_id": bank_id(), "error": str(exc)}
