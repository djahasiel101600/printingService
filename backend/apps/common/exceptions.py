"""Stable customer-safe errors while retaining server-side diagnostics."""
from __future__ import annotations

import logging

from django.http import JsonResponse
from rest_framework.views import exception_handler

from apps.orders.services.document_preview import PreviewError
from apps.orders.services.file_edits import FileEditError
from print_service.logging import redact_text


log = logging.getLogger(__name__)


def _request_id(request) -> str:
    return getattr(request, "request_id", "") if request else ""


def _safe_response(message: str, code: str, status: int, request_id: str) -> JsonResponse:
    response = JsonResponse({
        "detail": message,
        "code": code,
        "request_id": request_id,
    }, status=status)
    response["X-Request-ID"] = request_id
    return response


def customer_exception_handler(exc, context):
    request = context.get("request")
    request_id = _request_id(request)
    view = context.get("view")
    path = redact_text(getattr(request, "path", ""))

    if isinstance(exc, (FileEditError, PreviewError)):
        log.warning(
            "File processing rejected request_id=%s",
            request_id,
            exc_info=True,
            extra={"event": "file.processing_rejected", "path": path},
        )
        return _safe_response(
            "The file could not be processed. Check the file and try again.",
            "invalid_file",
            400,
            request_id,
        )

    response = exception_handler(exc, context)
    if response is None:
        log.error(
            "Unhandled API exception",
            exc_info=True,
            extra={
                "event": "api.exception",
                "path": path,
                "method": getattr(request, "method", ""),
                "exception_type": type(exc).__name__,
                "view": view.__class__.__name__ if view else "",
            },
        )
        return _safe_response(
            "The request could not be completed. Please try again later.",
            "internal_error",
            500,
            request_id,
        )

    if response.status_code >= 500:
        log.error(
            "Server API exception",
            exc_info=True,
            extra={
                "event": "api.exception",
                "path": path,
                "method": getattr(request, "method", ""),
                "exception_type": type(exc).__name__,
                "status_code": response.status_code,
                "view": view.__class__.__name__ if view else "",
            },
        )
        return _safe_response(
            "The request could not be completed. Please try again later.",
            "internal_error",
            500,
            request_id,
        )

    if response.status_code >= 400:
        log.warning(
            "API request rejected",
            extra={
                "event": "api.rejected",
                "path": path,
                "method": getattr(request, "method", ""),
                "exception_type": type(exc).__name__,
                "status_code": response.status_code,
                "view": view.__class__.__name__ if view else "",
            },
        )

    if hasattr(response, "data") and isinstance(response.data, dict):
        response.data["request_id"] = request_id
    response["X-Request-ID"] = request_id
    return response
