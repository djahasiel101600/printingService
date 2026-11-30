"""Crash recovery and retention for private order-file storage."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone as django_timezone

from apps.activitylog.services import log_activity

from ..models import Order
from .storage import delete_storage_name, iter_private_files, referenced_storage_names

log = logging.getLogger(__name__)

TERMINAL_FILE_RETENTION_STATUSES = {
    Order.Status.COMPLETED,
    Order.Status.REJECTED,
    Order.Status.CANCELLED,
}


def _sample(values, limit: int = 20) -> list[str]:
    return list(values)[:limit]


def cleanup_orphans(*, min_age_hours: int | None = None, dry_run: bool = True) -> dict:
    """Remove old staging files and unreferenced private media.

    A grace period prevents cleanup from racing an active upload or a generated
    artifact whose database transaction has not committed yet. Dry-run is the
    default; callers must explicitly opt into deletion.
    """
    hours = settings.ORPHAN_MIN_AGE_HOURS if min_age_hours is None else int(min_age_hours)
    if hours < 0:
        raise ValueError("min_age_hours cannot be negative.")
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    summary = {
        "dry_run": bool(dry_run),
        "min_age_hours": hours,
        "staging_candidates": 0,
        "media_candidates": 0,
        "deleted": 0,
        "failed": 0,
        "staging_sample": [],
        "media_sample": [],
    }

    staging_root = Path(settings.STAGING_ROOT).resolve()
    staging_candidates: list[Path] = []
    if staging_root.exists():
        for path in staging_root.rglob("*"):
            try:
                if not path.is_file() or path.is_symlink():
                    continue
                modified = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
            except OSError:
                log.warning("Could not inspect staging path %s", path, exc_info=True)
                continue
            if modified >= cutoff:
                continue
            staging_candidates.append(path)
    summary["staging_candidates"] = len(staging_candidates)
    summary["staging_sample"] = [path.relative_to(staging_root).as_posix() for path in staging_candidates[:20]]

    references = referenced_storage_names()
    media_root = Path(settings.MEDIA_ROOT).resolve()
    media_candidates: list[str] = []
    for name, path, stat in iter_private_files(media_root):
        try:
            if path.is_symlink() or not path.resolve().is_relative_to(media_root):
                continue
            modified = datetime.fromtimestamp(stat.st_mtime, timezone.utc)
        except OSError:
            log.warning("Could not inspect private media path %s", path, exc_info=True)
            continue
        if name in references or modified >= cutoff:
            continue
        media_candidates.append(name)
    summary["media_candidates"] = len(media_candidates)
    summary["media_sample"] = _sample(media_candidates)

    if dry_run:
        return summary

    for path in staging_candidates:
        try:
            path.unlink(missing_ok=True)
            summary["deleted"] += 1
            try:
                path.parent.rmdir()
            except OSError:
                pass
        except OSError:
            summary["failed"] += 1
            log.warning("Could not delete orphaned staging file %s", path, exc_info=True)

    for name in media_candidates:
        try:
            default_storage.delete(name)
            summary["deleted"] += 1
        except Exception:  # noqa: BLE001 - cleanup must continue and report failures
            summary["failed"] += 1
            log.warning("Could not delete orphaned private artifact %s", name, exc_info=True)

    if summary["deleted"]:
        log_activity(
            None,
            "order.files.cleanup_orphans",
            object_type="storage",
            object_repr="private media and staging",
            detail=f"Removed {summary['deleted']} orphaned files; {summary['failed']} failures.",
            changes={
                "min_age_hours": hours,
                "staging_candidates": summary["staging_candidates"],
                "media_candidates": summary["media_candidates"],
                "deleted": summary["deleted"],
                "failed": summary["failed"],
                "staging_sample": summary["staging_sample"],
                "media_sample": summary["media_sample"],
            },
        )
    return summary


def _order_file_names(order: Order) -> tuple[list[str], int]:
    names: list[str] = []
    file_count = 0
    for order_file in order.files.prefetch_related("versions").all():
        file_count += 1
        names.extend(
            value for value in (
                order_file.file.name,
                order_file.edited_file.name,
                order_file.final_file.name,
            ) if value
        )
        for version in order_file.versions.all():
            file_count += 1
            if version.file.name:
                names.append(version.file.name)
    return list(dict.fromkeys(names)), file_count


def purge_expired_files(*, retention_days: int | None = None, dry_run: bool = True,
                        actor=None) -> dict:
    """Clear file fields for eligible terminal orders and delete bytes after commit.

    Financial rows, order history, file-version metadata, and audit records remain
    intact. Re-running is safe because ``files_purged_at`` marks completed work.
    """
    days = settings.FILE_RETENTION_DAYS if retention_days is None else int(retention_days)
    if days < 0:
        raise ValueError("retention_days cannot be negative.")
    cutoff = django_timezone.now() - timedelta(days=days)
    summary = {
        "dry_run": bool(dry_run),
        "retention_days": days,
        "eligible_orders": 0,
        "purged_orders": 0,
        "files_cleared": 0,
        "orders_sample": [],
        "failed": 0,
    }

    orders = Order.all_objects.filter(
        status__in=TERMINAL_FILE_RETENTION_STATUSES,
        files_purged_at__isnull=True,
        updated_at__lt=cutoff,
    ).order_by("pk")
    for candidate in orders:
        try:
            with transaction.atomic():
                order = Order.all_objects.select_for_update().get(pk=candidate.pk)
                if (
                    order.status not in TERMINAL_FILE_RETENTION_STATUSES
                    or order.files_purged_at is not None
                    or order.updated_at >= cutoff
                ):
                    continue
                names, file_count = _order_file_names(order)
                summary["eligible_orders"] += 1
                if len(summary["orders_sample"]) < 20:
                    summary["orders_sample"].append(order.tracking_id)
                if dry_run:
                    continue

                for order_file in order.files.prefetch_related("versions").all():
                    order_file.file.name = ""
                    order_file.edited_file.name = ""
                    order_file.final_file.name = ""
                    order_file.save(update_fields=["file", "edited_file", "final_file"])
                    for version in order_file.versions.all():
                        version.file.name = ""
                        version.save(update_fields=["file"])
                order.files_purged_at = django_timezone.now()
                order.save(update_fields=["files_purged_at", "updated_at"])
                log_activity(
                    actor,
                    "order.files.purge_expired",
                    object_type="order",
                    object_repr=order.tracking_id,
                    object_id=order.pk,
                    detail=f"Purged {file_count} retained file references after {days} days.",
                    changes={
                        "retention_days": days,
                        "files_cleared": file_count,
                        "storage_names": _sample(names),
                        "financial_records_retained": True,
                    },
                )
                summary["purged_orders"] += 1
                summary["files_cleared"] += file_count
            if not dry_run:
                for name in names:
                    delete_storage_name(name)
        except Exception:  # noqa: BLE001 - one bad order must not stop the batch
            summary["failed"] += 1
            log.exception("Could not purge expired files for order %s", candidate.pk)
    return summary
