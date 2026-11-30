"""Submit approved orders to the Epson printer and track job progress.

Epson's ``colorMode`` applies to an entire job. Mixed Auto-mode PDFs are
therefore split into contiguous mono/color segments after page selection and
paper fitting have produced ``final_file``. ``sync_print_jobs`` aggregates the
latest submission run and waits for older active jobs before marking an order ready.
"""
from __future__ import annotations

import hashlib
import io
import logging
import random
import uuid
from dataclasses import dataclass
from datetime import timedelta

import requests
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from pypdf import PdfReader, PdfWriter

from apps.activitylog.services import log_activity
from apps.common.metrics import increment_counter
from apps.common.observability import emit_event
from apps.orders.models import Order
from apps.orders.services.lifecycle import transition_order
from apps.orders.services.color_analysis import effective_page_modes
from apps.orders.services.print_prep import prepare_order_for_print
from apps.orders.services.processing import processing_signature

from .epson import EpsonClient, EpsonError
from .models import PrintJob

log = logging.getLogger(__name__)
MAX_JOBS_PER_ORDER = 24


def _print_mode_for(file_type: str) -> str:
    """photo mode for images, document mode for PDFs (PRD §7.1)."""
    return "photo" if file_type == "image" else "document"


def _print_settings(spec, *, color_mode: str, copies: int) -> dict:
    """Map a specification to Epson settings with a concrete job-wide mode."""
    mode = color_mode if color_mode in ("color", "mono") else "color"
    settings = {} if spec is None else {
        "paperSize": spec.media_size,
        "paperType": spec.media_type,
        "borderless": spec.borderless,
        "printQuality": spec.print_quality,
        "paperSource": spec.source,
        "doubleSided": spec.sides,
        "reverseOrder": spec.reverse_order,
        "collate": spec.collate,
    }
    # ``auto`` is an application-only value and must never reach Epson.
    settings["colorMode"] = mode
    settings["copies"] = min(99, max(1, copies))
    return settings


@dataclass(frozen=True)
class _PrintSegment:
    mode: str
    output_pages: tuple[int, ...] = ()
    source_pages: tuple[int, ...] = ()
    segment_index: int = 1
    copy_index: int = 1
    segment_count: int = 1
    copies: int = 1
    whole_file: bool = True
    error: str = ""
    error_code: str = ""


def _printer_error_code(exc: Exception) -> str:
    """Map provider/network failures to bounded, non-sensitive error codes."""
    if isinstance(exc, requests.RequestException):
        return "printer_unavailable"
    if isinstance(exc, EpsonError):
        code = exc.code
        if code:
            return code[:64]
        if exc.status_code == 403:
            return "printer_forbidden"
        if exc.status_code == 404:
            return "printer_job_not_found"
        if exc.status_code == 429:
            return "printer_rate_limited"
        if exc.status_code is not None and exc.status_code >= 500:
            return "printer_unavailable"
    return "printer_submission_failed"


def _is_transient_printer_error(exc: Exception) -> bool:
    if isinstance(exc, (requests.Timeout, requests.ConnectionError)):
        return True
    if isinstance(exc, EpsonError):
        if exc.code in {"printer_lock_timeout", "job_not_found"}:
            return True
        return exc.status_code in {408, 425, 429} or (
            exc.status_code is not None and exc.status_code >= 500
        )
    return False


def _safe_printer_error(code: str) -> str:
    if code == "printer_unavailable":
        return "The printer is temporarily unreachable. Check its connection and retry."
    if code in {"stale_artifact", "artifact_missing", "file_not_printable"}:
        return "The print file changed or is unavailable. Review it before retrying."
    if code in {"invalid_print_data", "print_preparation_failed"}:
        return "The printer could not accept this file. Check its format and retry."
    if code in {"printer_forbidden", "printer_auth_failed"}:
        return "The printer rejected this request. Check the Epson connection settings."
    if code == "create_outcome_unknown":
        return (
            "The printer did not confirm whether this job was created. "
            "Review the printer queue before resubmitting."
        )
    if code == "printing_unavailable":
        return "The print queue is temporarily unavailable. The job remains queued for retry."
    return "The printer could not accept this job. Check its status and retry."


def _retry_delay(attempt_count: int) -> timedelta:
    base = max(1, int(settings.EPSON_RETRY_BASE_SECONDS))
    ceiling = max(base, int(settings.EPSON_RETRY_MAX_SECONDS))
    exponential = min(ceiling, base * (2 ** max(0, attempt_count - 1)))
    return timedelta(seconds=exponential + random.uniform(0, max(1, exponential * 0.25)))


def _page_segments(
    page_modes: list[tuple[int, str]], *, duplex: bool,
) -> list[tuple[str, tuple[int, ...], tuple[int, ...]]]:
    """Group prepared output pages into contiguous job-wide color modes.

    Output-page positions are 1-based in ``final_file``; source pages are the
    customer's original page numbers. Duplex jobs are grouped by physical sheet
    so a segment never ends halfway through a sheet.
    """
    entries = [
        (position, source_page, mode)
        for position, (source_page, mode) in enumerate(page_modes, start=1)
    ]
    if duplex:
        units = []
        for offset in range(0, len(entries), 2):
            sheet = entries[offset:offset + 2]
            mode = "color" if any(entry[2] == "color" for entry in sheet) else "mono"
            units.append((mode, sheet))
    else:
        units = [(entry[2], [entry]) for entry in entries]

    groups = []
    current_mode = None
    current = []
    for mode, unit in units:
        if current and mode != current_mode:
            groups.append((current_mode, current))
            current = []
        current_mode = mode
        current.extend(unit)
    if current:
        groups.append((current_mode, current))

    return [
        (mode, tuple(entry[0] for entry in group), tuple(entry[1] for entry in group))
        for mode, group in groups
    ]


def _read_print_file(order_file) -> bytes:
    field = order_file.print_file
    field.open("rb")
    try:
        return field.read()
    finally:
        field.close()


def _extract_pdf_pages(content: bytes, pages: tuple[int, ...]) -> bytes:
    reader = PdfReader(io.BytesIO(content))
    writer = PdfWriter()
    for page in pages:
        writer.add_page(reader.pages[page - 1])
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def _segment_payload(
    order_file, segment: _PrintSegment, prepared_content: bytes,
) -> tuple[bytes, str]:
    upload_name = order_file.print_file_name
    content = prepared_content
    if not segment.whole_file:
        content = _extract_pdf_pages(prepared_content, segment.output_pages)
        stem = upload_name.rsplit(".", 1)[0]
        upload_name = f"{stem}-segment-{segment.segment_index}-copy-{segment.copy_index}.pdf"
    return content, upload_name


def _load_job_payload(job: PrintJob) -> tuple[bytes, str]:
    """Re-read and verify the exact artifact snapshot before any remote call."""
    order_file = job.order_file
    if order_file is None or not order_file.print_ready:
        raise EpsonError("Print artifact is no longer available.", code="artifact_missing")
    if not job.artifact_signature or processing_signature(order_file) != job.artifact_signature:
        raise EpsonError("Print artifact is stale.", code="stale_artifact")
    content = _read_print_file(order_file)
    if job.output_pages_snapshot:
        content = _extract_pdf_pages(content, tuple(job.output_pages_snapshot))
        stem = order_file.print_file_name.rsplit(".", 1)[0]
        upload_name = (
            f"{stem}-segment-{job.segment_index}-copy-{job.copy_index}.pdf"
        )
    else:
        upload_name = order_file.print_file_name
    checksum = hashlib.sha256(content).hexdigest()
    if not job.artifact_checksum or checksum != job.artifact_checksum:
        raise EpsonError("Print artifact checksum changed.", code="stale_artifact")
    return content, upload_name


