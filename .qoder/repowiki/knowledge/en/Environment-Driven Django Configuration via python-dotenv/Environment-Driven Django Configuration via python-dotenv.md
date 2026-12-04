---
kind: configuration_system
name: Environment-Driven Django Configuration via python-dotenv
category: configuration_system
scope:
    - '**'
source_files:
    - backend/print_service/settings.py
    - backend/.env.example
    - backend/.env
    - .env.example
    - backend/print_service/test_settings.py
    - backend/print_service/test_postgres_settings.py
    - backend/print_service/logging.py
    - backend/print_service/middleware.py
    - backend/print_service/production_checks.py
    - backend/entrypoint.sh
---

## What system/approach is used

The backend uses a **pure environment-variable configuration approach** for Django. There is no `config/` directory, no YAML/TOML files, and no third-party config library beyond `python-dotenv`. All settings are read from the process environment in `backend/print_service/settings.py`, with a `.env` file loaded at import time.

Key libraries:
- `dotenv.load_dotenv` — loads `backend/.env` into `os.environ` before any setting is evaluated (line 12–15 of `settings.py`).
- `os.getenv` — the sole mechanism for reading values, always with a default.
- Two small helpers: `env_bool(name, default)` (accepts `1/true/yes/on`) and `env_list(name, default)` (comma-split list).

No `django-environ`, `dynaconf`, or `pydantic-settings` is used.

## Key files and packages

- `backend/print_service/settings.py` — single source of truth for all Django settings; reads every value from `os.environ`.
- `backend/.env` — checked-in development defaults (contains secrets in this snapshot).
- `backend/.env.example` — annotated template documenting every supported variable, grouped by concern (Django/DRF, business rules, Epson Connect, PayMongo, email, Redis/Celery, observability).
- `.env.example` (repo root) — production Docker Compose template; variables here are interpolated into container env by `docker-compose.yml` / `docker-compose.dev.yml`.
- `backend/print_service/test_settings.py` and `backend/print_service/test_postgres_settings.py` — test overrides that re-import `settings.py` and patch `DATABASES` to use SQLite vs Postgres.
- `backend/print_service/logging.py` — custom `JsonFormatter` / `StandardFormatter` and `RedactingFilter` wired through the `LOGGING` dict in `settings.py`.
- `backend/print_service/middleware.py` — `RequestIdMiddleware` referenced by `MIDDLEWARE`.
- `backend/print_service/production_checks.py` — runtime validation hooks invoked during startup.
- `backend/entrypoint.sh` — shell entrypoint that runs migrations/seeds based on `RUN_MIGRATIONS` / `RUN_SEED_DEMO` env vars.

## Architecture and conventions

### Layering model
Configuration is layered as follows (lowest → highest precedence):

1. **Defaults baked into `settings.py`** — every `os.getenv(..., default=...)` supplies a safe default so the app starts without any `.env`.
2. **`.env` file** — loaded once at module import via `load_dotenv(BASE_DIR / ".env")`. This is the developer-facing layer.
3. **Process environment** — set by the orchestrator (`docker-compose.yml`, `docker-compose.dev.yml`, or host shell). This is the deployment layer and takes precedence over `.env`.
4. **Test overrides** — `test_settings.py` / `test_postgres_settings.py` replace `DATABASES` after importing `settings.py`.

