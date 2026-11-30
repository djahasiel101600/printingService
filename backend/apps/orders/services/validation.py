"""Synchronous upload validation performed before an order can become payable."""
from __future__ import annotations

import io
import logging
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass

import filetype
from PIL import Image
from pypdf import PdfReader

from django.conf import settings

from ..models import IMAGE_EXTENSIONS, LEGACY_EXTENSIONS, PREVIEWABLE_EXTENSIONS
from .storage import StagedUpload, discard_staged_uploads, stage_upload

log = logging.getLogger(__name__)

OFFICE_MIMES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}
OFFICE_ROOTS = {
    "docx": "word/document.xml",
    "xlsx": "xl/workbook.xml",
    "pptx": "ppt/presentation.xml",
}
IMAGE_MIMES = {
    "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp",
}
TEXT_MIMES = {"txt": "text/plain", "md": "text/markdown", "csv": "text/csv"}


class UploadValidationError(Exception):
    """A stable customer-safe validation failure."""

    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.detail = detail

    def as_dict(self) -> dict:
        return {"detail": self.detail, "code": self.code}


@dataclass(frozen=True)
class ValidatedUpload:
    staged: StagedUpload
    extension: str
    file_type: str
    content_type: str

    @property
    def checksum(self) -> str:
        return self.staged.checksum

    @property
    def size(self) -> int:
        return self.staged.size

    @property
    def safe_name(self) -> str:
        return self.staged.safe_name


def validate_upload_batch(uploaded_files, *, existing_size: int = 0) -> list[ValidatedUpload]:
    """Stage and validate a complete request, cleaning up on any failure."""
    uploads = list(uploaded_files)
    if not uploads:
        raise UploadValidationError("files_required", "At least one file is required.")
    if len(uploads) > int(settings.MAX_ORDER_FILES):
        raise UploadValidationError(
            "too_many_files",
            f"An order can contain at most {settings.MAX_ORDER_FILES} files.",
        )

    aggregate_limit = int(settings.MAX_ORDER_UPLOAD_MB) * 1024 * 1024
    declared_total = int(existing_size) + sum(int(getattr(item, "size", 0) or 0) for item in uploads)
    if declared_total > aggregate_limit:
        raise UploadValidationError(
            "aggregate_size_exceeded",
            f"Total files for an order cannot exceed {settings.MAX_ORDER_UPLOAD_MB}MB.",
        )

    validated: list[ValidatedUpload] = []
    checksums: set[str] = set()
    try:
        for uploaded in uploads:
            name = str(getattr(uploaded, "name", "") or "")
            extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
            if extension in LEGACY_EXTENSIONS:
                raise UploadValidationError(
                    "legacy_file_type",
                    f"The legacy '.{extension}' format is not supported. Upload the modern "
                    f"'.{extension}x' version, or a PDF.",
                )
            if extension not in PREVIEWABLE_EXTENSIONS:
                raise UploadValidationError(
                    "unsupported_file_type",
                    f"'{name}' has an unsupported file type. Upload a PDF, an image, "
                    "or a Word/Excel/PowerPoint/text document.",
                )
            try:
                staged = stage_upload(uploaded)
            except ValueError as exc:
                if str(exc) == "file_too_large":
                    raise UploadValidationError(
                        "file_too_large",
                        f"'{name}' exceeds the {settings.MAX_UPLOAD_MB}MB per-file limit.",
                    ) from exc
                raise
            validated.append(ValidatedUpload(
                staged=staged,
                extension=extension,
                file_type=_file_type(extension),
                content_type="",
            ))
            if staged.checksum in checksums:
                raise UploadValidationError(
                    "duplicate_file", "The same file content cannot be uploaded twice in one order.",
                )
            checksums.add(staged.checksum)

        actual_total = int(existing_size) + sum(item.size for item in validated)
        if actual_total > aggregate_limit:
            raise UploadValidationError(
                "aggregate_size_exceeded",
                f"Total files for an order cannot exceed {settings.MAX_ORDER_UPLOAD_MB}MB.",
            )

        results = []
        for item in validated:
            content = item.staged.read()
            detected_type = _validate_content(item.extension, content)
            results.append(ValidatedUpload(
                staged=item.staged,
                extension=item.extension,
                file_type=item.file_type,
                content_type=detected_type,
            ))
        return results
    except Exception:
        discard_staged_uploads(item.staged for item in validated)
        raise