def _whole_file_segment(
    order_file, mode: str, *, error: str = "", error_code: str = "",
) -> _PrintSegment:
    spec = getattr(order_file, "specification", None)
    copies = min(99, max(1, getattr(spec, "copies", 1) or 1))
    return _PrintSegment(
        mode=mode if mode in ("color", "mono") else "color",
        source_pages=tuple(order_file.selected_pages),
        copies=copies,
        error=error,
        error_code=error_code,
    )


def _file_segments(order_file) -> list[_PrintSegment]:
    """Build Epson job descriptors for one prepared order file."""
    spec = getattr(order_file, "specification", None)
    if not order_file.print_ready:
        return [_whole_file_segment(order_file, "mono", error=(
            "This document cannot be sent to the printer. Convert it to PDF and "
            "replace the file before releasing the order."
        ), error_code="file_not_printable")]

    requested = getattr(spec, "color_mode", "mono") or "mono"
    if requested != "auto":
        # Explicit mono/color keeps the original one-job-per-file behaviour,
        # including Epson's native multi-copy handling.
        return [_whole_file_segment(
            order_file, requested if requested in ("color", "mono") else "mono",
        )]

    try:
        page_modes = effective_page_modes(order_file, spec)
        if not page_modes:
            page_modes = [(1, "color")]
        if order_file.file_type in (order_file.FileType.PDF, order_file.FileType.DOCUMENT):
            prepared_pages = len(PdfReader(io.BytesIO(_read_print_file(order_file))).pages)
            if prepared_pages != len(page_modes):
                raise ValueError(
                    f"Prepared PDF has {prepared_pages} pages but page-mode analysis "
                    f"expects {len(page_modes)}; refusing to print the wrong page split."
                )
        if len({mode for _, mode in page_modes}) == 1:
            return [_whole_file_segment(order_file, page_modes[0][1])]

        logical = _page_segments(
            page_modes, duplex=(getattr(spec, "sides", "none") != "none"),
        )
        copies = min(99, max(1, getattr(spec, "copies", 1) or 1))
        segment_count = len(logical)
        indexed = list(enumerate(logical, start=1))
        ordered = list(reversed(indexed)) if getattr(spec, "reverse_order", False) else indexed
        descriptors = []
        # Collated output completes one whole document before the next copy.
        # Uncollated output keeps all copies of a segment together instead.
        if getattr(spec, "collate", True):
            triples = (
                (copy, position, segment)
                for copy in range(1, copies + 1)
                for position, segment in ordered
            )
        else:
            triples = (
                (copy, position, segment)
                for position, segment in ordered
                for copy in range(1, copies + 1)
            )
        for copy_index, position, (mode, output_pages, source_pages) in triples:
            # ``position`` is the segment's logical document index, independent
            # of reversed submission order.
            descriptors.append(_PrintSegment(
                mode=mode,
                output_pages=output_pages,
                source_pages=source_pages,
                segment_index=position,
                copy_index=copy_index,
                segment_count=segment_count,
                copies=1,
                whole_file=False,
            ))
        return descriptors
    except Exception as exc:  # noqa: BLE001 - record a failed job, never a 500
        log.warning("Could not segment '%s' of order %s: %s",
                    order_file.file_name, order_file.order.tracking_id, exc, exc_info=True)
        return [_whole_file_segment(order_file, "color", error=(
            "The print file could not be prepared safely. Replace the source file "
            "and try again."
        ), error_code="print_preparation_failed")]


def _refresh_jobs(jobs: list[PrintJob]) -> None:
    for job in jobs:
        job.refresh_from_db()


def _dispatch_print_jobs(jobs: list[PrintJob]) -> None:
    """Run inline only in eager tests; production enqueues strictly after commit."""
    pending = [
        job for job in jobs
        if job.status == PrintJob.JobStatus.CREATED and job.stage == PrintJob.Stage.CREATED
    ]
    if settings.CELERY_TASK_ALWAYS_EAGER:
        for job in pending:
            process_print_job(job.pk, aggregate=False)
        _refresh_jobs(jobs)
        return
    for job in pending:
        transaction.on_commit(lambda job_id=job.pk: _enqueue_process_job(job_id))


def _log_print_submission(
    order: Order, jobs: list[PrintJob], run_id, *, reprint: bool, actor, request_id: str,
    retained_job_ids=None,
) -> None:
    executed = sum(job.status == PrintJob.JobStatus.EXECUTED for job in jobs)
    failed = sum(job.status == PrintJob.JobStatus.FAILED for job in jobs)
    queued = sum(
        job.status == PrintJob.JobStatus.CREATED and job.stage == PrintJob.Stage.CREATED
        for job in jobs
    )
    if not jobs:
        outcome = "failure"
        detail = "No Epson print jobs could be created."
    elif failed == len(jobs):
        outcome = "failure"
        detail = f"All {failed} Epson print job(s) failed to submit."
    elif failed:
        outcome = "partial_failure"
        detail = f"Submitted {executed} Epson print job(s); {failed} failed; {queued} queued."
    elif queued:
        outcome = "success"
        detail = f"Queued {queued} Epson print job(s)."
    else:
        outcome = "success"
        detail = f"Submitted {executed} Epson print job(s)."
    changes = {
        "before": {"print_jobs_created": 0},
        "after": {"print_jobs_created": len(jobs), "failed": failed},
        "run_id": str(run_id),
        "reprint": reprint,
        "attempted": len(jobs),
        "executed": executed,
        "queued": queued,
        "failed": failed,
        "job_ids": [job.pk for job in jobs],
    }
    if retained_job_ids is not None:
        changes["retained_job_ids"] = list(retained_job_ids)
    log_activity(
        actor,
        "order.printer_submit",
        object_type="order",
        object_repr=order.tracking_id,
        object_id=order.pk,
        detail=detail,
        changes=changes,
        outcome=outcome,
        request_id=request_id,
    )
    emit_event(
        "printer.submitted",
        level=logging.WARNING if outcome != "success" else logging.INFO,
        order_id=order.pk,
        run_id=str(run_id),
        reprint=reprint,
        outcome=outcome,
        attempted=len(jobs),
        executed=executed,
        queued=queued,
        failed=failed,
        actor_id=getattr(actor, "pk", None) if getattr(actor, "is_authenticated", False) else None,
        audit_request_id=request_id[:64] or None,
    )


