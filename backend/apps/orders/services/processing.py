"""Queued page counting, document rendering, analysis, and print preparation."""
from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from ..models import Order, OrderFile
from . import document_render
from .color_analysis import (
    analyze_document_pages, analyze_image, analyze_pdf, content_hash,
)
from .document_preview import PreviewError
from .file_edits import FileEditError, count_pages
from .print_prep import (
    PREP_ACTION, RENDER_ACTION, _prep_params, _record_action,
    build_prepared_artifact, page_count_for,
)
from .repricing import PricingLocked, recalculate_locked_quote, reprice_order
from .storage import replace_generated_field
from .lifecycle import transition_order

from apps.promotions.services import (
    PromotionError, finalize_order_promotion, release_order_promotion, reserve_order_promotion,
)

log = logging.getLogger(__name__)


class ProcessingError(Exception):
    def __init__(self, code: str, detail: str = "File processing failed."):
        super().__init__(detail)
        self.code = code
        self.detail = detail


def processing_signature(order_file: OrderFile) -> str:
    """Identity of every input that can invalidate queued analysis/artifacts."""
    source = order_file.edited_file or order_file.file
    spec = getattr(order_file, "specification", None)
    payload = {
        "file_id": order_file.pk,
        "version": order_file.current_version,
        "file_name": order_file.file.name,
        "file_size": source.size,
        "checksum": order_file.checksum,
        "edited_file": order_file.edited_file.name if order_file.edited_file else "",
        "file_type": order_file.file_type,
        "page_selection": order_file.page_selection,
        "edit_actions": order_file.edit_actions,
        "media_size": getattr(spec, "media_size", "ps_a4"),
        "orientation": getattr(spec, "orientation", "portrait"),
        "borderless": bool(getattr(spec, "borderless", False)),
        "color_mode": getattr(spec, "color_mode", "mono"),
        "media_type": getattr(spec, "media_type", "pt_plainpaper"),
        "print_quality": getattr(spec, "print_quality", "normal"),
        "sides": getattr(spec, "sides", "none"),
        "copies": getattr(spec, "copies", 1),
        "source": getattr(spec, "source", ""),
        "reverse_order": bool(getattr(spec, "reverse_order", False)),
        "collate": bool(getattr(spec, "collate", True)),
    }
    encoded = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def queue_order_processing(order: Order, order_files=None, *, file_ids=None) -> str:
    """Invalidate current artifacts and enqueue fresh work after transaction commit."""
    if not settings.ASYNC_FILE_PROCESSING_ENABLED:
        raise RuntimeError("Asynchronous file processing is disabled.")
    files = list(order.files.all() if order_files is None else order_files)
    if file_ids is not None:
        wanted = {int(pk) for pk in file_ids}
        files = [item for item in files if item.pk in wanted]
    if not files:
        raise ValueError("At least one order file is required for processing.")
    key = uuid.uuid4().hex
    order.processing_key = key
    order.processing_status = "pending"
    order.processing_error_code = ""
    order.processing_completed_at = None
    order.save(update_fields=[
        "processing_key", "processing_status", "processing_error_code", "processing_completed_at",
        "updated_at",
    ])
    for order_file in files:
        order_file.processing_key = key
        order_file.processing_status = "pending"
        order_file.processing_error_code = ""
        order_file.save(update_fields=[
            "processing_key", "processing_status", "processing_error_code",
        ])
    selected_ids = [item.pk for item in files]

    def enqueue() -> None:
        _enqueue(order.pk, key, selected_ids)
        try:
            order.refresh_from_db()
        except Order.DoesNotExist:
            pass

    transaction.on_commit(enqueue)
    return key


def _enqueue(order_id: int, key: str, file_ids: list[int]) -> bool:
    from ..tasks import process_order_task

    try:
        process_order_task.delay(order_id, key, file_ids)
        return True
    except Exception:  # noqa: BLE001 - persist a safe state after the DB commit
        log.exception("Could not enqueue file processing for order %s", order_id)
        # The transaction has already committed. Leaving the order pending would
        # be indistinguishable from healthy queued work, so expose a stable
        # failure that staff can investigate and the customer can understand.
        _mark_failed(order_id, key, file_ids, "processing_unavailable")
        return False


