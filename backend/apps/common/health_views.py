"""Liveness, readiness, and internal Prometheus scrape views."""
from __future__ import annotations

import hmac
import logging

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from prometheus_client import CONTENT_TYPE_LATEST

from apps.common.health import readiness_checks
from apps.common.metrics import render_metrics


log = logging.getLogger(__name__)


def liveness(_request):
    """Process-only probe; never touches a dependency or external provider."""

    return JsonResponse({"status": "ok"})


def readiness(request):
    checks = readiness_checks()
    healthy = all(status == "ok" for status in checks.values())
    return JsonResponse(
        {"status": "ok" if healthy else "unavailable", "checks": checks},
        status=200 if healthy else 503,
    )


def metrics(request):
    if not settings.METRICS_ENABLED or not settings.METRICS_TOKEN:
        return JsonResponse({"detail": "Not found."}, status=404)
    if request.method != "GET":
        return JsonResponse({"detail": "Method not allowed."}, status=405)
    supplied = request.headers.get("Authorization", "")
    expected = f"Bearer {settings.METRICS_TOKEN}"
    if not hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8")):
        response = JsonResponse({"detail": "Authentication required."}, status=401)
        response["WWW-Authenticate"] = "Bearer"
        return response
    try:
        payload = render_metrics()
    except Exception as exc:
        log.exception("metrics_render_failed", extra={"event": "metrics.render_failed"})
        return JsonResponse(
            {"detail": "Metrics temporarily unavailable.", "error": type(exc).__name__},
            status=503,
        )
    response = HttpResponse(payload, content_type=CONTENT_TYPE_LATEST)
    response["Cache-Control"] = "no-store"
    return response