### Environment-mode switch
`DJANGO_ENV` controls `PRODUCTION_MODE = DJANGO_ENV == "production"` (line 17–18), which flips many security-sensitive defaults:
- `DEBUG` defaults to `False` in production, `True` otherwise.
- `SECURE_SSL_REDIRECT`, `SECURE_HSTS_*`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` are enabled only when `PRODUCTION_MODE` is true.
- `MEDIA_ROOT` defaults to `media/private` in production vs `media` locally.
- Cache backend switches from `LocMemCache` to `RedisCache`.
- Email backend switches from `console.EmailBackend` to `smtp.EmailBackend`.
- Logging format defaults to `json` in production, `text` otherwise.

### Variable naming convention
All configuration keys are **uppercase, underscore-separated environment variables**. The `.env.example` groups them into sections with comments describing purpose, defaults, and constraints. Examples of grouped concerns:
- `MIN_PARTIAL_PERCENT`, `DUPLEX_DISCOUNT_FACTOR` — business rules.
- `EPSON_*` — Epson Connect API v2 credentials and behavior flags.
- `PAYMONGO_*` — PayMongo QR Ph payment integration.
- `EMAIL_*` — SMTP and notification toggles.
- `CELERY_*`, `REDIS_URL`, `CACHE_REDIS_URL` — async work queue.
- `LOG_LEVEL`, `LOG_FORMAT`, `METRICS_ENABLED`, `METRICS_TOKEN` — observability.
- `FIELD_ENCRYPTION_KEY`, `BACKUP_ENCRYPTION_KEY`, `BACKUP_ENCRYPTION_KEY_FILE` — encryption material.
- `GUNICORN_*`, `MAX_UPLOAD_MB`, `MAX_ORDER_UPLOAD_MB` — runtime limits.

### Boolean parsing rule
`env_bool` treats only `1`, `true`, `yes`, `on` (case-insensitive, stripped) as truthy; everything else is falsy. This is the enforced boolean convention across the codebase.

### List parsing rule
`env_list` splits on commas and strips whitespace, discarding empty entries. Used for `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`.

### Database selection
`DB_ENGINE` selects between PostgreSQL and SQLite. When `DB_ENGINE=postgres`, connection params come from `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_CONN_MAX_AGE`, `DB_CONNECT_TIMEOUT`. Otherwise, SQLite uses `SQLITE_PATH` and `SQLITE_TIMEOUT`. Default engine is `sqlite` in development and `postgres` in production.

### Encryption key handling
`FIELD_ENCRYPTION_KEY` is documented in both `.env.example` files as a Fernet key generated via `cryptography.fernet.Fernet.generate_key()`. It is required for encrypted Epson credentials and backups. Separate `BACKUP_ENCRYPTION_KEY` / `BACKUP_ENCRYPTION_KEY_FILE` are documented for backup encryption, with an explicit note that one must be set and the key kept offline.

### Test configuration
Two dedicated settings modules exist:
- `test_settings.py` — for local SQLite-based tests.
- `test_postgres_settings.py` — for tests against Postgres.
Both re-import `print_service.settings` and then override `DATABASES`.

## Conventions and constraints

- **All configuration comes from environment variables.** `settings.py` never imports config files directly; it only calls `os.getenv` and the two helpers.
- **Every setting has a default.** No setting raises `KeyError`; missing env vars fall back to sensible defaults, allowing the app to start in a minimal mode.
- **Booleans follow the `env_bool` contract:** only `1/true/yes/on` are truthy. Any other string (including `True`/`False` as strings) is falsy unless explicitly listed.
- **Lists are comma-separated with no spaces required but tolerated** due to per-item stripping.
- **`.env` is loaded unconditionally at import**, so `DJANGO_ENV` and `DEBUG` defaults depend on whether `.env` was present before `settings.py` is imported.
- **Production mode is opt-in via `DJANGO_ENV=production`.** Without it, the app assumes development defaults.
- **Secrets live in `.env` (dev) or container env (prod).** The repo ships `backend/.env` with placeholder secrets; `.env.example` documents what must be replaced.
- **Encryption keys must be backed up separately.** Both `.env.example` files document that `FIELD_ENCRYPTION_KEY` and backup keys must be stored outside application data.
- **Logging redaction is built-in.** The `redact` filter in the `LOGGING` dict is applied to the console handler, and raw SQL logging is disabled (`django.db.backends` level `WARNING`, no handlers) because queries may contain customer names/contact snapshots.
- **Celery schedule is declarative in settings.** `CELERY_BEAT_SCHEDULE` registers periodic tasks (`requeue-stalled-file-processing`, `cleanup-orphaned-files`, `purge-expired-order-files`, `reconcile-print-jobs`, `retry-pending-notifications`, `reconcile-payment-webhooks`, `reconcile-payment-refunds`).
- **Runtime limits are clamped.** `CELERY_TASK_TIME_LIMIT` is computed as `max(configured, EPSON_UPLOAD_TIMEOUT_SECONDS + 120)` and `CELERY_TASK_SOFT_TIME_LIMIT` is clamped between `EPSON_UPLOAD_TIMEOUT_SECONDS + 60` and `CELERY_TASK_TIME_LIMIT - 30`, ensuring durable upload recovery cannot be broken by a low env value.
- **Startup scripts honor `RUN_MIGRATIONS` and `RUN_SEED_DEMO`** (documented in root `.env.example`) to gate database bootstrapping.