"""Small in-process TTL cache with per-scope invalidation.

Safe because the backend runs as a single process and every write path that changes a scope's
data calls `bump(scope_key)`. Entries are keyed by (scope_key, version, name) so a bump makes
every older entry unreachable immediately; TTL bounds staleness for anything missed.
"""
import time
from typing import Any

_versions: dict[str, int] = {}
_store: dict[tuple, tuple[float, Any]] = {}
_MAX = 2000


def bump(scope_key: str) -> None:
    _versions[scope_key] = _versions.get(scope_key, 0) + 1


def get(scope_key: str, name: str) -> Any | None:
    hit = _store.get((scope_key, _versions.get(scope_key, 0), name))
    if hit and hit[0] > time.monotonic():
        return hit[1]
    return None


def put(scope_key: str, name: str, value: Any, ttl: float = 60.0) -> None:
    if len(_store) > _MAX:
        now = time.monotonic()
        for k in [k for k, (exp, _) in _store.items() if exp <= now] or list(_store)[: _MAX // 2]:
            _store.pop(k, None)
    _store[(scope_key, _versions.get(scope_key, 0), name)] = (time.monotonic() + ttl, value)


def scope_key(owner_id: str, team_id: str | None) -> str:
    return f"team:{team_id}" if team_id else f"user:{owner_id}"
