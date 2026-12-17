"""Measure API latency for dashboard-critical endpoints (real token, real DB). Usage: python scripts/timing.py [email]"""
import statistics, sys, time
import httpx
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from live_smoke import API, token_for

email = sys.argv[1] if len(sys.argv) > 1 else "smoke+clerk_test@recallx.dev"
hdr = {"Authorization": f"Bearer {token_for(email)}"}
if len(sys.argv) > 2:
    hdr["X-Workspace"] = sys.argv[2]
with httpx.Client(base_url=API, headers=hdr, timeout=60) as c:
    for path in ["/me", "/analytics", "/incidents?limit=8", "/memory/status", "/analytics/learning", "/dashboard"]:
        ts, code = [], None
        for _ in range(4):
            t = time.perf_counter(); r = c.get(path); ts.append((time.perf_counter() - t) * 1000); code = r.status_code
        print(f"{path:28s} {code}  first={ts[0]:7.0f}ms  median(rest)={statistics.median(ts[1:]):7.0f}ms")
