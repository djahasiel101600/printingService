"""Verify and restore an encrypted Print Service backup into staging targets."""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.backup import django_runtime_config  # noqa: E402
from tools.backup_common import (  # noqa: E402
    ToolError,
    cleanup_temporary_directory,
    database_stats,
    emit_result,
    load_encryption_key,
    normalize_bundle_path,
    run_pg_restore,
    send_failure_alert,
    summarize_media,
    target_database_table_count,
    unpack_bundle,
)


def install_media(source: Path, target: Path) -> None:
    """Atomically install verified media without replacing a non-empty target."""
    target = Path(target)
    if target.is_symlink() or (target.exists() and not target.is_dir()):
        raise ToolError("media_target_unsafe", "Restore media target must be a real directory path.")
    if target.exists() and any(target.iterdir()):
        raise ToolError("media_target_not_empty", "Restore media target must be absent or empty.")
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = target.parent / f".{target.name}.restore-{uuid.uuid4().hex}"
    try:
        shutil.copytree(source, staging)
        if target.exists():
            target.rmdir()
        os.replace(staging, target)
    except ToolError:
        raise
    except OSError:
        raise ToolError("media_restore_failed", "Verified media could not be installed at the restore target.") from None
    finally:
        cleanup_temporary_directory(staging)


def restore_bundle(
    bundle: str | Path,
    raw_key: bytes,
    db_config: dict[str, Any] | None,
    *,
    database_name: str | None = None,
    media_directory: str | Path | None = None,
    staging_parent: str | Path | None = None,
    verify_only: bool = False,
) -> dict[str, Any]:
    """Verify every artifact, then restore only to explicit disposable targets."""
    bundle_path = normalize_bundle_path(bundle)
    media_target = Path(media_directory) if media_directory else None
    if not verify_only:
        if not database_name or media_target is None:
            raise ToolError("missing_restore_target", "Restore requires a database name and media directory.")
        if db_config is None or db_config.get("ENGINE") != "django.db.backends.postgresql":
            raise ToolError("invalid_database", "Production restore requires PostgreSQL configuration.")
        if media_target.is_symlink() or (media_target.exists() and not media_target.is_dir()):
            raise ToolError("media_target_unsafe", "Restore media target must be a real directory path.")
        if media_target.exists() and any(media_target.iterdir()):
            raise ToolError("media_target_not_empty", "Restore media target must be absent or empty.")

    parent = Path(staging_parent) if staging_parent else None
    if parent is not None:
        parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="printservice-restore-", dir=parent) as temporary:
        staging = Path(temporary)
        manifest, database_dump, restored_media = unpack_bundle(bundle_path, raw_key, staging)
        result: dict[str, Any] = {
            "status": "backup_verified" if verify_only else "restore_complete",
            "backup_id": manifest["backup_id"],
            "created_at": manifest["created_at"],
            "database_name": manifest["database"]["name"],
            "database_tables": manifest["database"]["table_count"],
            "database_migrations": manifest["database"]["migration_count"],
            "financial_totals": manifest["database"].get("financial_totals", {}),
            "media_files": manifest["media"]["file_count"],
            "media_bytes": manifest["media"]["total_bytes"],
            "media_sha256": manifest["media"]["sha256"],
        }
        if verify_only:
            return result

        assert database_name is not None and media_target is not None and db_config is not None
        if database_name == manifest["database"]["name"]:
            raise ToolError(
                "source_database_target",
                "Restore refuses to target the source database; use a new staging database.",
            )
        existing_objects = target_database_table_count(db_config, database_name)
        if existing_objects:
            raise ToolError(
                "target_database_not_empty",
                "Restore refuses a target database that already contains application objects.",
            )
        run_pg_restore(database_dump, db_config, database_name)
        restored_stats = database_stats(db_config, database=database_name)
        if (
            restored_stats["table_count"] != manifest["database"]["table_count"]
            or restored_stats["migration_count"] != manifest["database"]["migration_count"]
            or restored_stats["financial_totals"] != manifest["database"].get("financial_totals")
        ):
            raise ToolError(
                "database_verification_failed",
                "Restored PostgreSQL table, migration, or financial totals do not match the backup manifest.",
            )
        install_media(restored_media, media_target)
        if summarize_media(media_target).as_dict() != manifest["media"]:
            raise ToolError("media_verification_failed", "Installed media does not match the backup manifest.")
        result.update(
            {
                "restored_database": database_name,
                "restored_media": str(media_target),
                "database_tables": restored_stats["table_count"],
                "database_migrations": restored_stats["migration_count"],
            }
        )
        return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", help="Backup bundle directory or its manifest.json")
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--database-name", default="")
    parser.add_argument("--media-dir", default="")
    parser.add_argument("--staging-dir", default=os.getenv("RESTORE_STAGING_DIR", ""))
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    if not arguments.verify_only and (not arguments.database_name or not arguments.media_dir):
        emit_result(
            {
                "status": "restore_failed",
                "code": "missing_restore_target",
                "message": "Provide --database-name and --media-dir, or use --verify-only.",
            },
            error=True,
        )
        return 2

    try:
        raw_key = load_encryption_key()
        db_config = None
        if not arguments.verify_only:
            _, db_config = django_runtime_config()
        result = restore_bundle(
            arguments.bundle,
            raw_key,
            db_config,
            database_name=arguments.database_name or None,
            media_directory=arguments.media_dir or None,
            staging_parent=arguments.staging_dir or None,
            verify_only=arguments.verify_only,
        )
    except ToolError as exc:
        event = {
            "status": "restore_failed",
            "operation": "restore",
            "code": exc.code,
            "message": exc.message,
        }
        send_failure_alert(event)
        emit_result(event, error=True)
        return 1
    except Exception as exc:  # noqa: BLE001
        event = {
            "status": "restore_failed",
            "operation": "restore",
            "code": "unexpected_restore_failure",
            "message": "Restore failed because of an unexpected operational error.",
            "error_type": type(exc).__name__,
        }
        send_failure_alert(event)
        emit_result(event, error=True)
        return 1

    emit_result(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