def submit_order_to_printer(
    order: Order, reprint: bool = False, order_files=None, *, actor=None, request_id: str = "",
) -> list[PrintJob]:
    """Snapshot printable segments and durably queue their Epson workflow.

    Explicit mono/color files remain one job each. Mixed Auto-mode PDFs become
    one job per segment/copy because Epson cannot vary ``colorMode`` by page.
    No Epson network call is made here in production; Celery performs create,
    upload, execute, cancel, and polling against the persisted stage machine.
    """
    files = list(order.files.all() if order_files is None else order_files)
    prepare_order_for_print(order, order_files=files)
    printer_name = (
        _safe_printer_name(EpsonClient())
        if settings.CELERY_TASK_ALWAYS_EAGER
        else (settings.EPSON_PRINTER_NAME or "Epson Printer")
    )
    run_id = uuid.uuid4()
    pending = []
    remaining = MAX_JOBS_PER_ORDER

    for order_file in files:
        spec = getattr(order_file, "specification", None)
        segments = _file_segments(order_file)
        submissions = sum(not segment.error for segment in segments)
        if submissions > remaining:
            log.warning(
                "Order %s exceeded %s Epson jobs; refusing to reprice '%s'",
                order.tracking_id, MAX_JOBS_PER_ORDER, order_file.file_name,
            )
            segments = [_whole_file_segment(order_file, "color", error=(
                f"Order reached the {MAX_JOBS_PER_ORDER}-job Epson submission limit. "
                "Reduce copies or split the order before reprinting."
            ), error_code="job_limit_exceeded")]
            submissions = 0
        remaining -= submissions

        prepared_content = _read_print_file(order_file) if submissions else None
        signature = processing_signature(order_file)
        for segment in segments:
            settings_snapshot = _print_settings(
                spec, color_mode=segment.mode, copies=segment.copies,
            )
            checksum = ""
            if not segment.error:
                content, _ = _segment_payload(order_file, segment, prepared_content)
                if not content:
                    raise EpsonError("Print artifact is empty.", code="artifact_missing")
                checksum = hashlib.sha256(content).hexdigest()
            pending.append((
                order_file, segment, settings_snapshot, signature, checksum,
            ))

    jobs = []
    with transaction.atomic():
        for order_file, segment, settings_snapshot, signature, checksum in pending:
            job = PrintJob.objects.create(
                order=order,
                order_file=order_file,
                printer_name=printer_name,
                print_mode=_print_mode_for(order_file.file_type),
                print_settings_snapshot=settings_snapshot,
                pages_snapshot=list(segment.source_pages),
                output_pages_snapshot=list(segment.output_pages),
                artifact_signature=signature,
                artifact_checksum=checksum,
                run_id=run_id,
                segment_index=segment.segment_index,
                copy_index=segment.copy_index,
                segment_count=segment.segment_count,
                is_reprint=reprint,
                status=PrintJob.JobStatus.CREATED,
                stage=PrintJob.Stage.CREATED,
            )
            if segment.error:
                job.status = PrintJob.JobStatus.FAILED
                job.stage = PrintJob.Stage.FAILED
                job.error_message = segment.error
                job.last_error_code = segment.error_code or "print_preparation_failed"
                job.save(update_fields=[
                    "status", "stage", "error_message", "last_error_code", "updated_at",
                ])
                increment_counter("printservice_epson_failures_total")
                emit_event(
                    "printer.job_failed",
                    level=logging.WARNING,
                    job_id=job.pk,
                    order_id=order.pk,
                    status=job.status,
                    stage=job.stage,
                    error_code=job.last_error_code,
                )
            jobs.append(job)

    _dispatch_print_jobs(jobs)
    _log_print_submission(
        order, jobs, run_id, reprint=reprint, actor=actor, request_id=request_id,
    )
    return jobs


def resubmit_print_jobs(
    order: Order, selected_jobs, *, actor=None, request_id: str = "",
) -> list[PrintJob]:
    """Clone only selected failed/canceled segments, retaining every prior row."""
    selected_jobs = list({job.pk: job for job in selected_jobs}.values())
    selected_ids = [job.pk for job in selected_jobs]
    if not selected_ids:
        raise ValueError("At least one failed print job is required.")
    run_id = uuid.uuid4()
    jobs = []
    with transaction.atomic():
        locked = list(PrintJob.objects.select_for_update().select_related("order_file").filter(
            pk__in=selected_ids, order=order,
        ))
        if {job.pk for job in locked} != set(selected_ids):
            raise ValueError("Selected print jobs do not belong to this order.")
        for source in locked:
            if source.status not in {PrintJob.JobStatus.FAILED, PrintJob.JobStatus.CANCELED}:
                raise ValueError("Only failed or canceled print jobs can be resubmitted.")
            try:
                _load_job_payload(source)
            except EpsonError as exc:
                raise ValueError(
                    "Selected print jobs no longer have retryable print files."
                ) from exc
        for source in locked:
            jobs.append(PrintJob.objects.create(
                order=order,
                order_file=source.order_file,
                printer_name=source.printer_name,
                print_mode=source.print_mode,
                print_settings_snapshot=source.print_settings_snapshot,
                pages_snapshot=source.pages_snapshot,
                output_pages_snapshot=source.output_pages_snapshot,
                artifact_signature=source.artifact_signature,
                artifact_checksum=source.artifact_checksum,
                run_id=run_id,
                segment_index=source.segment_index,
                copy_index=source.copy_index,
                segment_count=source.segment_count,
                is_reprint=True,
                status=PrintJob.JobStatus.CREATED,
                stage=PrintJob.Stage.CREATED,
            ))
    _dispatch_print_jobs(jobs)
    _log_print_submission(
        order, jobs, run_id, reprint=True, actor=actor, request_id=request_id,
        retained_job_ids=selected_ids,
    )
    return jobs


def printable_files(order: Order):
    """Files that can actually be sent to the printer right now."""
    return [order_file for order_file in order.files.all() if order_file.print_ready]


def unprintable_files(order: Order):
    """Files blocking release, including any unfinished order processing."""
    files = list(order.files.all())
    if order.deleted_at is not None or order.processing_status != "ready":
        return files
    return [order_file for order_file in files if not order_file.print_ready]


def _safe_printer_name(client: EpsonClient) -> str:
    try:
        info = client.get_device_info()
        return info.get("productName") or "Epson Printer"
    except Exception:  # noqa: BLE001 - the name is only a fallback label
        log.warning("Could not read Epson device info; using fallback printer name", exc_info=True)
        return "Epson Printer"


ACTIVE_JOB_STATUSES = (
    PrintJob.JobStatus.CREATED, PrintJob.JobStatus.SUBMITTED,
    PrintJob.JobStatus.EXECUTED, PrintJob.JobStatus.PRINTING,
)

# Jobs in these states will never change again, so there is nothing to poll.
# CANCELED matters most: without it a job the printer dropped would be picked
# up by the next sync and resurrected as "printing".
TERMINAL_JOB_STATUSES = (
    PrintJob.JobStatus.COMPLETED, PrintJob.JobStatus.FAILED, PrintJob.JobStatus.CANCELED,
)


def _current_run_jobs(order: Order) -> list[PrintJob]:
    latest = order.print_jobs.order_by("-created_at", "-pk").first()
    if latest is None:
        return []
    return list(order.print_jobs.filter(run_id=latest.run_id))


