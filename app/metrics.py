"""Numbers collected by Prometheus. The charts live in monitoring/dashboard.json.

Each process serves its own on port 9100, reachable only inside Docker: Nginx does
not forward it, so visitors of the site cannot see this data.
"""

import time

from prometheus_client import Counter, Gauge, Histogram, start_http_server

PORT = 9100

REQUEST_DURATION = Histogram(
    "tickets_request_duration_seconds",
    "API response time, by route and status code",
    ["method", "route", "status"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 3, 5, 7.5, 10, 15, 20, 30, 45, 60),
)
REQUESTS_IN_PROGRESS = Gauge("tickets_requests_in_progress", "Requests being served right now")
DB_CONNECTIONS = Gauge("tickets_db_connections_in_use", "Database connections used by this process")
LIVE_SCREENS = Gauge("tickets_live_screens", "Screens receiving live updates")
PAYMENTS = Counter("tickets_payments", "Processed payments", ["result"])
NEWEST_EVENT = Gauge("tickets_newest_event", "Tickets and queue of the newest event", ["state"])

# Start at zero. A series born on the first error is born already worth 1, and
# Prometheus, which measures increases, would never see that error.
for _route in ("/eventos/{evento_id}/compras", "/eventos/{evento_id}/espera"):
    for _status in (200, 201, 409, 500, 503):
        REQUEST_DURATION.labels("POST", _route, _status)
for _result in ("approved", "declined", "expired", "ignored", "failed"):
    PAYMENTS.labels(_result)


def serve_metrics() -> None:
    start_http_server(PORT)


class RequestMetrics:
    """Times every request, except live screens, which stay open for minutes on purpose."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope["path"].endswith("/ao-vivo"):
            return await self.app(scope, receive, send)

        status = 500  # stands if the request fails before answering

        async def record_status(message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        start = time.perf_counter()
        REQUESTS_IN_PROGRESS.inc()
        try:
            await self.app(scope, receive, record_status)
        finally:
            REQUESTS_IN_PROGRESS.dec()
            # The route template (/eventos/{evento_id}), not the address: every distinct
            # value becomes a new series in Prometheus.
            route = getattr(scope.get("route"), "path", "unknown")
            elapsed = time.perf_counter() - start
            REQUEST_DURATION.labels(scope["method"], route, status).observe(elapsed)
