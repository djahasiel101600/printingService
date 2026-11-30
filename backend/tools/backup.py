"""Create an encrypted PostgreSQL-and-media backup bundle."""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.backup_common import (  # noqa: E402
    ENCRYPTION_CHUNK_SIZE,
    FORMAT,
    FORMAT_VERSION,
    PAYLOAD_NAME,
    REQUIRED_CONFIGURATION_NAMES,
    ToolError,
    assert_pg_dump_version,
    atomic_write_json,
    backup_id,
    build_payload_archive,
    cleanup_temporary_directory,
    copy_to_offsite,
    database_stats,
    emit_result,
    enforce_retention,
    env_int,
    encrypt_file,
    key_fingerprint,
    load_encryption_key,
    run_pg_dump,
    seal_manifest,
    send_failure_alert,
    sha256_file,
    utc_now,
)


def create_backup(
    *,
    output_directory: Path,
    offsite_destination: Path,
    media_root: Path,
    db_config: dict[str, Any],
    raw_key: bytes,
    now: datetime | None = None,
    identifier: str | None = None,
    retention_days: int = 30,
    minimum_keep: int = 7,
) -> dict[str, Any]:
    """Build, authenticate, copy, and retain one complete backup bundle."""
    if retention_days < 1 or minimum_keep < 1:
        raise ToolError("invalid_retention", "Retention days and minimum keep must be positive.")
    output_directory = Path(output_directory)
    offsite_destination = Path(offsite_destination)
    media_root = Path(media_root)
    output_resolved = output_directory.resolve()
    offsite_resolved = offsite_destination.resolve()
    media_resolved = media_root.resolve()
    if (
        output_resolved == offsite_resolved
        or output_resolved in offsite_resolved.parents
        or offsite_resolved in output_resolved.parents
    ):
        raise ToolError("invalid_offsite_destination", "Offsite destination must be separate from local backups.")
    for storage_path in (output_resolved, offsite_resolved):
        if (
            storage_path == media_resolved
            or storage_path in media_resolved.parents
            or media_resolved in storage_path.parents
        ):
            raise ToolError("invalid_media_root", "Media root must be separate from backup storage paths.")
    if db_config.get("ENGINE") != "django.db.backends.postgresql":
        raise ToolError("invalid_database", "Production backup requires PostgreSQL.")

    output_directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    offsite_destination.mkdir(parents=True, exist_ok=True, mode=0o700)
    timestamp = now or utc_now()
    identity = backup_id(timestamp, identifier)
    staging = Path(tempfile.mkdtemp(prefix=f".{identity}-", dir=output_directory))
    final_bundle = output_directory / identity
    if final_bundle.exists() or final_bundle.is_symlink():
        cleanup_temporary_directory(staging)
        raise ToolError("backup_exists", "A backup bundle with this identity already exists.")

    try:
        source_stats = database_stats(db_config)
        assert_pg_dump_version(source_stats["server_version"])
        database_dump = staging / "database.dump"
        run_pg_dump(database_dump, db_config)
        database_size = database_dump.stat().st_size
        database_sha256 = sha256_file(database_dump)

        plaintext_archive = staging / "payload.tar"
        media_summary = build_payload_archive(media_root, database_dump, plaintext_archive)
        plaintext_size = plaintext_archive.stat().st_size
        plaintext_sha256 = sha256_file(plaintext_archive)
        encrypted_payload = staging / PAYLOAD_NAME
        encrypt_file(plaintext_archive, encrypted_payload, raw_key)
        plaintext_archive.unlink()

        manifest = {
            "format": FORMAT,
            "version": FORMAT_VERSION,
            "backup_id": identity,
            "created_at": timestamp.astimezone(timezone.utc).isoformat(),
            "key_fingerprint": key_fingerprint(raw_key),
            "database": {
                "engine": "postgresql",
                "name": str(db_config["NAME"]),
                "server_version": source_stats["server_version"],
                "table_count": source_stats["table_count"],
                "migration_count": source_stats["migration_count"],
                "financial_totals": source_stats["financial_totals"],
                "size": database_size,
                "sha256": database_sha256,
            },
            "media": media_summary.as_dict(),
            "payload": {
                "file": PAYLOAD_NAME,
                "encryption": "AES-256-GCM",
                "chunk_size": ENCRYPTION_CHUNK_SIZE,
                "plaintext_size": plaintext_size,
                "plaintext_sha256": plaintext_sha256,
                "ciphertext_size": encrypted_payload.stat().st_size,
                "ciphertext_sha256": sha256_file(encrypted_payload),
            },
            "configuration": {
                "required_environment": list(REQUIRED_CONFIGURATION_NAMES),
                "secret_values_included": False,
                "field_encryption_key_custody": "external-secret-store",
                "app_release": os.getenv("APP_RELEASE_ID", "unknown"),
            },
        }
        atomic_write_json(staging / "manifest.json", seal_manifest(manifest, raw_key))
        os.rename(staging, final_bundle)
        staging = None

        offsite_bundle = copy_to_offsite(final_bundle, offsite_destination, raw_key)
        deleted, invalid_candidates = enforce_retention(
            output_directory,
            raw_key,
            retention_days=retention_days,
            minimum_keep=minimum_keep,
            now=timestamp,
        )
        return {
            "status": "backup_complete",
            "backup_id": identity,
            "created_at": manifest["created_at"],
            "local_bundle": str(final_bundle),
            "offsite_bundle": str(offsite_bundle),
            "database_size": database_size,
            "media_files": media_summary.file_count,
            "media_bytes": media_summary.total_bytes,
            "payload_bytes": manifest["payload"]["ciphertext_size"],
            "retention_deleted": deleted,
            "invalid_retention_candidates": invalid_candidates,
        }
    finally:
        cleanup_temporary_directory(staging)