def _aggregate_order_status(order: Order) -> None:
    """Derive order status from every job in the latest submission run."""
    jobs = _current_run_jobs(order)
    if not jobs:
        return
    statuses = [job.status for job in jobs]
    active = any(status in ACTIVE_JOB_STATUSES for status in statuses)
    problem = next(
        (job for job in jobs if job.status in (PrintJob.JobStatus.ON_HOLD, PrintJob.JobStatus.FAILED)),
        None,
    )
    if problem is not None:
        new_status = Order.Status.ON_HOLD
        note = f"Print job needs attention: {problem.error_message or problem.get_status_display()}"
    elif any(status == PrintJob.JobStatus.CANCELED for status in statuses) and not active:
        new_status = Order.Status.PRINT_CANCELLED
        note = (
            "The printer cancelled one or more jobs in the current print run. "
            "Reprint the affected file from the admin page."
        )
    elif all(status == PrintJob.JobStatus.COMPLETED for status in statuses):
        # A reprint can be submitted while an older physical job is still
        # running. The latest run controls failures/cancellations, but readiness
        # must wait until every active Epson job has actually finished.
        older_active = order.print_jobs.exclude(run_id=jobs[0].run_id).filter(
            status__in=ACTIVE_JOB_STATUSES,
        ).exists()
        if older_active:
            new_status = Order.Status.PRINTING
            note = "The current print run completed; waiting for an earlier Epson job to finish."
        else:
            new_status = Order.Status.PRINTED_READY
            note = "All Epson jobs in the current print run completed."
    elif any(status == PrintJob.JobStatus.PRINTING for status in statuses):
        new_status = Order.Status.PRINTING
        note = "The current Epson print run is in progress."
    else:
        new_status = Order.Status.APPROVED_QUEUED
        note = "The current Epson print run is queued."

    # Orders the admin or customer already decided on are never overridden
    # by a printer poll. A reprint explicitly moves the order back into the
    # queue, so it is not blocked by the previous run's terminal status.
    if order.status in (
        Order.Status.PENDING_REVIEW, Order.Status.REJECTED, Order.Status.CANCELLED,
        Order.Status.COMPLETED, Order.Status.REVISION_REQUESTED,
        Order.Status.PRINT_CANCELLED,
    ):
        return
    if order.status != new_status:
        transitioned = transition_order(order, new_status, note=note, audit_action="order.print_status")
        # transition_order() returns a separately locked instance. Keep direct
        # callers' instance consistent with the persisted lifecycle state.
        order.status = transitioned.status
        order.approved_at = transitioned.approved_at
        order.completed_at = transitioned.completed_at
        order.pricing_locked_at = transitioned.pricing_locked_at
        order.updated_at = transitioned.updated_at


class _LeaseLost(Exception):
    """Another worker claimed or canceled the job while a provider call ran."""


class _CancellationRequested(Exception):
    """Stop before release/upload and hand the remote job to cancellation."""


def _lease_seconds() -> int:
    return max(
        60,
        int(settings.EPSON_JOB_LEASE_SECONDS),
        int(settings.CELERY_TASK_TIME_LIMIT) + 60,
    )


def _save_job(job: PrintJob, *fields: str) -> None:
    """Save claimed work only while this worker still owns the lease."""
    now = timezone.now()
    values = {field: getattr(job, field) for field in fields}
    values["updated_at"] = now
    if job.lease_token is None:
        job.save(update_fields=[*fields, "updated_at"])
        job.updated_at = now
        return
    updated = PrintJob.objects.filter(
        pk=job.pk, lease_token=job.lease_token, lease_expires_at__gt=now,
    ).update(**values)
    if not updated:
        raise _LeaseLost
    job.updated_at = now


def _clear_lease(job: PrintJob, *fields: str) -> None:
    """Release only our lease, never a newer worker's lease."""
    now = timezone.now()
    token = job.lease_token
    job.lease_expires_at = None
    job.lease_token = None
    values = {field: getattr(job, field) for field in fields}
    values.update({"lease_expires_at": None, "lease_token": None, "updated_at": now})
    if token is None:
        job.save(update_fields=[*values])
    else:
        updated = PrintJob.objects.filter(pk=job.pk, lease_token=token).update(**values)
        if not updated:
            raise _LeaseLost
    job.updated_at = now


def _release_lease(job: PrintJob) -> None:
    if job.lease_token is None:
        return
    PrintJob.objects.filter(pk=job.pk, lease_token=job.lease_token).update(
        lease_expires_at=None, lease_token=None, updated_at=timezone.now(),
    )


def _refresh_leased_job(job: PrintJob) -> None:
    """Refresh cancellation intent without abandoning the provider operation."""
    now = timezone.now()
    with transaction.atomic():
        current = PrintJob.objects.select_for_update().filter(
            pk=job.pk, lease_token=job.lease_token, lease_expires_at__gt=now,
        ).first()
        if current is None:
            raise _LeaseLost
        job.cancel_requested = current.cancel_requested
        job.epson_job_id = current.epson_job_id
        job.upload_uri = current.upload_uri
        if not job.cancel_requested and Order.objects.filter(
            pk=job.order_id, status__in={Order.Status.CANCELLED, Order.Status.REJECTED},
        ).exists():
            job.cancel_requested = True
            _save_job(job, "cancel_requested")


def _ensure_not_cancelled(job: PrintJob) -> None:
    _refresh_leased_job(job)
    if job.cancel_requested:
        raise _CancellationRequested


def _emit_job_event(event: str, job: PrintJob, *, level: int = logging.INFO, **fields) -> None:
    emit_event(event, level=level, job_id=job.pk, order_id=job.order_id, **fields)


def _fail_job(
    job: PrintJob, code: str, *, status=None, message: str = "", extra_fields=(),
) -> None:
    job.status = status or PrintJob.JobStatus.FAILED
    job.stage = PrintJob.Stage.FAILED
    job.last_error_code = code[:64]
    job.error_message = message or _safe_printer_error(code)
    job.next_retry_at = None
    fields = ("status", "stage", "last_error_code", "error_message", "next_retry_at")
    _clear_lease(job, *fields, *extra_fields)
    increment_counter("printservice_epson_failures_total")
    _emit_job_event(
        "printer.job_failed",
        job,
        level=logging.WARNING,
        status=job.status,
        stage=job.stage,
        error_code=job.last_error_code,
    )


def _retry_job(
    job: PrintJob, exc: Exception, *, stage=None,
    exhausted_status=PrintJob.JobStatus.FAILED,
) -> dict:
    code = _printer_error_code(exc)
    max_attempts = max(1, int(settings.EPSON_MAX_STAGE_ATTEMPTS))
    if job.attempt_count >= max_attempts:
        _fail_job(job, code, status=exhausted_status)
        return {"failed": True}
    retry_at = timezone.now() + _retry_delay(job.attempt_count)
    job.last_error_code = code
    job.error_message = _safe_printer_error(code)
    job.next_retry_at = retry_at
    if stage is not None:
        job.stage = stage
    _clear_lease(job, "stage", "last_error_code", "error_message", "next_retry_at")
    log.warning("Epson stage %s will retry for print job %s: %s", job.stage, job.pk, code)
    increment_counter("printservice_epson_failures_total")
    _emit_job_event(
        "printer.job_retry_scheduled",
        job,
        level=logging.WARNING,
        stage=job.stage,
        error_code=code,
        attempt=job.attempt_count,
        retry_at=retry_at,
    )
    return {"retry_at": retry_at}