def requeue_stalled_processing(*, stall_seconds: int | None = None) -> dict:
    """Reclaim pending work that never reached a worker.

    Claim each stale order with a conditional update so overlapping beat runs do
    not enqueue the same pending operation twice. Running work relies on Celery's
    late acknowledgement/redelivery instead of being duplicated here.
    """
    seconds = (
        settings.ASYNC_PROCESSING_STALL_SECONDS
        if stall_seconds is None else int(stall_seconds)
    )
    if seconds <= 0:
        raise ValueError("stall_seconds must be positive.")
    cutoff = timezone.now() - timedelta(seconds=seconds)
    stale_ids = list(
        Order.objects.filter(
            processing_status="pending",
            processing_key__gt="",
            updated_at__lt=cutoff,
        ).values_list("pk", flat=True)
    )
    requeued = 0
    for order_id in stale_ids:
        claimed = Order.objects.filter(
            pk=order_id,
            processing_status="pending",
            updated_at__lt=cutoff,
        ).update(updated_at=timezone.now())
        if not claimed:
            continue
        order = Order.objects.filter(pk=order_id).first()
        if order is None:
            continue
        file_ids = list(
            OrderFile.objects.filter(order=order, processing_key=order.processing_key)
            .values_list("pk", flat=True)
        )
        if not file_ids:
            continue
        try:
            if _enqueue(order.pk, order.processing_key, file_ids):
                requeued += 1
        except Exception:  # noqa: BLE001 - continue reclaiming other orders
            log.exception("Could not requeue stalled processing for order %s", order.pk)
    return {"requeued": requeued, "stall_seconds": seconds}


def _read_source(order_file: OrderFile) -> tuple[bytes, str]:
    field = order_file.edited_file or order_file.file
    field.open("rb")
    try:
        content = field.read()
    finally:
        field.close()
    digest = content_hash(content)
    if order_file.checksum and digest != order_file.checksum:
        raise ProcessingError("stale_source", "The source changed while it was being processed.")
    return content, digest


def _compute_file_result(order_file: OrderFile) -> dict:
    content, digest = _read_source(order_file)
    spec = getattr(order_file, "specification", None)
    media_size = getattr(spec, "media_size", "ps_a4") or "ps_a4"
    rendered_content = None
    rendered = False

    if order_file.file_type == OrderFile.FileType.DOCUMENT and not order_file.edited_file:
        if order.catalogue_product_id:
            page_count = page_count_for("document", content, order_file.file_name, media_size)
        else:
            try:
                rendered_content = document_render.render_pdf(
                    order_file.file_name, content, media_size,
                )
            except (PreviewError, document_render.DocumentRenderError, FileEditError) as exc:
                raise ProcessingError("document_render_failed") from exc
            page_count = count_pages("pdf", rendered_content)
            rendered = True
    elif order_file.edited_file:
        # Image edits are stored as JPEG, while PDF/document edits remain PDF.
        page_count = (
            1 if order_file.file_type == OrderFile.FileType.IMAGE
            else count_pages("pdf", content)
        )
    else:
        page_count = page_count_for(order_file.file_type, content, order_file.file_name, media_size)

    if order_file.file_type == OrderFile.FileType.PDF:
        analysis = analyze_pdf(content, source=digest, page_count=page_count)
    elif order_file.file_type == OrderFile.FileType.IMAGE:
        analysis = analyze_image(content, source=digest)
    else:
        analysis = analyze_document_pages(
            page_count, source=content_hash(rendered_content) if rendered_content else digest,
        )

    return {
        "file_id": order_file.pk,
        "signature": processing_signature(order_file),
        "page_count": page_count,
        "analysis": analysis,
        "rendered_content": rendered_content,
        "rendered": rendered,
        "source_content": content,
        "source_digest": digest,
    }


def _mark_started(
    order_id: int,
    key: str,
    file_ids: list[int] | None,
) -> tuple[list[int], int] | None:
    with transaction.atomic():
        order = Order.objects.select_for_update().filter(pk=order_id).first()
        if order is None or order.deleted_at is not None or order.processing_key != key:
            return None
        if order.processing_status not in {"pending", "processing"}:
            return None
        selected = list(file_ids or [])
        if not selected:
            selected = list(
                OrderFile.objects.filter(order=order, processing_key=key)
                .values_list("pk", flat=True)
            )
        if not selected:
            return None
        order.processing_status = "processing"
        order.processing_attempts += 1
        order.processing_completed_at = None
        order.save(update_fields=[
            "processing_status", "processing_attempts", "processing_completed_at", "updated_at",
        ])
        OrderFile.objects.filter(pk__in=selected, order=order).update(
            processing_status="processing", processing_error_code="",
        )
    return selected, order.processing_attempts


