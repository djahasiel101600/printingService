"""Shared primitives for authenticated, restorable Print Service backups."""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path, PureWindowsPath
from typing import Any, BinaryIO
from urllib.request import Request, urlopen

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

FORMAT = "printservice-backup"
FORMAT_VERSION = 1
MANIFEST_NAME = "manifest.json"
PAYLOAD_NAME = "payload.tar.enc"
BUNDLE_PREFIX = "printservice-"
BUNDLE_RE = re.compile(r"^printservice-\d{8}T\d{6}Z-[0-9a-f]{8}$")
ENCRYPTION_MAGIC = b"PSBENC01"
ENCRYPTION_HEADER = struct.Struct(">8s12sIQ")
ENCRYPTION_CHUNK_SIZE = 1024 * 1024
GCM_TAG_SIZE = 16
DEFAULT_MAX_RESTORE_BYTES = 1024**4

REQUIRED_CONFIGURATION_NAMES = (
    "SECRET_KEY",
    "DB_ENGINE",
    "DB_NAME",
    "DB_USER",
    "DB_PASSWORD",
    "DB_HOST",
    "DB_PORT",
    "FIELD_ENCRYPTION_KEY",
    "REDIS_PASSWORD",
    "EPSON_API_KEY",
    "EPSON_CLIENT_ID",
    "EPSON_CLIENT_SECRET",
    "PAYMONGO_SECRET_KEY",
    "PAYMONGO_WEBHOOK_SECRET",
    "EMAIL_HOST",
    "DEFAULT_FROM_EMAIL",
    "METRICS_TOKEN",
)