def _claim_job(job_id: int) -> PrintJob | None:
    """Claim unleased work and convert ambiguous crashed stages to safe recovery."""
    now = timezone.now()
    with transaction.atomic():
        job = PrintJob.objects.select_for_update().filter(pk=job_id).first()
        if job is None or job.status in {
            PrintJob.JobStatus.COMPLETED, PrintJob.JobStatus.FAILED,
            PrintJob.JobStatus.CANCELED,
        }:
            return None
        if job.lease_expires_at is not None and job.lease_expires_at > now:
            return None
        if job.next_retry_at is not None and job.next_retry_at > now:
            return None
        if (
            job.stage == PrintJob.Stage.CREATING
            and job.attempt_count > 0
            and not job.epson_job_id
        ):
            # Epson create has no idempotency key. Never issue a second create
            # after an unconfirmed response; cancellation must fail safe instead.
            if not _order_requests_cancel(job):
                _fail_job(job, "create_outcome_unknown", message=(
                    "The printer did not confirm whether this job was created. "
                    "Review the printer queue before resubmitting."
                ))
                return None
        if job.stage == PrintJob.Stage.EXECUTING and job.attempt_count > 0:
            # Execute may have succeeded before the worker disappeared. Poll the
            # saved remote ID instead of ever releasing the same job twice.
            job.stage = PrintJob.Stage.RECONCILING
            job.attempt_count = 0
        job.lease_expires_at = now + timedelta(seconds=_lease_seconds())
        job.lease_token = uuid.uuid4()
        job.save(update_fields=[
            "stage", "attempt_count", "lease_expires_at", "lease_token", "updated_at",
        ])
        return job


def _order_requests_cancel(job: PrintJob) -> bool:
    if job.cancel_requested:
        return True
    return Order.objects.filter(
        pk=job.order_id, status__in={Order.Status.CANCELLED, Order.Status.REJECTED},
    ).exists()


def _aggregate_job_order(job_id: int) -> None:
    order_id = PrintJob.objects.filter(pk=job_id).values_list("order_id", flat=True).first()
    if order_id is None:
        return
    order = Order.objects.filter(pk=order_id).first()
    if order is not None:
        _aggregate_order_status(order)


def _create_remote_job(job: PrintJob, client: EpsonClient) -> None:
    _ensure_not_cancelled(job)
    job.stage = PrintJob.Stage.CREATING
    job.attempt_count += 1
    job.last_error_code = ""
    job.error_message = ""
    _save_job(job, "stage", "attempt_count", "last_error_code", "error_message")
    result = client.create_job(
        job_name=(
            f"{job.order.tracking_id}-{job.order_file_id}-{job.idempotency_key[:8]}"
            f"-s{job.segment_index}c{job.copy_index}"
        ),
        print_mode=job.print_mode,
        print_settings=job.print_settings_snapshot,
    )
    if not result.job_id or not result.upload_uri:
        raise EpsonError("Printer create response was incomplete.", code="invalid_printer_response")
    with transaction.atomic():
        current = PrintJob.objects.select_for_update().filter(pk=job.pk).first()
        if current is None:
            raise _LeaseLost
        # Persist the remote identity in its own short transaction immediately,
        # before upload or execute can fail or the worker can be restarted. This
        # write is intentionally unconditional: a create that was in flight when
        # cancellation arrived must still leave a remote ID we can cancel.
        current.epson_job_id = result.job_id
        current.upload_uri = result.upload_uri
        current.status = PrintJob.JobStatus.SUBMITTED
        current.attempt_count = 0
        current.last_error_code = ""
        current.error_message = ""
        if current.cancel_requested or current.order.status in {
            Order.Status.CANCELLED, Order.Status.REJECTED,
        }:
            current.cancel_requested = True
            current.stage = PrintJob.Stage.CANCELING
            current.next_retry_at = timezone.now()
        else:
            current.stage = PrintJob.Stage.UPLOADING
            current.next_retry_at = None
        current.save(update_fields=[
            "epson_job_id", "upload_uri", "status", "attempt_count",
            "next_retry_at", "last_error_code", "error_message", "cancel_requested",
            "stage", "updated_at",
        ])
        job.epson_job_id = current.epson_job_id
        job.upload_uri = current.upload_uri
        job.status = current.status
        job.stage = current.stage
        job.cancel_requested = current.cancel_requested
        job.attempt_count = 0
        job.next_retry_at = current.next_retry_at
        job.lease_token = current.lease_token
        job.lease_expires_at = current.lease_expires_at
    _emit_job_event("printer.job_created", job, stage=job.stage, status=job.status)


def _upload_remote_job(job: PrintJob, client: EpsonClient) -> None:
    if not job.epson_job_id or not job.upload_uri:
        raise EpsonError("Remote printer job identity is missing.", code="remote_job_missing")
    content, upload_name = _load_job_payload(job)
    _ensure_not_cancelled(job)
    job.stage = PrintJob.Stage.UPLOADING
    job.attempt_count += 1
    _save_job(job, "stage", "attempt_count")
    client.upload_file(job.upload_uri, upload_name, content)
    _ensure_not_cancelled(job)
    job.stage = PrintJob.Stage.UPLOADED
    job.status = PrintJob.JobStatus.SUBMITTED
    job.attempt_count = 0
    job.next_retry_at = None
    job.last_error_code = ""
    job.error_message = ""
    _save_job(
        job, "stage", "status", "attempt_count", "next_retry_at",
        "last_error_code", "error_message",
    )
    _emit_job_event("printer.job_uploaded", job, stage=job.stage, status=job.status)


def _execute_remote_job(job: PrintJob, client: EpsonClient) -> None:
    if not job.epson_job_id:
        raise EpsonError("Remote printer job identity is missing.", code="remote_job_missing")
    _ensure_not_cancelled(job)
    job.stage = PrintJob.Stage.EXECUTING
    job.attempt_count += 1
    _save_job(job, "stage", "attempt_count")
    client.execute_job(job.epson_job_id)
    _ensure_not_cancelled(job)
    now = timezone.now()
    job.status = PrintJob.JobStatus.EXECUTED
    job.stage = PrintJob.Stage.EXECUTED
    job.submitted_at = now
    job.remote_status_at = now
    job.attempt_count = 0
    job.next_retry_at = None
    job.last_error_code = ""
    job.error_message = ""
    _save_job(
        job, "status", "stage", "submitted_at", "remote_status_at",
        "attempt_count", "next_retry_at", "last_error_code", "error_message",
    )
    _emit_job_event("printer.job_executed", job, stage=job.stage, status=job.status)


