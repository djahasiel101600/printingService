"""Safe private-media response construction."""
from __future__ import annotations

import mimetypes
import re
from pathlib import Path
from urllib.parse import quote

from django.conf import settings
from django.http import FileResponse
from django.views.static import serve as static_serve

SAFE_INLINE_TYPES = {"application/pdf", "image/jpeg", "image/png", "image/webp"}
UNSAFE_TYPES = {
    "text/html", "application/xhtml+xml", "image/svg+xml", "text/xml",
    "application/xml", "application/javascript", "text/javascript",
}


def sanitized_filename(name: str) -> str:
    base = Path((name or "download").replace("\\", "/")).name
    base = re.sub(r"[\x00-\x1f\x7f/\\]", "_", base).strip(" .") or "download"
    return base[:180]


def sniff_content_type(name: str, claimed: str = "", prefix: bytes = b"") -> str:
    if prefix.startswith(b"%PDF"):
        return "application/pdf"
    if prefix.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if prefix.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if prefix.startswith(b"RIFF") and prefix[8:12] == b"WEBP":
        return "image/webp"
    # Active text formats can carry a harmless-looking extension and claimed
    # MIME type. Inspect their signatures before trusting either value.
    text_prefix = prefix.lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if text_prefix.startswith((b"<!doctype html", b"<html", b"<head", b"<body", b"<script")):
        return "text/html"
    if text_prefix.startswith(b"<svg"):
        return "image/svg+xml"
    if text_prefix.startswith(b"<?xml"):
        return "application/xml"
    guessed = mimetypes.guess_type(name or "")[0] or ""
    claimed = (claimed or "").split(";", 1)[0].lower()
    return guessed or claimed or "application/octet-stream"


def media_disposition(content_type: str, filename: str, *, download: bool) -> str:
    safe_type = (content_type or "application/octet-stream").split(";", 1)[0].lower()
    disposition = "attachment" if download or safe_type not in SAFE_INLINE_TYPES else "inline"
    fallback = sanitized_filename(filename).encode("ascii", "replace").decode("ascii")
    fallback = fallback.replace("\\", "_").replace('"', "_")
    encoded = quote(sanitized_filename(filename), safe="")
    return f'{disposition}; filename="{fallback}"; filename*=UTF-8\'\'{encoded}'


def private_file_response(field, *, filename: str, claimed_type: str = "", download: bool = False) -> FileResponse:
    field.open("rb")
    prefix = field.read(16)
    field.seek(0)
    content_type = sniff_content_type(filename, claimed_type, prefix)
    if content_type in UNSAFE_TYPES:
        content_type = "application/octet-stream"
    response = FileResponse(field, content_type=content_type, as_attachment=False)
    response["Content-Disposition"] = media_disposition(content_type, filename, download=download)
    response["X-Content-Type-Options"] = "nosniff"
    response["Referrer-Policy"] = "no-referrer"
    response["Content-Security-Policy"] = "sandbox; default-src 'none'"
    response["Cache-Control"] = "private, no-store"
    return response


def public_catalogue_media(request, path):
    """Serve public catalogue cover photos from MEDIA_ROOT/catalogue/ only.

    document_root is pinned to the catalogue subtree and resolved at request
    time, so URL traversal (``..``) can never reach private order uploads and
    override_settings(MEDIA_ROOT=...) keeps working in tests.
    """
    document_root = str(Path(settings.MEDIA_ROOT) / "catalogue")
    return static_serve(request, path, document_root=document_root)