class ToolError(Exception):
    """A safe operational error that can be reported without runtime secrets."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class MediaSummary:
    file_count: int
    directory_count: int
    total_bytes: int
    sha256: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "file_count": self.file_count,
            "directory_count": self.directory_count,
            "total_bytes": self.total_bytes,
            "sha256": self.sha256,
        }


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_utc(value: str) -> datetime:
    if not isinstance(value, str):
        raise ToolError("invalid_manifest", "Backup manifest timestamp is invalid.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        raise ToolError("invalid_manifest", "Backup manifest timestamp is invalid.") from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def env_int(name: str, default: int, *, minimum: int, maximum: int) -> int:
    raw = os.getenv(name, str(default)).strip()
    try:
        value = int(raw)
    except ValueError:
        raise ToolError("invalid_configuration", f"{name} must be an integer.") from None
    if not minimum <= value <= maximum:
        raise ToolError("invalid_configuration", f"{name} is outside the allowed range.")
    return value


def generate_key() -> bytes:
    return os.urandom(32)


def load_encryption_key() -> bytes:
    key_file = os.getenv("BACKUP_ENCRYPTION_KEY_FILE", "").strip()
    inline_key = os.getenv("BACKUP_ENCRYPTION_KEY", "").strip()
    if bool(key_file) == bool(inline_key):
        raise ToolError(
            "invalid_backup_key",
            "Set exactly one of BACKUP_ENCRYPTION_KEY or BACKUP_ENCRYPTION_KEY_FILE.",
        )

    if key_file:
        try:
            if Path(key_file).stat().st_size > 4096:
                raise ToolError("invalid_backup_key", "Backup key file is too large.")
            inline_key = Path(key_file).read_text(encoding="utf-8").strip()
        except ToolError:
            raise
        except OSError:
            raise ToolError("invalid_backup_key", "Backup key file cannot be read.") from None

    try:
        key = base64.b64decode(inline_key.encode("ascii"), altchars=b"-_", validate=True)
    except (UnicodeEncodeError, binascii.Error, ValueError):
        raise ToolError("invalid_backup_key", "Backup encryption key is not valid base64.") from None
    if len(key) != 32:
        raise ToolError("invalid_backup_key", "Backup encryption key must decode to 32 bytes.")
    return key


def derive_keys(raw_key: bytes) -> tuple[bytes, bytes]:
    if len(raw_key) != 32:
        raise ToolError("invalid_backup_key", "Backup encryption key must decode to 32 bytes.")
    encryption_key = hashlib.sha256(b"printservice-backup-v1\0" + raw_key).digest()
    manifest_key = hashlib.sha256(b"printservice-manifest-v1\0" + raw_key).digest()
    return encryption_key, manifest_key


def key_fingerprint(raw_key: bytes) -> str:
    return hashlib.sha256(raw_key).hexdigest()[:16]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(ENCRYPTION_CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_stream(stream: BinaryIO) -> str:
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(ENCRYPTION_CHUNK_SIZE), b""):
        digest.update(chunk)
    return digest.hexdigest()


def fsync_directory(path: Path) -> None:
    try:
        descriptor = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    except OSError:
        pass
    finally:
        os.close(descriptor)


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def manifest_signature(manifest: dict[str, Any], raw_key: bytes) -> str:
    _, manifest_key = derive_keys(raw_key)
    unsigned = {name: value for name, value in manifest.items() if name != "hmac_sha256"}
    return hmac.new(manifest_key, canonical_json(unsigned), hashlib.sha256).hexdigest()


def seal_manifest(manifest: dict[str, Any], raw_key: bytes) -> dict[str, Any]:
    sealed = dict(manifest)
    sealed["hmac_sha256"] = manifest_signature(sealed, raw_key)
    return sealed


def atomic_write_json(path: Path, value: dict[str, Any]) -> None:
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("xb") as stream:
            os.chmod(temporary, 0o600)
            stream.write(canonical_json(value) + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        fsync_directory(path.parent)
    finally:
        if temporary.exists():
            temporary.unlink()


def normalize_bundle_path(bundle: str | Path) -> Path:
    path = Path(bundle)
    if path.name == MANIFEST_NAME:
        path = path.parent
    if not path.is_dir():
        raise ToolError("bundle_not_found", "Backup bundle directory does not exist.")
    if not BUNDLE_RE.fullmatch(path.name):
        raise ToolError("invalid_bundle", "Backup bundle directory name is invalid.")
    return path


def load_manifest(bundle: Path, raw_key: bytes) -> dict[str, Any]:
    manifest_path = bundle / MANIFEST_NAME
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise ToolError("invalid_manifest", "Backup manifest is missing or unsafe.")
    try:
        if manifest_path.stat().st_size > 1024 * 1024:
            raise ToolError("invalid_manifest", "Backup manifest is too large.")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except ToolError:
        raise
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise ToolError("invalid_manifest", "Backup manifest cannot be read.") from None

    if not isinstance(manifest, dict):
        raise ToolError("invalid_manifest", "Backup manifest must be a JSON object.")
    if manifest.get("format") != FORMAT or manifest.get("version") != FORMAT_VERSION:
        raise ToolError("invalid_manifest", "Backup manifest format is not supported.")
    if manifest.get("backup_id") != bundle.name:
        raise ToolError("invalid_manifest", "Backup manifest identity does not match its bundle.")
    if manifest.get("key_fingerprint") != key_fingerprint(raw_key):
        raise ToolError("wrong_backup_key", "Backup encryption key does not match this bundle.")
    expected_signature = manifest.get("hmac_sha256")
    if not isinstance(expected_signature, str) or not hmac.compare_digest(
        expected_signature, manifest_signature(manifest, raw_key)
    ):
        raise ToolError("manifest_authentication_failed", "Backup manifest authentication failed.")
    parse_utc(manifest.get("created_at"))
    return manifest


def verify_bundle_files(bundle: Path, raw_key: bytes) -> dict[str, Any]:
    manifest = load_manifest(bundle, raw_key)
    payload = manifest.get("payload")
    if not isinstance(payload, dict) or payload.get("file") != PAYLOAD_NAME:
        raise ToolError("invalid_manifest", "Backup manifest payload description is invalid.")
    payload_path = bundle / PAYLOAD_NAME
    if not payload_path.is_file() or payload_path.is_symlink():
        raise ToolError("payload_missing", "Encrypted backup payload is missing or unsafe.")
    if payload_path.stat().st_size != payload.get("ciphertext_size"):
        raise ToolError("payload_checksum_mismatch", "Encrypted backup payload size does not match.")
    if not hmac.compare_digest(sha256_file(payload_path), str(payload.get("ciphertext_sha256", ""))):
        raise ToolError("payload_checksum_mismatch", "Encrypted backup payload checksum does not match.")
    return manifest


def encrypt_file(source: Path, destination: Path, raw_key: bytes) -> tuple[int, str]:
    encryption_key, _ = derive_keys(raw_key)
    plaintext_size = source.stat().st_size
    nonce = os.urandom(12)
    header = ENCRYPTION_HEADER.pack(
        ENCRYPTION_MAGIC, nonce, ENCRYPTION_CHUNK_SIZE, plaintext_size
    )
    encryptor = Cipher(algorithms.AES(encryption_key), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(header)
    plaintext_digest = hashlib.sha256()

    with source.open("rb") as input_stream, destination.open("xb") as output_stream:
        os.chmod(destination, 0o600)
        output_stream.write(header)
        while chunk := input_stream.read(ENCRYPTION_CHUNK_SIZE):
            plaintext_digest.update(chunk)
            output_stream.write(encryptor.update(chunk))
        output_stream.write(encryptor.finalize())
        output_stream.write(encryptor.tag)
        output_stream.flush()
        os.fsync(output_stream.fileno())
    fsync_directory(destination.parent)
    return plaintext_size, plaintext_digest.hexdigest()


def decrypt_file(
    source: Path,
    destination: Path,
    raw_key: bytes,
    *,
    expected_size: int,
) -> tuple[int, str]:
    encryption_key, _ = derive_keys(raw_key)
    maximum_size = env_int(
        "BACKUP_MAX_RESTORE_BYTES", DEFAULT_MAX_RESTORE_BYTES, minimum=1024, maximum=1024**5
    )
    if not isinstance(expected_size, int) or not 0 < expected_size <= maximum_size:
        raise ToolError("invalid_manifest", "Backup payload size is outside the allowed range.")

    with source.open("rb") as input_stream:
        header_bytes = input_stream.read(ENCRYPTION_HEADER.size)
        if len(header_bytes) != ENCRYPTION_HEADER.size:
            raise ToolError("invalid_payload", "Encrypted backup payload header is incomplete.")
        magic, nonce, chunk_size, plaintext_size = ENCRYPTION_HEADER.unpack(header_bytes)
        if magic != ENCRYPTION_MAGIC or plaintext_size != expected_size:
            raise ToolError("invalid_payload", "Encrypted backup payload header is invalid.")
        if not 4096 <= chunk_size <= 16 * 1024 * 1024:
            raise ToolError("invalid_payload", "Encrypted backup payload chunk size is invalid.")
        expected_ciphertext_size = ENCRYPTION_HEADER.size + plaintext_size + GCM_TAG_SIZE
        if source.stat().st_size != expected_ciphertext_size:
            raise ToolError("invalid_payload", "Encrypted backup payload length is invalid.")

        decryptor = Cipher(algorithms.AES(encryption_key), modes.GCM(nonce)).decryptor()
        decryptor.authenticate_additional_data(header_bytes)
        plaintext_digest = hashlib.sha256()
        remaining = plaintext_size
        try:
            with destination.open("xb") as output_stream:
                os.chmod(destination, 0o600)
                while remaining:
                    chunk = input_stream.read(min(chunk_size, remaining))
                    if not chunk:
                        raise ToolError("invalid_payload", "Encrypted backup payload is truncated.")
                    remaining -= len(chunk)
                    plaintext = decryptor.update(chunk)
                    plaintext_digest.update(plaintext)
                    output_stream.write(plaintext)
                tag = input_stream.read(GCM_TAG_SIZE)
                if len(tag) != GCM_TAG_SIZE or input_stream.read(1):
                    raise ToolError("invalid_payload", "Encrypted backup payload tag is invalid.")
                if hasattr(decryptor, "finalize_with_tag"):
                    plaintext = decryptor.finalize_with_tag(tag)
                else:
                    plaintext = decryptor.finalize(tag)
                plaintext_digest.update(plaintext)
                output_stream.write(plaintext)
                output_stream.flush()
                os.fsync(output_stream.fileno())
        except Exception as exc:
            if isinstance(exc, ToolError):
                raise
            raise ToolError("payload_authentication_failed", "Encrypted backup payload authentication failed.") from None

    fsync_directory(destination.parent)
    return plaintext_size, plaintext_digest.hexdigest()


def _media_entries(media_root: Path) -> tuple[list[Path], list[Path]]:
    if not media_root.is_dir() or media_root.is_symlink():
        raise ToolError("invalid_media_root", "Media root must be a real directory.")
    directories = [media_root]
    files: list[Path] = []

    def walk_error(_error: OSError) -> None:
        raise ToolError("media_read_failed", "Media directory tree cannot be read completely.")

    for current, directory_names, file_names in os.walk(
        media_root, followlinks=False, onerror=walk_error
    ):
        current_path = Path(current)
        directory_names.sort()
        file_names.sort()
        for name in directory_names:
            path = current_path / name
            if path.is_symlink() or not path.is_dir():
                raise ToolError("unsafe_media_entry", "Media contains an unsafe directory entry.")
            directories.append(path)
        for name in file_names:
            path = current_path / name
            try:
                mode = path.lstat().st_mode
            except OSError:
                raise ToolError("media_read_failed", "Media file metadata cannot be read.") from None
            if path.is_symlink() or not stat.S_ISREG(mode):
                raise ToolError("unsafe_media_entry", "Media contains an unsafe file entry.")
            files.append(path)
    return directories, files


def _hash_media_file(path: Path) -> tuple[int, str]:
    try:
        before = path.stat()
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(ENCRYPTION_CHUNK_SIZE), b""):
                digest.update(chunk)
        after = path.stat()
    except OSError:
        raise ToolError("media_read_failed", "A media file cannot be read consistently.") from None
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ToolError("media_changed", "Media changed while the backup was being created.")
    return after.st_size, digest.hexdigest()


def summarize_media(media_root: Path) -> MediaSummary:
    directories, files = _media_entries(media_root)
    aggregate = hashlib.sha256()
    total_bytes = 0
    for path in files:
        size, digest = _hash_media_file(path)
        total_bytes += size
        relative = path.relative_to(media_root).as_posix().encode("utf-8", "surrogateescape")
        aggregate.update(relative + b"\0" + bytes.fromhex(digest) + b"\n")
    return MediaSummary(
        file_count=len(files),
        directory_count=len(directories),
        total_bytes=total_bytes,
        sha256=aggregate.hexdigest(),
    )


def _normalize_tar_info(info: tarfile.TarInfo) -> tarfile.TarInfo:
    info.uid = 0
    info.gid = 0
    info.uname = ""
    info.gname = ""
    info.mode = 0o700 if info.isdir() else 0o600
    return info


def build_payload_archive(media_root: Path, database_dump: Path, destination: Path) -> MediaSummary:
    directories, files = _media_entries(media_root)
    aggregate = hashlib.sha256()
    total_bytes = 0
    try:
        with tarfile.open(destination, "w", format=tarfile.PAX_FORMAT) as archive:
            archive.add(database_dump, arcname="database.dump", recursive=False, filter=_normalize_tar_info)
            archive.add(media_root, arcname="media", recursive=False, filter=_normalize_tar_info)
            for directory in directories[1:]:
                archive.add(
                    directory,
                    arcname=f"media/{directory.relative_to(media_root).as_posix()}",
                    recursive=False,
                    filter=_normalize_tar_info,
                )
            for path in files:
                size, digest = _hash_media_file(path)
                total_bytes += size
                relative = path.relative_to(media_root).as_posix()
                aggregate.update(relative.encode("utf-8", "surrogateescape") + b"\0" + bytes.fromhex(digest) + b"\n")
                before = path.stat()
                archive.add(
                    path,
                    arcname=f"media/{relative}",
                    recursive=False,
                    filter=_normalize_tar_info,
                )
                after = path.stat()
                if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                    raise ToolError("media_changed", "Media changed while the backup was being created.")
    except ToolError:
        raise
    except (OSError, tarfile.TarError):
        raise ToolError("archive_creation_failed", "Database and media archive could not be created.") from None
    return MediaSummary(
        file_count=len(files),
        directory_count=len(directories),
        total_bytes=total_bytes,
        sha256=aggregate.hexdigest(),
    )


def _safe_member_parts(member: tarfile.TarInfo) -> tuple[str, ...]:
    name = member.name
    if name.startswith("/") or "\\" in name or PureWindowsPath(name).drive:
        raise ToolError("unsafe_archive", "Backup archive contains an unsafe path.")
    parts = tuple(name.rstrip("/").split("/"))
    if not parts or any(part in {"", ".", ".."} for part in parts):
        raise ToolError("unsafe_archive", "Backup archive contains an unsafe path.")
    return parts


def extract_payload_safely(payload: Path, destination: Path, manifest: dict[str, Any]) -> tuple[Path, Path]:
    media_description = manifest.get("media")
    database_description = manifest.get("database")
    if not isinstance(media_description, dict) or not isinstance(database_description, dict):
        raise ToolError("invalid_manifest", "Backup manifest content descriptions are invalid.")

    seen: set[str] = set()
    database_seen = False
    total_member_bytes = 0
    try:
        with tarfile.open(payload, "r:") as archive:
            members = archive.getmembers()
            expected_members = (
                int(media_description["file_count"])
                + int(media_description["directory_count"])
                + 1
            )
            if len(members) > expected_members:
                raise ToolError("invalid_archive", "Backup archive contains too many entries.")
            for member in members:
                parts = _safe_member_parts(member)
                normalized = "/".join(parts)
                if normalized in seen:
                    raise ToolError("invalid_archive", "Backup archive contains duplicate entries.")
                seen.add(normalized)
                if not (member.isdir() or member.isfile()) or member.issym() or member.islnk():
                    raise ToolError("unsafe_archive", "Backup archive contains a non-regular entry.")
                total_member_bytes += member.size
                if member.size < 0 or total_member_bytes > int(manifest["payload"]["plaintext_size"]):
                    raise ToolError("invalid_archive", "Backup archive member sizes are invalid.")
                if parts == ("database.dump",):
                    if not member.isfile() or database_seen:
                        raise ToolError("invalid_archive", "Backup archive database entry is invalid.")
                    database_seen = True
                elif parts[0] != "media" or (len(parts) == 1 and not member.isdir()):
                    raise ToolError("invalid_archive", "Backup archive contains an unexpected entry.")

            if not database_seen or "media" not in seen:
                raise ToolError("invalid_archive", "Backup archive is missing required content.")
            destination.mkdir(parents=True, exist_ok=True)
            for member in members:
                parts = _safe_member_parts(member)
                target = destination.joinpath(*parts)
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                    os.chmod(target, 0o700)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                source = archive.extractfile(member)
                if source is None:
                    raise ToolError("invalid_archive", "Backup archive file entry cannot be read.")
                with source, target.open("xb") as output_stream:
                    shutil.copyfileobj(source, output_stream, length=ENCRYPTION_CHUNK_SIZE)
                    output_stream.flush()
                    os.fsync(output_stream.fileno())
                os.chmod(target, 0o600)
    except ToolError:
        raise
    except (OSError, tarfile.TarError, KeyError, TypeError, ValueError):
        raise ToolError("invalid_archive", "Backup archive cannot be extracted safely.") from None

    database_dump = destination / "database.dump"
    media_root = destination / "media"
    if database_dump.stat().st_size != database_description.get("size"):
        raise ToolError("database_checksum_mismatch", "Restored database dump size does not match.")
    if not hmac.compare_digest(sha256_file(database_dump), str(database_description.get("sha256", ""))):
        raise ToolError("database_checksum_mismatch", "Restored database dump checksum does not match.")
    if summarize_media(media_root).as_dict() != media_description:
        raise ToolError("media_checksum_mismatch", "Restored media checksum does not match.")
    return database_dump, media_root


def unpack_bundle(bundle: Path, raw_key: bytes, staging_directory: Path) -> tuple[dict[str, Any], Path, Path]:
    manifest = verify_bundle_files(bundle, raw_key)
    payload_description = manifest["payload"]
    encrypted_payload = bundle / PAYLOAD_NAME
    plaintext_payload = staging_directory / "payload.tar"
    size, digest = decrypt_file(
        encrypted_payload,
        plaintext_payload,
        raw_key,
        expected_size=int(payload_description["plaintext_size"]),
    )
    if size != payload_description["plaintext_size"] or not hmac.compare_digest(
        digest, str(payload_description["plaintext_sha256"])
    ):
        raise ToolError("payload_checksum_mismatch", "Decrypted backup payload checksum does not match.")
    extracted = staging_directory / "extracted"
    database_dump, media_root = extract_payload_safely(plaintext_payload, extracted, manifest)
    return manifest, database_dump, media_root


def database_config_from_environment() -> dict[str, Any]:
    engine = os.getenv("DB_ENGINE", "postgres" if os.getenv("DJANGO_ENV") == "production" else "sqlite")
    if engine.strip().lower() != "postgres":
        raise ToolError("invalid_database", "Production backup and restore require PostgreSQL.")
    name = os.getenv("DB_NAME", "printservice").strip()
    user = os.getenv("DB_USER", "printservice").strip()
    if not name or not user:
        raise ToolError("invalid_database", "Database name and user are required.")
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": name,
        "USER": user,
        "PASSWORD": os.getenv("DB_PASSWORD", ""),
        "HOST": os.getenv("DB_HOST", "printservice-db").strip(),
        "PORT": os.getenv("DB_PORT", "5432").strip(),
    }


def _postgres_environment(db_config: dict[str, Any]) -> dict[str, str]:
    environment = os.environ.copy()
    password = db_config.get("PASSWORD")
    if password:
        environment["PGPASSWORD"] = str(password)
    else:
        environment.pop("PGPASSWORD", None)
    environment["PGCONNECT_TIMEOUT"] = os.getenv("DB_CONNECT_TIMEOUT", "10")
    if os.getenv("DB_SSLMODE"):
        environment["PGSSLMODE"] = os.environ["DB_SSLMODE"]
    return environment


def _postgres_command(executable: str, db_config: dict[str, Any], database: str | None = None) -> list[str]:
    command = [
        executable,
        "--host",
        str(db_config.get("HOST", "")),
        "--port",
        str(db_config.get("PORT", "5432")),
        "--username",
        str(db_config.get("USER", "")),
        "--dbname",
        str(database if database is not None else db_config.get("NAME", "")),
    ]
    return command


def _find_postgres_tool(name: str) -> str:
    executable = shutil.which(os.getenv(f"{name.upper()}_BIN", name))
    if not executable:
        raise ToolError("postgres_client_missing", f"Required PostgreSQL client tool {name} is unavailable.")
    return executable


def _run_postgres(command: list[str], db_config: dict[str, Any], *, timeout: int, code: str, message: str) -> str:
    try:
        completed = subprocess.run(
            command,
            env=_postgres_environment(db_config),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise ToolError(code, message) from None
    except OSError:
        raise ToolError(code, message) from None
    if completed.returncode != 0:
        raise ToolError(code, message)
    return completed.stdout


def _query_database(db_config: dict[str, Any], database: str, query: str, *, timeout: int) -> str:
    psql = _find_postgres_tool("psql")
    command = _postgres_command(psql, db_config, database) + ["-X", "-qAt", "-v", "ON_ERROR_STOP=1", "-c", query]
    return _run_postgres(
        command,
        db_config,
        timeout=timeout,
        code="database_query_failed",
        message="PostgreSQL metadata query failed.",
    )


def database_stats(db_config: dict[str, Any], *, database: str | None = None, timeout: int | None = None) -> dict[str, Any]:
    query = """
        SELECT json_build_object(
            'server_version', current_setting('server_version'),
            'table_count', (
                SELECT count(*) FROM information_schema.tables
                WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
            ),
            'migration_count', (SELECT count(*) FROM public.django_migrations),
            'financial_totals', json_build_object(
                'orders', (SELECT count(*) FROM public.orders_order),
                'order_subtotal_cents', (SELECT COALESCE(sum(subtotal), 0) FROM public.orders_order),
                'order_amount_paid_cents', (SELECT COALESCE(sum(amount_paid), 0) FROM public.orders_order),
                'payments', (SELECT count(*) FROM public.payments_payment),
                'paid_payment_cents', (
                    SELECT COALESCE(sum(amount), 0) FROM public.payments_payment WHERE status = 'paid'
                ),
                'sales_entries', (SELECT count(*) FROM public.payments_salesentry),
                'sales_payment_cents', (
                    SELECT COALESCE(sum(amount), 0) FROM public.payments_salesentry WHERE kind = 'payment'
                ),
                'sales_refund_cents', (
                    SELECT COALESCE(sum(amount), 0) FROM public.payments_salesentry WHERE kind = 'refund'
                )
            )
        );
    """
    output = _query_database(
        db_config,
        database or str(db_config["NAME"]),
        query,
        timeout=timeout or env_int("BACKUP_DB_TIMEOUT", 7200, minimum=30, maximum=86400),
    ).strip()
    try:
        stats = json.loads(output)
        if not isinstance(stats, dict):
            raise ValueError
        financial_totals = stats.get("financial_totals")
        if not isinstance(financial_totals, dict):
            raise ValueError
        return {
            "server_version": str(stats["server_version"]),
            "table_count": int(stats["table_count"]),
            "migration_count": int(stats["migration_count"]),
            "financial_totals": {name: int(value) for name, value in financial_totals.items()},
        }
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        raise ToolError("database_metadata_invalid", "PostgreSQL metadata response is invalid.") from None


def target_database_table_count(db_config: dict[str, Any], database: str, *, timeout: int | None = None) -> int:
    query = """
        SELECT count(*) FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'f', 'S');
    """
    output = _query_database(
        db_config,
        database,
        query,
        timeout=timeout or env_int("RESTORE_DB_TIMEOUT", 7200, minimum=30, maximum=86400),
    ).strip()
    try:
        return int(output)
    except ValueError:
        raise ToolError("database_metadata_invalid", "PostgreSQL target metadata response is invalid.") from None


def _major_version(value: str) -> int:
    match = re.search(r"(\d+)", value)
    if not match:
        raise ToolError("postgres_version_invalid", "PostgreSQL version cannot be determined.")
    return int(match.group(1))


def assert_pg_dump_version(server_version: str) -> None:
    pg_dump = _find_postgres_tool("pg_dump")
    output = _run_postgres(
        [pg_dump, "--version"],
        {},
        timeout=30,
        code="postgres_version_invalid",
        message="PostgreSQL dump client version cannot be determined.",
    )
    if _major_version(output) < _major_version(server_version):
        raise ToolError(
            "postgres_client_outdated",
            "pg_dump must be at least as new as the PostgreSQL server.",
        )


def run_pg_dump(database_dump: Path, db_config: dict[str, Any], *, timeout: int | None = None) -> None:
    pg_dump = _find_postgres_tool("pg_dump")
    command = _postgres_command(pg_dump, db_config) + [
        "--format=custom",
        "--compress=6",
        "--lock-wait-timeout=30s",
        "--file",
        str(database_dump),
    ]
    _run_postgres(
        command,
        db_config,
        timeout=timeout or env_int("BACKUP_DB_TIMEOUT", 7200, minimum=30, maximum=86400),
        code="database_dump_failed",
        message="PostgreSQL custom-format dump failed.",
    )
    try:
        with database_dump.open("rb") as stream:
            if stream.read(5) != b"PGDMP":
                raise ToolError("database_dump_invalid", "PostgreSQL dump file format is invalid.")
        os.chmod(database_dump, 0o600)
    except OSError:
        raise ToolError("database_dump_invalid", "PostgreSQL dump file cannot be verified.") from None


def run_pg_restore(database_dump: Path, db_config: dict[str, Any], database: str, *, timeout: int | None = None) -> None:
    pg_restore = _find_postgres_tool("pg_restore")
    command = _postgres_command(pg_restore, db_config, database) + [
        "--exit-on-error",
        "--single-transaction",
        "--no-owner",
        "--no-privileges",
        str(database_dump),
    ]
    _run_postgres(
        command,
        db_config,
        timeout=timeout or env_int("RESTORE_DB_TIMEOUT", 7200, minimum=30, maximum=86400),
        code="database_restore_failed",
        message="PostgreSQL restore failed; the target database was not partially committed.",
    )


def backup_id(now: datetime, identifier: str | None = None) -> str:
    suffix = identifier or uuid.uuid4().hex[:8]
    if not re.fullmatch(r"[0-9a-f]{8}", suffix):
        raise ToolError("invalid_backup_id", "Backup identifier must be eight lowercase hex characters.")
    return f"{BUNDLE_PREFIX}{now.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{suffix}"


def copy_to_offsite(bundle: Path, destination: Path, raw_key: bytes) -> Path:
    source_resolved = bundle.resolve()
    destination_resolved = destination.resolve()
    if (
        source_resolved == destination_resolved
        or source_resolved in destination_resolved.parents
        or destination_resolved in source_resolved.parents
    ):
        raise ToolError("invalid_offsite_destination", "Offsite destination must be separate from local backups.")
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / bundle.name
    if target.exists() or target.is_symlink():
        raise ToolError("offsite_copy_failed", "Offsite backup destination already contains this bundle.")
    try:
        shutil.copytree(bundle, target)
        verify_bundle_files(target, raw_key)
        fsync_directory(target)
        fsync_directory(destination)
    except ToolError:
        shutil.rmtree(target, ignore_errors=True)
        raise
    except OSError:
        shutil.rmtree(target, ignore_errors=True)
        raise ToolError("offsite_copy_failed", "Encrypted backup could not be copied offsite.") from None
    return target


def enforce_retention(
    output_directory: Path,
    raw_key: bytes,
    *,
    retention_days: int,
    minimum_keep: int,
    now: datetime,
) -> tuple[list[str], int]:
    if retention_days < 1 or minimum_keep < 1:
        raise ToolError("invalid_retention", "Retention days and minimum keep must be positive.")
    cutoff = now.astimezone(timezone.utc) - timedelta(days=retention_days)
    candidates: list[tuple[datetime, Path]] = []
    invalid_candidates = 0
    for child in output_directory.iterdir():
        if child.is_symlink() or not child.is_dir() or not BUNDLE_RE.fullmatch(child.name):
            continue
        try:
            manifest = verify_bundle_files(child, raw_key)
            candidates.append((parse_utc(manifest["created_at"]), child))
        except ToolError:
            invalid_candidates += 1
    candidates.sort(key=lambda item: (item[0], item[1].name), reverse=True)
    deleted: list[str] = []
    for created_at, child in candidates[minimum_keep:]:
        if created_at >= cutoff:
            continue
        try:
            shutil.rmtree(child)
            deleted.append(child.name)
        except OSError:
            raise ToolError("retention_failed", "An expired local backup could not be removed.") from None
    if deleted:
        fsync_directory(output_directory)
    return deleted, invalid_candidates


def send_failure_alert(event: dict[str, Any]) -> bool:
    url = os.getenv("BACKUP_ALERT_WEBHOOK_URL", "").strip()
    if not url:
        return False
    request = Request(
        url,
        data=canonical_json(event),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            response.read(1024)
        return True
    except Exception:
        print(
            json.dumps(
                {"status": "alert_failed", "message": "Backup failure webhook could not be reached."},
                sort_keys=True,
            ),
            file=sys.stderr,
        )
        return False


def emit_result(result: dict[str, Any], *, error: bool = False) -> None:
    print(json.dumps(result, sort_keys=True), file=sys.stderr if error else sys.stdout)


def cleanup_temporary_directory(path: Path | None) -> None:
    if path is not None and path.exists():
        shutil.rmtree(path, ignore_errors=True)
