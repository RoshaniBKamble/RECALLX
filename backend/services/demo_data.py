"""DEMONSTRATION DATA — fictional organisation "Northwind Pay".

These scenarios are created as normal incident rows (flagged is_demo) and go through the
exact same investigation, feedback and Hindsight retain/recall logic as any other incident.
"""

SCENARIOS: dict[str, dict] = {
    # --- guided walkthrough --------------------------------------------------------
    "walk-1-db-timeout": {
        "title": "[DEMO] Checkout API failing with database connection timeouts",
        "description": "Northwind Pay checkout-api started returning HTTP 503 at 14:02 UTC during the lunch traffic peak. "
                       "Roughly 38% of checkout requests fail. The orders Postgres primary looks healthy (CPU 31%).",
        "error_message": "sqlalchemy.exc.TimeoutError: QueuePool limit of size 10 overflow 5 reached, connection timed out, timeout 30.00",
        "logs": "2026-12-10T14:02:11Z ERROR checkout-api pid=7 GET /v1/checkout -> 503 (30012ms)\n"
                "2026-12-10T14:02:11Z ERROR sqlalchemy.pool QueuePool limit of size 10 overflow 5 reached, connection timed out, timeout 30.00\n"
                "2026-12-10T14:02:12Z WARN  pgbouncer.orders-db.internal:6432 cl_waiting=212 sv_active=20 maxwait=29s\n"
                "2026-12-10T14:02:15Z ERROR checkout-api pid=9 POST /v1/checkout/confirm -> 503 (30004ms)\n"
                "2026-12-10T14:02:20Z INFO  autoscaler checkout-api replicas 6 -> 14",
        "service": "checkout-api", "environment": "production", "severity": "critical", "hours_ago": 120,
    },
    "walk-2-db-timeout-recurring": {
        "title": "[DEMO] Payments worker timing out acquiring Postgres connections",
        "description": "payments-worker jobs are stuck; Sidekiq-style queue latency at 9 minutes. Started right after "
                       "a scale-out of payments-worker from 4 to 12 pods. Same orders database cluster as checkout.",
        "error_message": "sqlalchemy.exc.TimeoutError: QueuePool limit of size 10 overflow 5 reached, connection timed out, timeout 30.00",
        "logs": "2026-12-15T09:41:03Z ERROR payments-worker job=settle_batch QueuePool limit of size 10 overflow 5 reached, connection timed out, timeout 30.00\n"
                "2026-12-15T09:41:04Z WARN  pgbouncer.orders-db.internal:6432 cl_waiting=340 sv_active=20 maxwait=31s\n"
                "2026-12-15T09:41:09Z ERROR payments-worker job=refund_sync retry 3/5 after TimeoutError",
        "service": "payments-worker", "environment": "production", "severity": "high", "hours_ago": 2,
    },
    "walk-3-db-different": {
        "title": "[DEMO] Orders read replica serving stale data — replication lag",
        "description": "Customers see orders missing from history for several minutes after purchase. Writes succeed. "
                       "No connection errors reported by any service.",
        "error_message": "replica orders-db-replica-2 replication lag 412s exceeds threshold 30s",
        "logs": "2026-12-16T11:20:00Z WARN  pg_monitor orders-db-replica-2 replay_lag=412s write_lag=0.4s\n"
                "2026-12-16T11:20:00Z WARN  pg_monitor orders-db-replica-2 disk_io_util=99% wal_receiver active\n"
                "2026-12-16T11:21:30Z INFO  order-history-api GET /v1/orders -> 200 (88ms) rows=0 source=replica-2",
        "service": "order-history-api", "environment": "production", "severity": "medium", "hours_ago": 1,
    },
    # --- additional sample organisation incidents -----------------------------------
    "sample-api-timeout": {
        "title": "[DEMO] Shipping quote API timing out calling carrier gateway",
        "description": "shipping-api p99 latency jumped from 400ms to 10s; requests to the external carrier gateway time out.",
        "error_message": "httpx.ReadTimeout: timed out after 10000ms calling https://carrier-gw.internal/v2/quotes",
        "logs": "2026-12-14T07:12:44Z ERROR shipping-api GET /quotes -> 504 httpx.ReadTimeout timed out after 10000ms\n"
                "2026-12-14T07:12:45Z WARN  circuit-breaker carrier-gw state=half_open failures=57",
        "service": "shipping-api", "environment": "production", "severity": "high", "hours_ago": 60,
    },
    "sample-deploy-failure": {
        "title": "[DEMO] Deployment of notifications-service v2.14 stuck in CrashLoopBackOff",
        "description": "Rolling deploy halted at 1/6 pods. New pods crash on start; old pods still serving.",
        "error_message": "KeyError: 'SMTP_RELAY_HOST' — required environment variable missing",
        "logs": "2026-12-13T16:05:10Z kubelet notifications-7f9c Back-off restarting failed container (CrashLoopBackOff)\n"
                "2026-12-13T16:05:09Z ERROR notifications-service KeyError: 'SMTP_RELAY_HOST'",
        "service": "notifications-service", "environment": "staging", "severity": "medium", "hours_ago": 80,
    },
    "sample-availability": {
        "title": "[DEMO] Merchant dashboard unavailable in eu-west",
        "description": "Health checks fail for merchant-dashboard in eu-west-1 only; us-east fine.",
        "error_message": "upstream connect error or disconnect/reset before headers. reset reason: connection failure (503)",
        "logs": "2026-12-12T22:30:01Z envoy merchant-dashboard upstream connect error or disconnect/reset before headers. reset reason: connection failure\n"
                "2026-12-12T22:30:02Z WARN  lb eu-west-1 healthy_targets=0/4",
        "service": "merchant-dashboard", "environment": "production", "severity": "critical", "hours_ago": 100,
    },
    "sample-auth-failure": {
        "title": "[DEMO] Login failures after identity provider key rotation",
        "description": "auth-gateway rejects valid tokens for ~20% of users since the IdP rotated signing keys.",
        "error_message": "jwt.exceptions.InvalidSignatureError: Signature verification failed (kid=2026-12-a)",
        "logs": "2026-12-11T08:00:31Z ERROR auth-gateway POST /session -> 401 InvalidSignatureError kid=2026-12-a\n"
                "2026-12-11T08:00:31Z INFO  jwks-cache last_refresh=2026-12-10T08:00:00Z ttl=24h",
        "service": "auth-gateway", "environment": "production", "severity": "high", "hours_ago": 150,
    },
}