def _poll_claimed_job(
    job: PrintJob, client: EpsonClient, *, allow_cancel_requested: bool = False,
) -> dict:
    if allow_cancel_requested:
        _refresh_leased_job(job)
    else:
        _ensure_not_cancelled(job)
    upload_was_confirmed = job.stage in {
        PrintJob.Stage.UPLOADED, PrintJob.Stage.EXECUTING,
        PrintJob.Stage.EXECUTED, PrintJob.Stage.POLLING,
        PrintJob.Stage.RECONCILING,
    }
    job.stage = (
        PrintJob.Stage.RECONCILING
        if job.stage == PrintJob.Stage.RECONCILING
        else PrintJob.Stage.POLLING
    )
    job.attempt_count += 1
    _save_job(job, "stage", "attempt_count")
    remote = client.get_job_status(job.epson_job_id)
    if allow_cancel_requested:
        _refresh_leased_job(job)
    else:
        _ensure_not_cancelled(job)
    now = timezone.now()
    job.epson_status = remote.status
    job.remote_status_at = now
    job.pages_printed = remote.total_pages or job.pages_printed
    if remote.status == "created" and not job.cancel_requested:
        # A reconciled execute definitively did not reach the printer queue.
        job.status = PrintJob.JobStatus.SUBMITTED
        job.stage = (
            PrintJob.Stage.UPLOADED if upload_was_confirmed else PrintJob.Stage.UPLOADING
        )
        job.attempt_count = 0
        job.next_retry_at = None
        _clear_lease(
            job, "status", "stage", "epson_status", "remote_status_at",
            "pages_printed", "attempt_count", "next_retry_at",
        )
        return {"process_at": now}
    if remote.status == "completed":
        job.status = PrintJob.JobStatus.COMPLETED
        job.stage = PrintJob.Stage.COMPLETED
        job.completed_at = now
        job.attempt_count = 0
        job.next_retry_at = None
        job.last_error_code = ""
        job.error_message = ""
        _clear_lease(
            job, "status", "stage", "epson_status", "remote_status_at",
            "pages_printed", "completed_at", "attempt_count", "next_retry_at",
            "last_error_code", "error_message",
        )
        _emit_job_event("printer.job_completed", job, status=job.status, stage=job.stage)
        return {}
    if remote.status in {"canceled", "expired"}:
        job.status = PrintJob.JobStatus.CANCELED
        job.stage = PrintJob.Stage.CANCELED
        job.completed_at = now
        job.attempt_count = 0
        job.next_retry_at = None
        job.last_error_code = (
            "cancelled_by_shop" if job.cancel_requested else "printer_cancelled"
        )
        job.error_message = (
            "This print job was canceled."
            if job.cancel_requested
            else "The printer canceled this job before it finished. Reprint it from the admin order page."
        )
        _clear_lease(
            job, "status", "stage", "epson_status", "remote_status_at",
            "pages_printed", "completed_at", "attempt_count", "next_retry_at",
            "last_error_code", "error_message",
        )
        _emit_job_event(
            "printer.job_canceled",
            job,
            level=logging.INFO if job.cancel_requested else logging.WARNING,
            status=job.status,
            stage=job.stage,
            error_code=job.last_error_code,
        )
        return {}
    if remote.status in {
        "media_empty", "media_jam", "marker_supply_empty", "stopped_other", "error_occurred",
    }:
        _fail_job(
            job, "printer_reported_error", status=PrintJob.JobStatus.ON_HOLD,
            message="The printer reported a problem and needs attention.",
            extra_fields=("epson_status", "remote_status_at"),
        )
        return {}
    if remote.status in {"pending", "processing", "preparing", "reserved"}:
        job.status = PrintJob.JobStatus.PRINTING
        job.stage = PrintJob.Stage.POLLING
        job.attempt_count = 0
        job.next_retry_at = None
        job.last_error_code = ""
        job.error_message = ""
        poll_at = now + timedelta(seconds=max(1, int(settings.EPSON_POLL_INTERVAL_SECONDS)))
        _clear_lease(
            job, "status", "stage", "epson_status", "remote_status_at",
            "pages_printed", "attempt_count", "next_retry_at",
            "last_error_code", "error_message",
        )
        return {"poll_at": poll_at}
    job.epson_status = "unknown"
    job.stage = PrintJob.Stage.RECONCILING
    job.attempt_count = 0
    _clear_lease(job, "epson_status", "stage", "remote_status_at", "attempt_count")
    return {
        "poll_at": now + timedelta(seconds=max(1, int(settings.EPSON_POLL_INTERVAL_SECONDS))),
    }


def _cancel_claimed_job(job: PrintJob, client: EpsonClient) -> dict:
    _refresh_leased_job(job)
    job.cancel_requested = True
    if not job.epson_job_id:
        if job.stage == PrintJob.Stage.CREATING and job.attempt_count > 0:
            # The create response was lost, so no remote ID is available to
            # cancel. Never claim success or issue another create automatically.
            _fail_job(job, "create_outcome_unknown", status=PrintJob.JobStatus.ON_HOLD)
            return {}
        job.status = PrintJob.JobStatus.CANCELED
        job.stage = PrintJob.Stage.CANCELED
        job.completed_at = timezone.now()
        job.last_error_code = "cancelled_by_shop"
        job.error_message = "This print job was canceled."
        job.next_retry_at = None
        _clear_lease(
            job, "cancel_requested", "status", "stage", "completed_at",
            "last_error_code", "error_message", "next_retry_at",
        )
        _emit_job_event("printer.job_canceled", job, status=job.status, stage=job.stage)
        return {}
    job.stage = PrintJob.Stage.CANCELING
    job.attempt_count += 1
    _save_job(job, "cancel_requested", "stage", "attempt_count")
    try:
        client.cancel_job(job.epson_job_id)
    except EpsonError as exc:
        if exc.status_code == 403:
            # The remote state no longer permits cancellation (it may already be
            # completed). Status reconciliation is the only safe source of truth.
            return _poll_claimed_job(job, client, allow_cancel_requested=True)
        raise
    _refresh_leased_job(job)
    now = timezone.now()
    job.status = PrintJob.JobStatus.CANCELED
    job.stage = PrintJob.Stage.CANCELED
    job.epson_status = "canceled"
    job.remote_status_at = now
    job.completed_at = now
    job.attempt_count = 0
    job.next_retry_at = None
    job.last_error_code = "cancelled_by_shop"
    job.error_message = "This print job was canceled."
    _clear_lease(
        job, "status", "stage", "epson_status", "remote_status_at",
        "completed_at", "attempt_count", "next_retry_at",
        "last_error_code", "error_message",
    )
    _emit_job_event("printer.job_canceled", job, status=job.status, stage=job.stage)
    return {}


def _is_definitive_printer_rejection(exc: Exception) -> bool:
    return (
        isinstance(exc, EpsonError)
        and exc.status_code is not None
        and 400 <= exc.status_code < 500
        and exc.status_code not in {408, 425, 429}
    )


def _cancellation_error_result(job: PrintJob, exc: Exception) -> dict:
    code = _printer_error_code(exc)
    log.warning("Epson cancellation failed for print job %s: %s", job.pk, code)
    # A canceled order must not hide an uncertain remote job. Keep it on hold
    # with its remote ID so reconciliation can still establish the outcome.
    try:
        return _retry_job(
            job, exc,
            stage=PrintJob.Stage.CANCELING if _is_transient_printer_error(exc)
            else PrintJob.Stage.RECONCILING,
            exhausted_status=PrintJob.JobStatus.ON_HOLD,
        )
    except _LeaseLost:
        # Cancellation or another worker already owns the durable outcome.
        return {"skipped": True}


