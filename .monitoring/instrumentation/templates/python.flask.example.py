"""Example Flask metrics instrumentation (Unified Contract via prometheus_client)."""
from time import perf_counter
from flask import Response, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, REGISTRY, generate_latest

REQUESTS = Counter(
    "app_http_requests_total", "HTTP requests", ["method", "route", "status_code"]
)
ERRORS = Counter(
    "app_http_errors_total", "HTTP 5xx errors", ["method", "route", "status_code"]
)
DURATION = Histogram(
    "app_http_request_duration_seconds", "HTTP request duration in seconds", ["method", "route"],
    buckets=[0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0],
)

@app.before_request
def _umb_before():
    request._umb_start = perf_counter()

@app.after_request
def _umb_after(response):
    if request.path != "/metrics":
        route = request.url_rule.rule if request.url_rule else "unmatched"
        REQUESTS.labels(request.method, route, str(response.status_code)).inc()
        if response.status_code >= 500:
            ERRORS.labels(request.method, route, str(response.status_code)).inc()
        DURATION.labels(request.method, route).observe(perf_counter() - getattr(request, "_umb_start", perf_counter()))
    return response

@app.route("/metrics")
def _umb_metrics():
    return Response(generate_latest(REGISTRY), mimetype=CONTENT_TYPE_LATEST)
# Install: python -m pip install prometheus-client