def _save_results(order_id: int, key: str, attempt: int, results: list[dict]) -> str:
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order_id)
        if (
            order.deleted_at is not None
            or order.processing_key != key
            or order.processing_status != "processing"
            or order.processing_attempts != attempt
        ):
            return "stale"
        for result in results:
            order_file = OrderFile.objects.select_for_update().get(pk=result["file_id"], order=order)
            if order_file.processing_key != key or processing_signature(order_file) != result["signature"]:
                return "stale"

        for result in results:
            order_file = OrderFile.objects.select_for_update().get(pk=result["file_id"], order=order)
            if result["rendered"]:
                order_file.page_count = result["page_count"]
                order_file.page_selection = []
                order_file.rendered_by_admin = True
                order_file.checksum = content_hash(result["rendered_content"])
                order_file.processing_status = "ready"
                order_file.processing_error_code = ""
                _record_action(order_file, {
                    "action": RENDER_ACTION,
                    "media_size": _prep_params(order_file)["media_size"],
                    "pages": result["page_count"],
                })
                replace_generated_field(
                    order_file, "edited_file", result["rendered_content"],
                    f"{order_file.file_name.rsplit('.', 1)[0]}-rendered.pdf", "edited",
                    update_fields=["edited_file", "page_count", "page_selection", "rendered_by_admin",
                                  "checksum", "processing_status", "processing_error_code", "edit_actions"],
                )
            else:
                order_file.page_count = result["page_count"]

            previous_source = (order_file.color_analysis or {}).get("source")
            order_file.color_analysis = result["analysis"]
            order_file.processing_status = "ready"
            order_file.processing_error_code = ""
            if previous_source not in (None, "", result["analysis"].get("source")):
                order_file.color_page_overrides = {}
            artifact = build_prepared_artifact(
                order_file,
                source_content=result["rendered_content"] or result["source_content"],
            )
            if artifact is not None:
                name, prepared, fingerprint = artifact
                _record_action(order_file, fingerprint)
                replace_generated_field(
                    order_file, "final_file", prepared, name, "final",
                    update_fields=["final_file", "page_count", "color_analysis",
                                  "color_page_overrides", "edit_actions", "processing_status",
                                  "processing_error_code"],
                )
            else:
                order_file.processing_status = "ready"
                order_file.processing_error_code = ""
                order_file.save(update_fields=[
                    "page_count", "color_analysis", "color_page_overrides",
                    "processing_status", "processing_error_code",
                ])

        if order.pricing_locked_at is not None or order.amount_paid > 0:
            recalculate_locked_quote(order)
        else:
            reprice_order(order)
        if order.status == Order.Status.DRAFT and order.promotion_request_id:
            try:
                finalize_order_promotion(order, gross_subtotal=order.gross_subtotal)
                reprice_order(order)
            except PromotionError as exc:
                release_order_promotion(order, reason=exc.detail)
                order.processing_status = "failed"
                order.processing_error_code = exc.code
                order.processing_completed_at = timezone.now()
                order.save(update_fields=[
                    "processing_status", "processing_error_code", "processing_completed_at", "updated_at",
                ])
                log.warning("Promotion failed during order processing: %s", exc.detail)
                return "failed"
        if order.status == Order.Status.DRAFT:
            free_order = order.subtotal == 0
            order = transition_order(
                order,
                Order.Status.PENDING_REVIEW if free_order else Order.Status.AWAITING_PAYMENT,
                note=(
                    "Free promotional order submitted for review"
                    if free_order else "File processing completed; awaiting payment"
                ),
                audit_action="order.processing",
            )
        order.processing_status = "ready"
        order.processing_error_code = ""
        order.processing_completed_at = timezone.now()
        order.save(update_fields=[
            "processing_status", "processing_error_code", "processing_completed_at", "updated_at",
        ])
    return "ready"


def _mark_failed(
    order_id: int,
    key: str,
    file_ids: list[int],
    code: str,
    *,
    expected_attempt: int | None = None,
) -> str:
    with transaction.atomic():
        order = Order.objects.select_for_update().filter(pk=order_id).first()
        if order is None or order.deleted_at is not None or order.processing_key != key:
            return "stale"
        if expected_attempt is None:
            if order.processing_status != "pending":
                return "stale"
        elif (
            order.processing_status != "processing"
            or order.processing_attempts != expected_attempt
        ):
            return "stale"
        order.processing_status = "failed"
        order.processing_error_code = code
        order.processing_completed_at = timezone.now()
        if order.promotion_request_id:
            release_order_promotion(order, reason=f"File processing failed: {code}")
        order.save(update_fields=[
            "processing_status", "processing_error_code", "processing_completed_at", "updated_at",
        ])
        OrderFile.objects.filter(pk__in=file_ids, order=order).update(
            processing_status="failed", processing_error_code=code,
        )
    return "failed"


def process_order(order_id: int, key: str, file_ids: list[int] | None = None) -> dict:
    """Worker entry point. Stale runs exit without writing artifacts or prices."""
    started = _mark_started(order_id, key, file_ids)
    if started is None:
        return {"status": "stale"}
    selected, attempt = started
    try:
        order = Order.objects.get(pk=order_id)
        files = list(OrderFile.objects.filter(pk__in=selected, order=order).select_related("specification"))
        results = [_compute_file_result(order_file) for order_file in files]
        return {"status": _save_results(order_id, key, attempt, results)}
    except Exception as exc:  # noqa: BLE001 - persist a safe code, keep details in logs
        if isinstance(exc, ProcessingError):
            code = exc.code
        elif isinstance(exc, PricingLocked):
            code = exc.code
        else:
            code = "file_processing_failed"
        log.exception("File processing failed for order %s", order_id)
        return {"status": _mark_failed(
            order_id,
            key,
            selected,
            code,
            expected_attempt=attempt,
        )}
