"""Request correlation and sanitized HTTP completion events."""
from __future__ import annotations

import logging
import re
import time
import uuid

from django.http import JsonResponse

from print_service.logging import redact_text, request_id_context


log = logging.getLogger("print_service.requests")
REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
QUIET_PATHS = ("/api/health/", "/api/metrics/")


class RequestIdMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.META.get("HTTP_X_REQUEST_ID", "")
        request_id = incoming if REQUEST_ID_RE.fullmatch(incoming) else str(uuid.uuid4())
        request.request_id = request_id
        request.META["HTTP_X_REQUEST_ID"] = request_id
        context_token = request_id_context.set(request_id)
        started = time.monotonic()
        try:
            response = self.get_response(request)
            response["X-Request-ID"] = request_id
            if not any(request.path.startswith(path) for path in QUIET_PATHS):
                user = getattr(request, "user", None)
                log.info(
                    "request_completed",
                    extra={
                        "event": "http.request_completed",
                        "method": request.method,
                        "path": redact_text(request.path),
                        "status_code": response.status_code,
                        "duration_ms": round((time.monotonic() - started) * 1000, 2),
                        "user_pk": getattr(user, "pk", None) if getattr(user, "is_authenticated", False) else None,
                    },
                )
            return response
        finally:
            request_id_context.reset(context_token)

    def process_exception(self, request, exception):
        log.exception(
            "unhandled_exception",
            extra={
                "event": "http.exception",
                "method": request.method,
                "path": redact_text(request.path),
                "exception_type": type(exception).__name__,
            },
        )
        if request.path.startswith("/api/") or request.path == "/webhook":
            return JsonResponse({
                "detail": "The request could not be completed. Please try again later.",
                "code": "internal_error",
                "request_id": getattr(request, "request_id", ""),
            }, status=500)
        return None