def process_print_job(job_id: int, *, aggregate: bool = True) -> dict:
    """Advance one durable job through create/upload/execute or reconciliation."""
    job = _claim_job(job_id)
    if job is None:
        if aggregate:
            _aggregate_job_order(job_id)
        return {"skipped": True}
    client = None
    result = {}
    try:
        client = EpsonClient()
        if _order_requests_cancel(job):
            result = _cancel_claimed_job(job, client)
        elif job.stage in {PrintJob.Stage.CREATED, PrintJob.Stage.CREATING} and job.epson_job_id:
            # A persisted remote ID is authoritative even if the local stage was
            # interrupted. Poll it instead of ever issuing a second create.
            result = _poll_claimed_job(job, client)
        elif job.stage == PrintJob.Stage.CREATED:
            _create_remote_job(job, client)
            if job.cancel_requested:
                result = _cancel_claimed_job(job, client)
            else:
                _upload_remote_job(job, client)
                _execute_remote_job(job, client)
                result = {
                    "poll_at": timezone.now() + timedelta(
                        seconds=max(1, int(settings.EPSON_POLL_INTERVAL_SECONDS)),
                    ),
                }
        elif job.stage == PrintJob.Stage.UPLOADING:
            _upload_remote_job(job, client)
            _execute_remote_job(job, client)
            result = {
                "poll_at": timezone.now() + timedelta(
                    seconds=max(1, int(settings.EPSON_POLL_INTERVAL_SECONDS)),
                ),
            }
        elif job.stage == PrintJob.Stage.UPLOADED:
            _execute_remote_job(job, client)
            result = {
                "poll_at": timezone.now() + timedelta(
                    seconds=max(1, int(settings.EPSON_POLL_INTERVAL_SECONDS)),
                ),
            }
        elif job.stage in {
            PrintJob.Stage.EXECUTING, PrintJob.Stage.RECONCILING,
            PrintJob.Stage.EXECUTED, PrintJob.Stage.POLLING,
        }:
            result = _poll_claimed_job(job, client)
        else:
            _fail_job(job, "invalid_printer_state")
    except _CancellationRequested:
        try:
            result = _cancel_claimed_job(job, client or EpsonClient())
        except _LeaseLost:
            result = {"skipped": True}
        except Exception as exc:  # noqa: BLE001
            result = _cancellation_error_result(job, exc)
    except _LeaseLost:
        result = {"skipped": True}
    except Exception as exc:  # noqa: BLE001 - every provider failure becomes durable state
        code = _printer_error_code(exc)
        log.warning("Epson workflow failed for print job %s: %s", job.pk, code)
        try:
            if job.stage == PrintJob.Stage.CREATING:
                # Only an explicit pre-create throttling response is safe to retry.
                if isinstance(exc, EpsonError) and exc.status_code in {408, 425, 429}:
                    job.stage = PrintJob.Stage.CREATED
                    result = _retry_job(job, exc)
                elif _is_definitive_printer_rejection(exc):
                    _fail_job(job, code)
                    result = {"failed": True}
                else:
                    _fail_job(job, "create_outcome_unknown")
                    result = {"failed": True}
            elif job.stage == PrintJob.Stage.EXECUTING:
                if _is_definitive_printer_rejection(exc):
                    _fail_job(job, code)
                    result = {"failed": True}
                else:
                    # A lost response can mean the printer accepted the release.
                    # Poll the saved remote ID before ever executing it again.
                    result = _retry_job(
                        job, exc, stage=PrintJob.Stage.RECONCILING,
                        exhausted_status=PrintJob.JobStatus.ON_HOLD,
                    )
            elif _is_transient_printer_error(exc):
                result = _retry_job(job, exc)
            else:
                _fail_job(job, code)
                result = {"failed": True}
        except _LeaseLost:
            # A cancellation or newer worker already owns the outcome. Never
            # overwrite its durable state from this stale provider call.
            result = {"skipped": True}
    finally:
        _release_lease(job)
    if aggregate:
        _aggregate_job_order(job_id)
    return result


def poll_print_job(job_id: int, *, aggregate: bool = True) -> dict:
    job = _claim_job(job_id)
    if job is None:
        if aggregate:
            _aggregate_job_order(job_id)
        return {"skipped": True}
    client = None
    result = {}
    try:
        client = EpsonClient()
        if job.cancel_requested or _order_requests_cancel(job):
            result = _cancel_claimed_job(job, client)
        elif not job.epson_job_id:
            if job.stage in {PrintJob.Stage.CREATED, PrintJob.Stage.CREATING}:
                _clear_lease(job)
                result = {"process_at": timezone.now()}
            else:
                _fail_job(job, "remote_job_missing")
                result = {"failed": True}
        else:
            result = _poll_claimed_job(job, client)
    except _CancellationRequested:
        try:
            result = _cancel_claimed_job(job, client or EpsonClient())
        except _LeaseLost:
            result = {"skipped": True}
        except Exception as exc:  # noqa: BLE001
            result = _cancellation_error_result(job, exc)
    except _LeaseLost:
        result = {"skipped": True}
    except Exception as exc:  # noqa: BLE001
        code = _printer_error_code(exc)
        log.warning("Epson status poll failed for print job %s: %s", job.pk, code)
        try:
            if _is_transient_printer_error(exc):
                result = _retry_job(
                    job, exc, stage=PrintJob.Stage.RECONCILING,
                    exhausted_status=PrintJob.JobStatus.ON_HOLD if job.epson_job_id
                    else PrintJob.JobStatus.FAILED,
                )
            else:
                _fail_job(job, code)
                result = {"failed": True}
        except _LeaseLost:
            result = {"skipped": True}
    finally:
        _release_lease(job)
    if aggregate:
        _aggregate_job_order(job_id)
    return result


def cancel_print_job(job_id: int, *, aggregate: bool = True) -> dict:
    job = _claim_job(job_id)
    if job is None:
        if aggregate:
            _aggregate_job_order(job_id)
        return {"skipped": True}
    client = None
    try:
        client = EpsonClient()
        result = _cancel_claimed_job(job, client)
    except _LeaseLost:
        result = {"skipped": True}
    except Exception as exc:  # noqa: BLE001
        result = _cancellation_error_result(job, exc)
    finally:
        _release_lease(job)
    if aggregate:
        _aggregate_job_order(job_id)
    return result


def _enqueue_print_task(task_name: str, args: tuple, *, eta=None, job_id: int) -> bool:
    from . import tasks

    try:
        getattr(tasks, task_name).apply_async(args=args, eta=eta)
        return True
    except Exception:  # noqa: BLE001 - the committed job remains visible for reconciliation
        log.warning("Could not enqueue %s for print job %s", task_name, job_id)
        increment_counter("printservice_epson_failures_total")
        emit_event(
            "printer.enqueue_failed",
            level=logging.WARNING,
            job_id=job_id,
            task_name=task_name,
            error_code="printing_unavailable",
        )
        now = timezone.now()
        current = PrintJob.objects.filter(pk=job_id, lease_token__isnull=True).first()
        if current is not None and current.status not in TERMINAL_JOB_STATUSES:
            PrintJob.objects.filter(
                pk=job_id, lease_token__isnull=True,
            ).exclude(status__in=TERMINAL_JOB_STATUSES).update(
                next_retry_at=now + _retry_delay(max(1, current.attempt_count)),
                last_error_code="printing_unavailable",
                error_message=_safe_printer_error("printing_unavailable"),
                updated_at=now,
            )
        return False