def django_runtime_config() -> tuple[Path, dict[str, Any]]:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "print_service.settings")
    try:
        import django
        from django.conf import settings

        django.setup()
    except Exception:
        raise ToolError("django_configuration_failed", "Django runtime configuration could not be loaded.") from None
    database = dict(settings.DATABASES["default"])
    return Path(settings.MEDIA_ROOT), database


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default=os.getenv("BACKUP_OUTPUT_DIR", "backups"))
    parser.add_argument("--offsite-destination", default=os.getenv("BACKUP_OFFSITE_DESTINATION", ""))
    parser.add_argument("--media-root", default="")
    parser.add_argument("--retention-days", type=int, default=None)
    parser.add_argument("--minimum-keep", type=int, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    arguments = parser.parse_args(argv)
    try:
        if not arguments.offsite_destination:
            raise ToolError(
                "missing_offsite_destination",
                "BACKUP_OFFSITE_DESTINATION is required; local-only backups do not meet RPO.",
            )
        retention_days = (
            arguments.retention_days
            if arguments.retention_days is not None
            else env_int("BACKUP_RETENTION_DAYS", 30, minimum=1, maximum=3650)
        )
        minimum_keep = (
            arguments.minimum_keep
            if arguments.minimum_keep is not None
            else env_int("BACKUP_MIN_KEEP", 7, minimum=1, maximum=365)
        )
        raw_key = load_encryption_key()
        media_root, db_config = django_runtime_config()
        if arguments.media_root:
            media_root = Path(arguments.media_root)
        result = create_backup(
            output_directory=Path(arguments.output_dir),
            offsite_destination=Path(arguments.offsite_destination),
            media_root=media_root,
            db_config=db_config,
            raw_key=raw_key,
            retention_days=retention_days,
            minimum_keep=minimum_keep,
        )
    except ToolError as exc:
        event = {
            "status": "backup_failed",
            "operation": "backup",
            "code": exc.code,
            "message": exc.message,
        }
        send_failure_alert(event)
        emit_result(event, error=True)
        return 1
    except Exception as exc:  # noqa: BLE001
        event = {
            "status": "backup_failed",
            "operation": "backup",
            "code": "unexpected_backup_failure",
            "message": "Backup failed because of an unexpected operational error.",
            "error_type": type(exc).__name__,
        }
        send_failure_alert(event)
        emit_result(event, error=True)
        return 1

    emit_result(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
