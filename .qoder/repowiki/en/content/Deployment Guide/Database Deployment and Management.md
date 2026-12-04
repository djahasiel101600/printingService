# Database Deployment and Management

<cite>
**Referenced Files in This Document**
- [docker-compose.yml](file://docker-compose.yml)
- [settings.py](file://backend/print_service/settings.py)
- [SETUP.md](file://SETUP.md)
- [backup.py](file://backend/tools/backup.py)
- [restore.py](file://backend/tools/restore.py)
- [backup_common.py](file://backend/tools/backup_common.py)
- [0004_alter_user_options_user_user_role_joined_idx.py](file://backend/apps/accounts/migrations/0004_alter_user_options_user_user_role_joined_idx.py)
- [0005_user_email_verified_user_email_verified_at_and_more.py](file://backend/apps/accounts/migrations/0005_user_email_verified_user_email_verified_at_and_more.py)
- [activitylog_initial_migration.py](file://backend/apps/activitylog/migrations/0001_initial.py)
- [catalogue_initial_migration.py](file://backend/apps/catalogue/migrations/0001_initial.py)
- [notifications_initial_migration.py](file://backend/apps/notifications/migrations/0001_initial.py)
- [notifications_lease_migration.py](file://backend/apps/notifications/migrations/0002_emailoutbox_lease_expires_at_emailoutbox_lease_token_and_more.py)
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

## Introduction
This document provides production-grade database deployment and management guidance for the PostgreSQL-backed Print Service. It covers initialization, migration execution, backup and restore workflows, connection pooling, indexing strategies, query optimization, schema versioning, rollback procedures, disaster recovery planning, security, permissions, and monitoring. The guidance is grounded in the repository’s Docker Compose stack, Django settings, migration files, and dedicated backup and restore tools.

## Project Structure
The database layer is configured through environment-driven Django settings and orchestrated by a Docker Compose stack that includes PostgreSQL, Redis, backend services, workers, and scheduled tasks. Backup and restore operations are implemented as Python tools that use `pg_dump` and `pg_restore`, with strong encryption, manifest verification, and media integrity checks.

```mermaid
graph TB
A["Docker Compose Stack"] --> B["PostgreSQL Service"]
A --> C["Redis Service"]
A --> D["Backend Service"]
A --> E["Celery Worker"]
A --> F["Celery Beat"]
D --> G["Django Settings"]
G --> H["PostgreSQL Connection"]
D --> I["Backup Tool"]
D --> J["Restore Tool"]
I --> K["pg_dump"]
J --> L["pg_restore"]
I --> M["Encrypted Payload"]
J --> N["Verified Bundle"]
```

**Diagram sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [backup.py:43-165](file://backend/tools/backup.py#L43-L165)
- [restore.py:54-132](file://backend/tools/restore.py#L54-L132)
- [backup_common.py:749-789](file://backend/tools/backup_common.py#L749-L789)

**Section sources**
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)
- [settings.py:1-428](file://backend/print_service/settings.py#L1-L428)

## Core Components
- PostgreSQL service managed by Docker Compose with health checks and persistent volumes.
- Django database configuration selects PostgreSQL in production and supports connection timeouts and max age.
- Migration system driven by Django migrations across apps such as accounts, catalogue, activity log, and notifications.
- Backup tool creates encrypted bundles containing a PostgreSQL custom-format dump and media archive, verifies checksums, enforces retention, and copies to offsite storage.
- Restore tool validates manifests, decrypts payloads, restores into an empty staging database, verifies table counts and financial totals, and installs media atomically.

**Section sources**
- [docker-compose.yml:263-280](file://docker-compose.yml#L263-L280)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [backup.py:43-165](file://backend/tools/backup.py#L43-L165)
- [restore.py:54-132](file://backend/tools/restore.py#L54-L132)
- [backup_common.py:658-789](file://backend/tools/backup_common.py#L658-L789)

## Architecture Overview
The production stack deploys PostgreSQL alongside Redis, backend, worker, and beat services. Django reads database credentials from environment variables and configures connection parameters. Backup and restore tools integrate with PostgreSQL client utilities and enforce strict integrity checks.

```mermaid
sequenceDiagram
participant Operator as "Operator"
participant Compose as "Docker Compose"
participant DB as "PostgreSQL"
participant Backend as "Django Backend"
participant BackupTool as "Backup Tool"
participant RestoreTool as "Restore Tool"
Operator->>Compose : "Start services"
Compose->>DB : "Initialize container and healthcheck"
Compose->>Backend : "Run migrations on startup"
Backend->>DB : "Connect using DB_* env vars"
Operator->>BackupTool : "Create encrypted bundle"
BackupTool->>DB : "Run pg_dump (custom format)"
BackupTool->>BackupTool : "Encrypt payload and seal manifest"
Operator->>RestoreTool : "Verify or restore bundle"
RestoreTool->>DB : "Run pg_restore into staging database"
RestoreTool->>RestoreTool : "Verify tables, migrations, financial totals"
```

**Diagram sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [backup.py:43-165](file://backend/tools/backup.py#L43-L165)
- [restore.py:54-132](file://backend/tools/restore.py#L54-L132)
- [backup_common.py:749-789](file://backend/tools/backup_common.py#L749-L789)

## Detailed Component Analysis

### Database Initialization and Migration Execution
- PostgreSQL is defined as a service with health checks and persistent volume.
- Django settings select PostgreSQL when `DB_ENGINE=postgres` and read `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`.
- Migrations are applied via Django; the setup guide documents running `python manage.py migrate` and seeding demo data.
- Schema versioning is tracked by per-app migrations under each app’s `migrations` directory.

```mermaid
flowchart TD
Start(["Service Startup"]) --> CheckEnv["Read DB_* Environment Variables"]
CheckEnv --> SelectEngine{"DB_ENGINE == postgres?"}
SelectEngine --> |Yes| UsePG["Configure PostgreSQL DATABASES"]
SelectEngine --> |No| UseSQLite["Configure SQLite DATABASES"]
UsePG --> RunMigrations["Apply Django Migrations"]
UseSQLite --> RunMigrations
RunMigrations --> SeedData["Optional Seed Demo Data"]
SeedData --> Ready(["Database Ready"])
```

**Diagram sources**
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [SETUP.md:223-245](file://SETUP.md#L223-L245)

**Section sources**
- [docker-compose.yml:263-280](file://docker-compose.yml#L263-L280)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [SETUP.md:223-245](file://SETUP.md#L223-L245)

### Backup Strategy
- The backup tool requires PostgreSQL and produces an encrypted bundle containing a custom-format database dump and a media archive.
- Encryption uses AES-256-GCM with chunked processing and HMAC-sealed manifest.
- Retention policy enforces maximum days and minimum keep count; invalid candidates are reported.
- Offsite destination must be separate from local backups and media root.

```mermaid
flowchart TD
Init(["Backup Init"]) --> Validate["Validate DB Engine and Paths"]
Validate --> Dump["Run pg_dump (custom format)"]
Dump --> Archive["Build Payload Archive (database + media)"]
Archive --> Encrypt["Encrypt Payload (AES-256-GCM)"]
Encrypt --> Manifest["Seal Manifest with HMAC"]
Manifest --> CopyOffsite["Copy Bundle Offsite"]
CopyOffsite --> Retention["Enforce Retention Policy"]
Retention --> Result(["Backup Complete"])
```

**Diagram sources**
- [backup.py:43-165](file://backend/tools/backup.py#L43-L165)
- [backup_common.py:270-292](file://backend/tools/backup_common.py#L270-L292)
- [backup_common.py:430-469](file://backend/tools/backup_common.py#L430-L469)
- [backup_common.py:749-789](file://backend/tools/backup_common.py#L749-L789)

**Section sources**
- [backup.py:43-165](file://backend/tools/backup.py#L43-L165)
- [backup_common.py:270-292](file://backend/tools/backup_common.py#L270-L292)
- [backup_common.py:430-469](file://backend/tools/backup_common.py#L430-L469)
- [backup_common.py:749-789](file://backend/tools/backup_common.py#L749-L789)

### Restore Procedure and Rollback
- Restore validates the bundle manifest, decrypts the payload, and extracts safe members.
- Restoration targets must be empty; the tool refuses to target the source database.
- After restoring, it verifies table count, migration count, and financial totals against the manifest.
- Media installation is atomic and verified against the manifest checksum.

```mermaid
flowchart TD
Start(["Restore Init"]) --> VerifyBundle["Load and Verify Manifest"]
VerifyBundle --> DecryptPayload["Decrypt Payload"]
DecryptPayload --> Extract["Extract Database Dump and Media"]
Extract --> CheckTarget{"Target Empty?"}
CheckTarget --> |No| Abort["Abort Restore"]
CheckTarget --> |Yes| RestoreDB["Run pg_restore (single transaction)"]
RestoreDB --> VerifyStats["Verify Tables, Migrations, Financial Totals"]
VerifyStats --> InstallMedia["Install Media Atomically"]
InstallMedia --> VerifyMedia["Verify Media Checksum"]
VerifyMedia --> Done(["Restore Complete"])
```

**Diagram sources**
- [restore.py:54-132](file://backend/tools/restore.py#L54-L132)
- [backup_common.py:554-571](file://backend/tools/backup_common.py#L554-L571)
- [backup_common.py:774-789](file://backend/tools/backup_common.py#L774-L789)

**Section sources**
- [restore.py:54-132](file://backend/tools/restore.py#L54-L132)
- [backup_common.py:554-571](file://backend/tools/backup_common.py#L554-L571)
- [backup_common.py:774-789](file://backend/tools/backup_common.py#L774-L789)

### Connection Pooling and Performance Tuning
- Django sets `CONN_MAX_AGE` and `connect_timeout` for PostgreSQL connections.
- Production logging avoids raw SQL logs; operational metrics and structured logs are preferred.
- Celery task limits and retry behavior protect long-running upload tasks.

```mermaid
classDiagram
class DjangoSettings {
+CONN_MAX_AGE
+connect_timeout
+LOG_LEVEL
+LOG_FORMAT
}
class PostgreSQLConnection {
+host
+port
+user
+password
+dbname
}
DjangoSettings --> PostgreSQLConnection : "configures"
```

**Diagram sources**
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:381-425](file://backend/print_service/settings.py#L381-L425)

**Section sources**
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:381-425](file://backend/print_service/settings.py#L381-L425)

### Indexing Strategies
- Accounts app defines composite indexes for role and join date, plus email verification indexes.
- Activity log indexes action, object type, request ID, and created timestamp.
- Catalogue app defines active ordering and category indexes.
- Notifications app indexes status and retry scheduling fields.

```mermaid
erDiagram
ACCOUNTS_USER {
string role
datetime date_joined
uuid id PK
}
ACTIVITY_LOG {
string action
string object_type
string request_id
datetime created_at
}
CATALOGUE_PRODUCT {
boolean is_active
int display_order
string name
string category
}
NOTIFICATIONS_EMAILOUTBOX {
string status
datetime next_retry_at
datetime lease_expires_at
}
ACCOUNTS_USER ||--o{ ACTIVITY_LOG : "logs actions"
CATALOGUE_PRODUCT ||--o{ ACTIVITY_LOG : "referenced objects"
NOTIFICATIONS_EMAILOUTBOX ||--o{ ACTIVITY_LOG : "related events"
```

**Diagram sources**
- [0004_alter_user_options_user_user_role_joined_idx.py:14-16](file://backend/apps/accounts/migrations/0004_alter_user_options_user_user_role_joined_idx.py#L14-L16)
- [0005_user_email_verified_user_email_verified_at_and_more.py:62-62](file://backend/apps/accounts/migrations/0005_user_email_verified_user_email_verified_at_and_more.py#L62-L62)
- [activitylog_initial_migration.py:22-32](file://backend/apps/activitylog/migrations/0001_initial.py#L22-L32)
- [catalogue_initial_migration.py:38-39](file://backend/apps/catalogue/migrations/0001_initial.py#L38-L39)
- [notifications_initial_migration.py:25-32](file://backend/apps/notifications/migrations/0001_initial.py#L25-L32)
- [notifications_lease_migration.py:23-29](file://backend/apps/notifications/migrations/0002_emailoutbox_lease_expires_at_emailoutbox_lease_token_and_more.py#L23-L29)

**Section sources**
- [0004_alter_user_options_user_user_role_joined_idx.py:14-16](file://backend/apps/accounts/migrations/0004_alter_user_options_user_user_role_joined_idx.py#L14-L16)
- [0005_user_email_verified_user_email_verified_at_and_more.py:62-62](file://backend/apps/accounts/migrations/0005_user_email_verified_user_email_verified_at_and_more.py#L62-L62)
- [activitylog_initial_migration.py:22-32](file://backend/apps/activitylog/migrations/0001_initial.py#L22-L32)
- [catalogue_initial_migration.py:38-39](file://backend/apps/catalogue/migrations/0001_initial.py#L38-L39)
- [notifications_initial_migration.py:25-32](file://backend/apps/notifications/migrations/0001_initial.py#L25-L32)
- [notifications_lease_migration.py:23-29](file://backend/apps/notifications/migrations/0002_emailoutbox_lease_expires_at_emailoutbox_lease_token_and_more.py#L23-L29)

### Query Optimization Techniques
- Avoid enabling raw SQL logging in production; use explicit operational events and metrics.
- Leverage existing indexes for filtering and sorting on frequently queried columns.
- Use pagination and throttling at the API layer to reduce heavy queries.
- Schedule background reconciliation tasks to avoid blocking user requests.

**Section sources**
- [settings.py:381-425](file://backend/print_service/settings.py#L381-L425)
- [settings.py:125-142](file://backend/print_service/settings.py#L125-L142)
- [settings.py:251-282](file://backend/print_service/settings.py#L251-L282)

### Security, User Permissions, and Monitoring
- Production mode enables secure headers, HSTS, cookie security, and CSRF protections.
- Metrics endpoint is exempt from HTTPS redirect for internal probes.
- Backup and restore tools require a separate encryption key and validate all artifacts.
- Required configuration names are recorded in the backup manifest without secret values.

```mermaid
flowchart TD
Sec["Production Security"] --> Headers["HSTS, Secure Cookies, CSRF"]
Sec --> Metrics["Metrics Exempt from Redirect"]
Sec --> Backups["Encrypted Bundles and Manifests"]
Backups --> Keys["Separate BACKUP_ENCRYPTION_KEY"]
Backups --> Audit["Required Configuration Names Only"]
```

**Diagram sources**
- [settings.py:358-375](file://backend/print_service/settings.py#L358-L375)
- [backup_common.py:38-56](file://backend/tools/backup_common.py#L38-L56)
- [backup_common.py:115-140](file://backend/tools/backup_common.py#L115-L140)

**Section sources**
- [settings.py:358-375](file://backend/print_service/settings.py#L358-L375)
- [backup_common.py:38-56](file://backend/tools/backup_common.py#L38-L56)
- [backup_common.py:115-140](file://backend/tools/backup_common.py#L115-L140)

## Dependency Analysis
The database subsystem depends on environment variables, Django settings, and PostgreSQL client tools. Backup and restore tools depend on `pg_dump` and `pg_restore`, enforcing version compatibility and timeout constraints.

```mermaid
graph TB
Env["Environment Variables"] --> Settings["Django Settings"]
Settings --> DB["PostgreSQL"]
Tools["Backup/Restore Tools"] --> PGTools["pg_dump / pg_restore"]
PGTools --> DB
Tools --> Manifest["Manifest and Encryption"]
Manifest --> Integrity["Checksums and HMAC"]
```

**Diagram sources**
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [backup_common.py:749-789](file://backend/tools/backup_common.py#L749-L789)
- [backup_common.py:187-196](file://backend/tools/backup_common.py#L187-L196)

**Section sources**
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [backup_common.py:749-789](file://backend/tools/backup_common.py#L749-L789)

## Performance Considerations
- Tune `CONN_MAX_AGE` and `connect_timeout` based on workload and network latency.
- Keep logging focused on operational events; disable verbose SQL logging in production.
- Use background tasks for heavy operations like file processing, Epson job reconciliation, and payment webhook reconciliation.
- Monitor metrics via the protected metrics endpoint and structured JSON logs.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- If migrations fail, verify PostgreSQL connectivity and ensure the correct `DB_*` environment variables are set.
- For backup failures, confirm `BACKUP_OFFSITE_DESTINATION` is set and distinct from local backups and media root.
- For restore failures, ensure the target database is empty and the media directory is absent or empty.
- Use the verify-only mode to validate bundles before attempting restoration.

**Section sources**
- [backup.py:191-246](file://backend/tools/backup.py#L191-L246)
- [restore.py:145-195](file://backend/tools/restore.py#L145-L195)
- [SETUP.md:709-727](file://SETUP.md#L709-L727)

## Conclusion
The Print Service’s database deployment relies on a robust Docker Compose stack, environment-driven Django settings, and hardened backup and restore tools. By following the migration, indexing, performance, security, and disaster recovery practices outlined here, operators can maintain a reliable, secure, and performant PostgreSQL environment suitable for production workloads.

[No sources needed since this section summarizes without analyzing specific files]