def validate_staged_upload(staged: StagedUpload, extension: str) -> ValidatedUpload:
    """Validate an already staged replacement or generated source."""
    detected_type = _validate_content(extension, staged.read())
    return ValidatedUpload(
        staged=staged,
        extension=extension,
        file_type=_file_type(extension),
        content_type=detected_type,
    )


def _file_type(extension: str) -> str:
    if extension == "pdf":
        return "pdf"
    if extension in IMAGE_EXTENSIONS:
        return "image"
    return "document"


def _validate_content(extension: str, content: bytes) -> str:
    if not content:
        raise UploadValidationError("empty_file", "Empty files cannot be uploaded.")

    if extension == "pdf":
        if not content.startswith(b"%PDF-") or not _signature_is(content, "pdf"):
            raise UploadValidationError(
                "file_signature_mismatch", "The file extension does not match its PDF content.",
            )
        try:
            reader = PdfReader(io.BytesIO(content), strict=True)
            if reader.is_encrypted or len(reader.pages) == 0:
                raise ValueError("encrypted or empty PDF")
            for page in reader.pages:
                float(page.mediabox.width)
                float(page.mediabox.height)
        except Exception as exc:  # noqa: BLE001 - parser details stay in server logs
            log.warning("Rejected invalid PDF upload", exc_info=True)
            raise UploadValidationError("invalid_pdf", "The PDF is malformed or encrypted.") from exc
        return "application/pdf"

    if extension in IMAGE_EXTENSIONS:
        expected = {"jpg": "jpg", "jpeg": "jpg", "png": "png", "webp": "webp"}[extension]
        if not _signature_is(content, expected):
            raise UploadValidationError(
                "file_signature_mismatch", "The file extension does not match its image content.",
            )
        try:
            with Image.open(io.BytesIO(content)) as image:
                image.verify()
            with Image.open(io.BytesIO(content)) as image:
                image.load()
                if image.width <= 0 or image.height <= 0:
                    raise ValueError("empty image dimensions")
        except Exception as exc:  # noqa: BLE001
            log.warning("Rejected invalid image upload", exc_info=True)
            raise UploadValidationError("invalid_image", "The image is malformed or cannot be decoded.") from exc
        return IMAGE_MIMES[extension]

    if extension in OFFICE_MIMES:
        if not zipfile.is_zipfile(io.BytesIO(content)):
            raise UploadValidationError(
                "file_signature_mismatch", "The file extension does not match its Office document content.",
            )
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                names = set(archive.namelist())
                main_part = OFFICE_ROOTS[extension]
                if main_part not in names:
                    raise ValueError("missing Office main document part")
                # Minimal valid packages used by document converters may omit
                # [Content_Types].xml, but the main document must be well-formed
                # XML and the archive must pass ZIP CRC verification.
                ET.fromstring(archive.read(main_part))
                if "[Content_Types].xml" in names:
                    ET.fromstring(archive.read("[Content_Types].xml"))
                if archive.testzip() is not None:
                    raise ValueError("corrupt Office package entry")
        except Exception as exc:  # noqa: BLE001
            log.warning("Rejected invalid Office upload", exc_info=True)
            raise UploadValidationError(
                "invalid_office_document", "The Office document package is malformed.",
            ) from exc
        return OFFICE_MIMES[extension]

    if extension in TEXT_MIMES:
        if _signature_is(content, "html") or _signature_is(content, "xml"):
            raise UploadValidationError(
                "file_signature_mismatch", "Active HTML/XML content cannot be uploaded as text.",
            )
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise UploadValidationError(
                "invalid_text_document", "Text documents must use UTF-8 encoding.",
            ) from exc
        if "\x00" in text or any(ord(char) < 32 and char not in "\n\r\t" for char in text):
            raise UploadValidationError(
                "invalid_text_document", "The text document contains unsupported control characters.",
            )
        return TEXT_MIMES[extension]

    raise UploadValidationError("unsupported_file_type", "This file type is not supported.")


def _signature_is(content: bytes, extension: str) -> bool:
    try:
        kind = filetype.guess(content[:8192])
    except Exception:  # noqa: BLE001
        return False
    return bool(kind and kind.extension == extension)
