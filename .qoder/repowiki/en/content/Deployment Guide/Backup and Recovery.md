# Backup and Recovery

<cite>
**Referenced Files in This Document**
- [docker-compose.yml](file://docker-compose.yml)
- [backup.py](file://backend/tools/backup.py)
- [backup_common.py](file://backend/tools/backup_common.py)
- [restore.py](file://backend/tools/restore.py)
- [run_backup.sh](file://backend/tools/run_backup.sh)
- [settings.py](file://backend/print_service/settings.py)
- [manage.py](file://backend/manage.py)
- [SETUP.md](file://SETUP.md)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Dependency Analysis](#dependency-analysis)
7. [Performance Considerations](#performance-considerations)
8. [Troubleshooting Guide](#troubleshooting-guide)
9. [Conclusion](#conclusion)
10. [Appendices](#appendices)

## Introduction
This document explains the backup and recovery system for the printing service. It covers automated backups, database snapshots, media archiving, encryption, retention, verification, and recovery procedures. The built-in backup tool creates an encrypted bundle containing a PostgreSQL custom-format dump and a verified media archive, copies it to an offsite destination, and enforces retention. A companion restore tool verifies and restores bundles into disposable staging targets before any production changes.

## Project Structure
The backup and recovery functionality is implemented as standalone Python tools under `backend/tools`, orchestrated by Docker Compose and a host wrapper script.

```mermaid
graph TB
subgraph "Host"
Wrapper["run_backup.sh"]
end
subgraph "Docker Compose Stack"
Backend["printservice-backend"]
Worker["printservice-worker"]
Beat["printservice-beat"]
DB["printservice-db (PostgreSQL)"]
Redis["printservice-redis"]
BackupSvc["printservice-backup"]
end
subgraph "Volumes"
MediaVol["printservice-media"]
LocalBackups["printservice-backups"]
OffsiteVol["printservice-backups-offsite"]
RestoreMedia["printservice-restore-media"]
end
Wrapper --> BackupSvc
BackupSvc --> DB
BackupSvc --> MediaVol
BackupSvc --> LocalBackups
BackupSvc --> OffsiteVol
Backend --> DB
Backend --> MediaVol
Worker --> DB
Worker --> MediaVol
Beat --> DB
```

**Diagram sources**
- [docker-compose.yml:91-231](file://docker-compose.yml#L91-L231)
- [docker-compose.yml:263-310](file://docker-compose.yml#L263-L310)

**Section sources**
- [docker-compose.yml:91-231](file://docker-compose.yml#L91-L231)
- [docker-compose.yml:263-310](file://docker-compose.yml#L263-L310)
- [run_backup.sh:1-39](file://backend/tools/run_backup.sh#L1-L39)

## Core Components
- Automated backup entrypoint: `tools/backup.py`
- Shared primitives: `tools/backup_common.py`
- Restore and verify entrypoint: `tools/restore.py`
- Host orchestration: `backend/tools/run_backup.sh`
- Container orchestration: `docker-compose.yml`
- Runtime configuration: `backend/print_service/settings.py`

Key responsibilities:
- Create a consistent snapshot of PostgreSQL and media files.
- Encrypt the payload with AES-256-GCM using a 32-byte base64 key.
- Generate and seal a signed manifest describing sizes, checksums, and metadata.
- Copy the bundle to an offsite destination and enforce retention.
- Verify or restore bundles into disposable staging targets.

**Section sources**
- [backup.py:1-251](file://backend/tools/backup.py#L1-L251)
- [backup_common.py:1-894](file://backend/tools/backup_common.py#L1-L894)
- [restore.py:1-200](file://backend/tools/restore.py#L1-L200)
- [run_backup.sh:1-39](file://backend/tools/run_backup.sh#L1-L39)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:168-176](file://backend/print_service/settings.py#L168-L176)

## Architecture Overview
The backup workflow stops application writers, captures a consistent database snapshot, archives media, encrypts the payload, writes a sealed manifest, copies to offsite storage, and applies retention. The restore workflow validates every artifact, decrypts, extracts safely, and optionally restores into a new staging database and media directory.

```mermaid
sequenceDiagram
participant Operator as "Operator"
participant Wrapper as "run_backup.sh"
participant Compose as "docker-compose"
participant Backup as "tools/backup.py"
participant Common as "tools/backup_common.py"
participant DB as "PostgreSQL"
participant Media as "Media Volume"
participant Offsite as "Offsite Volume"
Operator->>Wrapper : Run backup
Wrapper->>Compose : Stop backend/worker/beat
Wrapper->>Compose : Start printservice-backup
Compose->>Backup : Execute backup command
Backup->>Common : Load encryption key
Backup->>DB : Query stats and run pg_dump
DB-->>Backup : Database dump file
Backup->>Media : Build payload archive
Media-->>Backup : Plaintext payload.tar
Backup->>Common : Encrypt payload
Common-->>Backup : Encrypted payload.tar.enc
Backup->>Common : Seal manifest
Backup->>Offsite : Copy bundle and verify
Backup->>Common : Enforce retention
Backup-->>Operator : JSON result
Wrapper->>Compose : Restart backend/worker/beat
```

**Diagram sources**
- [run_backup.sh:1-39](file://backend/tools/run_backup.sh#L1-L39)
- [docker-compose.yml:197-231](file://docker-compose.yml#L197-L231)
- [backup.py:43-166](file://backend/tools/backup.py#L43-L166)
- [backup_common.py:270-354](file://backend/tools/backup_common.py#L270-L354)
- [backup_common.py:430-469](file://backend/tools/backup_common.py#L430-L469)
- [backup_common.py:800-823](file://backend/tools/backup_common.py#L800-L823)
- [backup_common.py:826-859](file://backend/tools/backup_common.py#L826-L859)

## Detailed Component Analysis

### Backup Tool (`tools/backup.py`)
- Parses arguments and environment variables for output directory, offsite destination, retention, and minimum keep.
- Loads Django runtime configuration to obtain media root and database settings.
- Validates that PostgreSQL is configured and that local/offsite paths are separate from each other and from media.
- Creates a timestamped bundle identity, runs `pg_dump`, builds a tar payload including the database dump and media, encrypts the payload, seals the manifest, renames staging atomically, copies to offsite, and enforces retention.
- Emits structured JSON results and failure alerts on errors.

```mermaid
flowchart TD
Start(["Start backup"]) --> ParseArgs["Parse CLI and env"]
ParseArgs --> LoadConfig["Load Django config<br/>media_root + db_config"]
LoadConfig --> ValidatePaths{"Local/offsite/media<br/>paths valid?"}
ValidatePaths --> |No| Fail["Emit failure alert"]
ValidatePaths --> |Yes| DumpDB["Run pg_dump"]
DumpDB --> ArchiveMedia["Build payload.tar"]
ArchiveMedia --> Encrypt["Encrypt payload.tar.enc"]
Encrypt --> Manifest["Seal manifest.json"]
Manifest --> Offsite["Copy to offsite and verify"]
Offsite --> Retention["Enforce retention policy"]
Retention --> Result["Emit success result"]
Fail --> End(["Exit"])
Result --> End
```

**Diagram sources**
- [backup.py:181-251](file://backend/tools/backup.py#L181-L251)
- [backup.py:43-166](file://backend/tools/backup.py#L43-L166)
- [backup_common.py:749-772](file://backend/tools/backup_common.py#L749-L772)
- [backup_common.py:430-469](file://backend/tools/backup_common.py#L430-L469)
- [backup_common.py:270-354](file://backend/tools/backup_common.py#L270-L354)
- [backup_common.py:826-859](file://backend/tools/backup_common.py#L826-L859)

**Section sources**
- [backup.py:1-251](file://backend/tools/backup.py#L1-L251)

### Shared Backup Primitives (`tools/backup_common.py`)
- Encryption: AES-256-GCM streaming with a 32-byte base64 key; derives separate keys for payload and manifest HMAC.
- Manifest: Canonical JSON, HMAC signature, format/version checks, size and checksum validation.
- Payload: PAX tar archive containing `database.dump` and `media`; safe extraction with path validation and duplicate protection.
- Database: Uses `pg_dump`/`pg_restore` with custom format, version checks, timeouts, and SQL queries for metadata and financial totals.
- Retention: Deletes expired bundles while preserving a minimum number of recent backups.
- Offsite copy: Verifies integrity after copying and fsyncs directories.

```mermaid
classDiagram
class BackupCommon {
+load_encryption_key() bytes
+derive_keys(raw_key) tuple
+encrypt_file(source, dest, raw_key)
+decrypt_file(source, dest, raw_key, expected_size)
+build_payload_archive(media_root, database_dump, destination)
+extract_payload_safely(payload, destination, manifest)
+run_pg_dump(database_dump, db_config, timeout)
+run_pg_restore(database_dump, db_config, database, timeout)
+verify_bundle_files(bundle, raw_key)
+enforce_retention(output_directory, raw_key, retention_days, minimum_keep, now)
+copy_to_offsite(bundle, destination, raw_key)
}
```

**Diagram sources**
- [backup_common.py:111-149](file://backend/tools/backup_common.py#L111-L149)
- [backup_common.py:270-354](file://backend/tools/backup_common.py#L270-L354)
- [backup_common.py:430-469](file://backend/tools/backup_common.py#L430-L469)
- [backup_common.py:482-551](file://backend/tools/backup_common.py#L482-L551)
- [backup_common.py:749-789](file://backend/tools/backup_common.py#L749-L789)
- [backup_common.py:800-823](file://backend/tools/backup_common.py#L800-L823)
- [backup_common.py:826-859](file://backend/tools/backup_common.py#L826-L859)

**Section sources**
- [backup_common.py:1-894](file://backend/tools/backup_common.py#L1-L894)

### Restore Tool (`tools/restore.py`)
- Accepts a bundle path or its manifest, optional verify-only mode, target database name, media directory, and staging parent.
- Unpacks and verifies the bundle, then either reports verification results or performs a staged restore into a disposable database and empty media directory.
- Refuses to restore into the source database or a non-empty target.
- Restores via `pg_restore` in a single transaction, verifies table/migration counts and financial totals, installs media atomically, and re-verifies media checksums.

```mermaid
sequenceDiagram
participant Operator as "Operator"
participant Restore as "tools/restore.py"
participant Common as "tools/backup_common.py"
participant DB as "PostgreSQL"
participant Media as "Restore Media Dir"
Operator->>Restore : --verify-only or --database-name + --media-dir
Restore->>Common : Load manifest and unpack bundle
alt Verify only
Common-->>Restore : Verified artifacts
Restore-->>Operator : Verification result
else Full restore
Restore->>DB : pg_restore into new database
DB-->>Restore : Restored schema/data
Restore->>Common : Verify restored stats vs manifest
Restore->>Media : Install verified media atomically
Media-->>Restore : Installed media
Restore-->>Operator : Restore result
end
```

**Diagram sources**
- [restore.py:32-132](file://backend/tools/restore.py#L32-L132)
- [restore.py:135-200](file://backend/tools/restore.py#L135-L200)
- [backup_common.py:554-571](file://backend/tools/backup_common.py#L554-L571)
- [backup_common.py:774-789](file://backend/tools/backup_common.py#L774-L789)

**Section sources**
- [restore.py:1-200](file://backend/tools/restore.py#L1-L200)

### Host Orchestration (`backend/tools/run_backup.sh`)
- Ensures PostgreSQL is running.
- Stops backend, worker, and beat containers to obtain a consistent snapshot.
- Runs the backup service container once and restarts writers afterward, even if the backup fails.

**Section sources**
- [run_backup.sh:1-39](file://backend/tools/run_backup.sh#L1-L39)

### Container Orchestration (`docker-compose.yml`)
- Defines services: backend, worker, beat, backup, frontend, postgres, redis.
- Backup service mounts media read-only, local backups volume, offsite volume, and restore media volume.
- Environment variables include encryption key options, output directory, offsite destination, retention days, minimum keep, alert webhook URL, and restore staging directory.
- Healthchecks ensure dependencies are healthy before backup starts.

**Section sources**
- [docker-compose.yml:91-231](file://docker-compose.yml#L91-L231)
- [docker-compose.yml:263-310](file://docker-compose.yml#L263-L310)

### Runtime Configuration (`backend/print_service/settings.py`)
- Database engine selection defaults to PostgreSQL in production; SQLite is supported for development.
- Media root is configurable via `MEDIA_ROOT`.
- Celery schedules include maintenance tasks but do not perform backups directly; backups are triggered externally.

**Section sources**
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:168-176](file://backend/print_service/settings.py#L168-L176)

## Dependency Analysis
- Backup depends on:
  - PostgreSQL client tools (`pg_dump`, `psql`, `pg_restore`).
  - Django runtime to resolve media root and database settings.
  - Docker volumes for media, local backups, and offsite backups.
- Restore depends on:
  - Same PostgreSQL client tools.
  - A disposable target database and empty media directory.
  - The same encryption key used at backup time.

```mermaid
graph LR
BackupPy["backup.py"] --> Common["backup_common.py"]
RestorePy["restore.py"] --> Common
Common --> PGTools["pg_dump / psql / pg_restore"]
BackupPy --> Settings["settings.py"]
RestorePy --> Settings
BackupPy --> Volumes["Volumes: media, backups, offsite"]
RestorePy --> Volumes
```

**Diagram sources**
- [backup.py:1-251](file://backend/tools/backup.py#L1-L251)
- [restore.py:1-200](file://backend/tools/restore.py#L1-L200)
- [backup_common.py:574-603](file://backend/tools/backup_common.py#L574-L603)
- [backup_common.py:749-789](file://backend/tools/backup_common.py#L749-L789)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)

**Section sources**
- [backup.py:1-251](file://backend/tools/backup.py#L1-L251)
- [restore.py:1-200](file://backend/tools/restore.py#L1-L200)
- [backup_common.py:574-603](file://backend/tools/backup_common.py#L574-L603)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)

## Performance Considerations
- Use PostgreSQL custom-format dumps with compression level 6 for efficient I/O and smaller payloads.
- Streaming encryption uses 1 MB chunks to balance memory usage and throughput.
- Retention enforcement scans and sorts bundles; keep retention windows reasonable to limit overhead.
- Large media sets increase archive creation time; consider excluding transient staging data where appropriate.
- Timeouts for database operations are configurable; tune `BACKUP_DB_TIMEOUT` and `RESTORE_DB_TIMEOUT` for large datasets.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Missing offsite destination: The backup requires an offsite destination to meet RPO. Configure `BACKUP_OFFSITE_DESTINATION`.
- Invalid encryption key: Provide exactly one of `BACKUP_ENCRYPTION_KEY` or `BACKUP_ENCRYPTION_KEY_FILE`, both base64-encoded and decoding to 32 bytes.
- PostgreSQL client missing: Ensure `pg_dump`, `psql`, and `pg_restore` are available in the backup container PATH.
- Outdated pg_dump: The client must be at least as new as the server version.
- Path conflicts: Local backups, offsite destination, and media root must be distinct and not nested within each other.
- Target database not empty: Restore refuses non-empty target databases; use a fresh staging database.
- Checksum mismatches: Verify the correct encryption key and intact bundle files.

Operational tips:
- Always run `--verify-only` first when testing a bundle.
- Store `FIELD_ENCRYPTION_KEY` and `BACKUP_ENCRYPTION_KEY` in a secret vault.
- Schedule daily backups and verify the newest offsite bundle is under 26 hours old.
- Assign a restore owner and complete quarterly restore drills.

**Section sources**
- [backup.py:191-251](file://backend/tools/backup.py#L191-L251)
- [backup_common.py:115-140](file://backend/tools/backup_common.py#L115-L140)
- [backup_common.py:733-746](file://backend/tools/backup_common.py#L733-L746)
- [backup_common.py:800-823](file://backend/tools/backup_common.py#L800-L823)
- [restore.py:54-132](file://backend/tools/restore.py#L54-L132)
- [SETUP.md:617-653](file://SETUP.md#L617-L653)

## Conclusion
The printing service provides a robust, encrypted, and verifiable backup and recovery system. Backups capture a consistent snapshot of PostgreSQL and media, produce a signed manifest, copy securely to offsite storage, and enforce retention. Restores validate every artifact and operate against disposable targets to protect production state. Operators should schedule regular backups, store encryption keys securely, test restoration regularly, and monitor alerts for failures.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Automated Backup Procedures
- Use the host wrapper to stop writers, create a consistent backup, and restart services automatically.
- Alternatively, run the backup service profile directly when writers are already stopped.

Steps:
1. Ensure `.env` contains required variables, including `BACKUP_ENCRYPTION_KEY` or `BACKUP_ENCRYPTION_KEY_FILE`, `BACKUP_OUTPUT_DIR`, `BACKUP_OFFSITE_DESTINATION`, `BACKUP_RETENTION_DAYS`, and `BACKUP_MIN_KEEP`.
2. Run the host wrapper from the repository root.
3. Review the JSON result for `status`, `backup_id`, sizes, and retention actions.

**Section sources**
- [run_backup.sh:1-39](file://backend/tools/run_backup.sh#L1-L39)
- [docker-compose.yml:197-231](file://docker-compose.yml#L197-L231)
- [backup.py:181-251](file://backend/tools/backup.py#L181-L251)

### Database Snapshots
- Backups use PostgreSQL custom-format dumps with compression and lock-wait timeout.
- Metadata includes server version, table count, migration count, and financial totals.

**Section sources**
- [backup_common.py:658-705](file://backend/tools/backup_common.py#L658-L705)
- [backup_common.py:749-772](file://backend/tools/backup_common.py#L749-L772)

### Media File Archiving
- Media is archived into a PAX tar alongside the database dump.
- Entries are validated for safety, duplicates, and sizes; per-file checksums are aggregated into a manifest-level hash.

**Section sources**
- [backup_common.py:357-419](file://backend/tools/backup_common.py#L357-L419)
- [backup_common.py:430-469](file://backend/tools/backup_common.py#L430-L469)
- [backup_common.py:482-551](file://backend/tools/backup_common.py#L482-L551)

### Offsite Storage Configuration
- Offsite destination must be separate from local backups and media.
- Copies are verified immediately after transfer and fsynced.

**Section sources**
- [backup_common.py:800-823](file://backend/tools/backup_common.py#L800-L823)

### Backup Encryption
- Payload is encrypted with AES-256-GCM using a derived key from a 32-byte base64 input.
- Manifest is HMAC-signed; both payload and manifest checksums are recorded.

**Section sources**
- [backup_common.py:111-149](file://backend/tools/backup_common.py#L111-L149)
- [backup_common.py:270-354](file://backend/tools/backup_common.py#L270-L354)
- [backup_common.py:183-196](file://backend/tools/backup_common.py#L183-L196)

### Retention Policies
- Retention deletes expired bundles while preserving a minimum number of recent backups.
- Invalid candidates are counted without deletion.

**Section sources**
- [backup_common.py:826-859](file://backend/tools/backup_common.py#L826-L859)

### Verification Procedures
- Use `--verify-only` to validate a bundle without restoring.
- Verification checks manifest integrity, payload size and checksum, archive structure, and extracted content hashes.

**Section sources**
- [restore.py:135-200](file://backend/tools/restore.py#L135-L200)
- [backup_common.py:225-267](file://backend/tools/backup_common.py#L225-L267)
- [backup_common.py:482-551](file://backend/tools/backup_common.py#L482-L551)

### Step-by-Step Recovery Processes
- Verify-only: Confirm bundle integrity and contents.
- Staged restore: Restore into a new database and empty media directory, then verify restored statistics and media checksums.
- Production cutover: After successful staged restore, update application configuration to point to the restored database and media directory.

**Section sources**
- [restore.py:54-132](file://backend/tools/restore.py#L54-L132)

### Disaster Recovery Planning
- Maintain at least one offsite copy per day.
- Keep retention days and minimum keep aligned with compliance requirements.
- Store encryption keys in a secure vault and rotate independently from application secrets.
- Conduct quarterly restore drills and record outcomes.

**Section sources**
- [SETUP.md:617-653](file://SETUP.md#L617-L653)

### Testing Backup Integrity
- Run `--verify-only` against the latest bundle.
- Compare reported sizes and checksums with expectations.
- Perform a full staged restore to a disposable database and media directory.

**Section sources**
- [restore.py:135-200](file://backend/tools/restore.py#L135-L200)

### Incremental Backups and Point-in-Time Recovery
- Current implementation produces full backups only.
- For point-in-time recovery, combine full backups with external WAL archiving and continuous replication strategies outside this toolset.

[No sources needed since this section provides general guidance]

### Cross-Platform Compatibility Considerations
- Tools rely on POSIX-style paths and standard utilities; Windows users should run them inside the provided Docker environment.
- Media and bundle paths are normalized; avoid symlinks and unsafe entries during archive creation and extraction.

**Section sources**
- [backup_common.py:357-419](file://backend/tools/backup_common.py#L357-L419)
- [backup_common.py:482-551](file://backend/tools/backup_common.py#L482-L551)