def _enqueue_process_job(job_id: int, *, eta=None) -> bool:
    return _enqueue_print_task(
        "process_print_job_task", (job_id,), eta=eta, job_id=job_id,
    )


def _enqueue_poll_job(job_id: int, *, eta=None) -> bool:
    return _enqueue_print_task(
        "poll_print_job_task", (job_id,), eta=eta, job_id=job_id,
    )


def _enqueue_cancel_job(job_id: int, *, eta=None) -> bool:
    return _enqueue_print_task(
        "cancel_print_job_task", (job_id,), eta=eta, job_id=job_id,
    )


def sync_print_jobs_now(order: Order | None = None) -> None:
    """Synchronous polling helper for eager tests and explicit maintenance runs."""
    queryset = PrintJob.objects.exclude(status__in=TERMINAL_JOB_STATUSES)
    if order is not None:
        queryset = queryset.filter(order=order)
    touched_orders = {order.pk} if order is not None else set()
    for job in queryset.select_related("order"):
        touched_orders.add(job.order_id)
        if job.cancel_requested or job.stage == PrintJob.Stage.CANCELING:
            result = cancel_print_job(job.pk, aggregate=False)
        elif not job.epson_job_id:
            if (
                job.status == PrintJob.JobStatus.CREATED
                and job.stage in {PrintJob.Stage.CREATED, PrintJob.Stage.CREATING}
            ):
                result = process_print_job(job.pk, aggregate=False)
            else:
                # Legacy rows can have an active status without a remote ID.
                # There is nothing safe to poll or create; aggregation still runs.
                continue
        elif job.stage in {
            PrintJob.Stage.UPLOADING, PrintJob.Stage.UPLOADED,
            PrintJob.Stage.EXECUTING, PrintJob.Stage.RECONCILING,
        }:
            result = process_print_job(job.pk, aggregate=False)
        else:
            result = poll_print_job(job.pk, aggregate=False)
        if result.get("process_at"):
            process_print_job(job.pk, aggregate=False)
    for order_id in touched_orders:
        current = Order.objects.filter(pk=order_id).first()
        if current is not None:
            _aggregate_order_status(current)


def sync_print_jobs(order: Order | None = None) -> None:
    """Queue polling in production; preserve direct-call behavior in eager tests."""
    if settings.CELERY_TASK_ALWAYS_EAGER:
        sync_print_jobs_now(order)
        return
    from .tasks import sync_print_jobs_task

    sync_print_jobs_task.delay(order.pk if order is not None else None)


def request_order_print_cancellation(order: Order) -> list[PrintJob]:
    """Persist cancellation intent and queue remote cancellation after commit."""
    now = timezone.now()
    jobs = []
    with transaction.atomic():
        active = list(PrintJob.objects.select_for_update().filter(
            Q(status__in=[*ACTIVE_JOB_STATUSES, PrintJob.JobStatus.ON_HOLD])
            | Q(status=PrintJob.JobStatus.FAILED, epson_job_id__gt=""),
            order=order,
        ))
        for job in active:
            job.cancel_requested = True
            # Cancellation invalidates any in-flight worker's authority. A create
            # response that arrives later still persists its remote ID unconditionally.
            job.lease_token = None
            job.lease_expires_at = None
            if not job.epson_job_id:
                if job.stage == PrintJob.Stage.CREATING:
                    # A create call may still be in flight. Leave its ambiguous
                    # stage intact so recovery never creates a second remote job.
                    job.next_retry_at = now
                else:
                    job.status = PrintJob.JobStatus.CANCELED
                    job.stage = PrintJob.Stage.CANCELED
                    job.completed_at = now
                    job.next_retry_at = None
                    job.last_error_code = "cancelled_by_shop"
                    job.error_message = "This print job was canceled."
            else:
                if job.status == PrintJob.JobStatus.FAILED:
                    job.status = PrintJob.JobStatus.ON_HOLD
                job.stage = PrintJob.Stage.CANCELING
                job.next_retry_at = now
            job.save(update_fields=[
                "cancel_requested", "status", "stage", "completed_at",
                "next_retry_at", "last_error_code", "error_message",
                "lease_token", "lease_expires_at", "updated_at",
            ])
            jobs.append(job)
    if settings.CELERY_TASK_ALWAYS_EAGER:
        for job in jobs:
            if job.epson_job_id or job.stage == PrintJob.Stage.CREATING:
                cancel_print_job(job.pk, aggregate=False)
    else:
        for job in jobs:
            if job.epson_job_id or job.stage == PrintJob.Stage.CREATING:
                transaction.on_commit(lambda job_id=job.pk: _enqueue_cancel_job(job_id))
    return jobs


def reconcile_print_jobs() -> dict:
    """Recover abandoned leases, missing dispatches, and stale remote statuses."""
    now = timezone.now()
    stale_cutoff = now - timedelta(seconds=max(1, int(settings.EPSON_STATUS_STALE_SECONDS)))
    queryset = PrintJob.objects.exclude(status__in=TERMINAL_JOB_STATUSES).select_related("order")
    counts = {"processed": 0, "polled": 0, "canceled": 0}
    touched_orders = set()
    for job in queryset:
        if job.lease_expires_at is not None and job.lease_expires_at > now:
            continue
        if job.next_retry_at is not None and job.next_retry_at > now:
            continue
        task_name = None
        if job.cancel_requested or job.stage == PrintJob.Stage.CANCELING:
            task_name = "cancel_print_job_task"
        elif job.epson_job_id and job.stage in {
            PrintJob.Stage.CREATED, PrintJob.Stage.CREATING,
        }:
            # A remote ID in a pre-upload stage is unusual, but polling is the
            # only safe way to recover it without creating a duplicate job.
            task_name = "poll_print_job_task"
        elif job.stage in {
            PrintJob.Stage.CREATED, PrintJob.Stage.CREATING,
            PrintJob.Stage.UPLOADING, PrintJob.Stage.UPLOADED,
            PrintJob.Stage.EXECUTING, PrintJob.Stage.RECONCILING,
        }:
            if job.stage == PrintJob.Stage.CREATED and job.status != PrintJob.JobStatus.CREATED:
                continue
            if (
                job.updated_at < stale_cutoff
                or job.next_retry_at is not None
                or (
                    job.lease_expires_at is not None
                    and job.lease_expires_at <= now
                )
            ):
                task_name = "process_print_job_task"
        elif job.stage in {PrintJob.Stage.EXECUTED, PrintJob.Stage.POLLING, PrintJob.Stage.FAILED}:
            if job.epson_job_id and (
                job.remote_status_at is None or job.remote_status_at < stale_cutoff
            ):
                task_name = "poll_print_job_task"
        if task_name is None:
            continue
        claimed = PrintJob.objects.filter(pk=job.pk, updated_at=job.updated_at).update(updated_at=now)
        if not claimed:
            continue
        if _enqueue_print_task(task_name, (job.pk,), job_id=job.pk):
            counts[
                "canceled" if task_name == "cancel_print_job_task"
                else "polled" if task_name == "poll_print_job_task"
                else "processed"
            ] += 1
            touched_orders.add(job.order_id)
    for order_id in touched_orders:
        current = Order.objects.filter(pk=order_id).first()
        if current is not None:
            _aggregate_order_status(current)
    return counts
