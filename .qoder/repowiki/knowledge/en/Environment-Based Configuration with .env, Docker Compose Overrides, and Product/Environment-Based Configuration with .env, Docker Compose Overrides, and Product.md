---
kind: configuration_system
name: Environment-Based Configuration with .env, Docker Compose Overrides, and Production Validation
category: configuration_system
scope:
    - '**'
source_files:
    - backend/print_service/settings.py
    - backend/print_service/production_checks.py
    - backend/entrypoint.sh
    - backend/.env.example
    - .env.example
    - frontend/.env.example
    - docker-compose.yml
    - backend/print_service/test_settings.py
    - backend/apps/accounts/management/commands/validate_production.py
    - frontend/vite.config.ts
---

# Configuration System

## Approach

The PrintEasy service uses a **pure environment-variable configuration** model. There is no YAML/JSON/TOML application config file — every runtime setting is read from `os.environ` (with `.env` files loaded via `python-dotenv`). The stack is orchestrated by `docker-compose.yml`, which injects environment variables into each container through a shared `x-backend-environment` anchor.

## Key Files

- `backend/print_service/settings.py` — single source of truth for all Django/DRF/Celery/Epson/PayMongo/email/cache/logging settings; reads only `os.getenv`.
- `backend/.env.example` — development defaults (SQLite, console email, Epson/PayMongo mock mode).
- `.env.example` (root) — production defaults (PostgreSQL, Redis, Gunicorn, backup encryption keys, metrics token).
- `frontend/.env.example` — frontend-only `VITE_API_URL`.
- `docker-compose.yml` — defines the `x-backend-environment` anchor that maps env vars to services (`printservice-backend`, `printservice-worker`, `printservice-beat`, `printservice-backup`, `printservice-db`, `printservice-redis`, `printservice-frontend`).
- `backend/entrypoint.sh` — bootstraps the backend: validates production config, waits for Postgres, runs migrations/static, then execs gunicorn.
- `backend/print_service/production_checks.py` — `validate_production_settings()` returns actionable errors for unsafe production settings.
- `backend/apps/accounts/management/commands/validate_production.py` — `manage.py validate_production` command used by the entrypoint.
- `backend/print_service/test_settings.py` — test-time overrides (in-memory SQLite, locmem cache, memory Celery broker).
- `backend/print_service/test_postgres_settings.py` — alternative test settings for concurrency suites.
- `frontend/vite.config.ts` — Vite dev server config; build-time `VITE_API_URL` injected via `docker-compose.yml` `build.args`.

## Architecture & Conventions

### Layering

1. **`.env` file** — loaded at import time in `settings.py` via `load_dotenv(BASE_DIR / ".env")`. This is the developer-facing mechanism.
2. **Docker Compose `environment:`** — overrides `.env` values per service. Required secrets use the `${VAR:?error}` syntax so Compose fails fast if missing.
3. **Runtime environment** — the actual process environment (from Compose, orchestrator, or shell).
4. **`DJANGO_ENV`** — a single boolean-like switch (`development` vs `production`) that drives `PRODUCTION_MODE = DJANGO_ENV == "production"`, which in turn changes defaults for `DEBUG`, `MEDIA_ROOT`, `CACHE_BACKEND`, `SECURE_*` flags, etc.

### Helper Pattern

`settings.py` defines two small helpers used consistently across the file:

- `env_bool(name, default)` — normalizes `1|true|yes|on` to `True`, everything else `False`.
- `env_list(name, default)` — splits comma-separated strings into trimmed lists.

All other settings are plain `os.getenv(...)` calls with sensible defaults. There is no typed config schema or validation at load time beyond these helpers.

### Environment Variable Groups

Variables are grouped by concern in both `.env.example` files:

- **Django/DRF**: `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `SETUP_TOKEN`, `AUTH_COOKIE_SECURE`, `AUTH_COOKIE_SAMESITE`.
- **Database**: `DB_ENGINE` (postgres/sqlite), `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `SQLITE_PATH`, `SQLITE_TIMEOUT`.
- **Redis/Celery**: `REDIS_URL`, `CACHE_REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `CELERY_TASK_ALWAYS_EAGER`, `CELERY_WORKER_CONCURRENCY`, `CELERY_WORKER_MAX_TASKS_PER_CHILD`, `CELERY_TASK_TIME_LIMIT`, `CELERY_TASK_SOFT_TIME_LIMIT`.
- **Epson Connect**: `EPSON_MOCK_MODE`, `EPSON_API_BASE`, `EPSON_UPLOAD_BASE`, `EPSON_AUTH_BASE`, `EPSON_API_KEY`, `EPSON_CLIENT_ID`, `EPSON_CLIENT_SECRET`, `EPSON_REDIRECT_URI`, `EPSON_DEVICE_GRANT`, `EPSON_DEVICE_REFRESH_TOKEN`, `EPSON_AUTH_CODE`, `EPSON_DEVICE_EMAIL`, `EPSON_PRINTER_NAME`.
- **PayMongo**: `PAYMONGO_MOCK_MODE`, `PAYMONGO_SIMULATION_ENABLED`, `PAYMONGO_SECRET_KEY`, `PAYMONGO_WEBHOOK_SECRET`.
- **Email**: `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_TIMEOUT`, `EMAIL_NOTIFICATIONS_ENABLED`, `DEFAULT_FROM_EMAIL`.
- **Business rules**: `MIN_PARTIAL_PERCENT`, `DUPLEX_DISCOUNT_FACTOR`.
- **Observability**: `LOG_LEVEL`, `LOG_FORMAT`, `METRICS_ENABLED`, `METRICS_TOKEN`.
- **Runtime**: `RUN_MIGRATIONS`, `RUN_SEED_DEMO`, `ASYNC_FILE_PROCESSING_ENABLED`, `GUNICORN_WORKERS`, `GUNICORN_THREADS`, `GUNICORN_TIMEOUT`, `GUNICORN_KEEPALIVE`, `MAX_UPLOAD_MB`, `MAX_ORDER_UPLOAD_MB`.
- **Encryption/Backups**: `FIELD_ENCRYPTION_KEY`, `BACKUP_ENCRYPTION_KEY`, `BACKUP_ENCRYPTION_KEY_FILE`, `BACKUP_OFFSITE_DESTINATION`, `BACKUP_RETENTION_DAYS`, `BACKUP_MIN_KEEP`, `BACKUP_ALERT_WEBHOOK_URL`, `APP_RELEASE_ID`.

### Frontend Configuration

The React/Vite frontend has a much smaller surface: only `VITE_API_URL` (read at build time). It is passed via `docker-compose.yml` `build.args.VITE_API_URL` and documented in `frontend/.env.example`. In production it defaults to `/api` so nginx can proxy same-origin requests.

### Production Validation

`backend/print_service/production_checks.py::validate_production_settings()` performs fail-fast checks when `PRODUCTION_MODE=True` (or `--strict` is passed):

- `SECRET_KEY` not in `DEVELOPMENT_SECRETS` and length ≥ 50 with ≥ 12 unique chars.
- `DEBUG` must be `False`.
- Database engine must be PostgreSQL (not SQLite).
- `DB_PASSWORD` not in `DEFAULT_DATABASE_PASSWORDS`.
- `PAYMONGO_MOCK_MODE`, `EPSON_MOCK_MODE`, `PAYMONGO_SIMULATION_ENABLED` must be `False`.
- `PAYMONGO_SECRET_KEY` must start with `sk_live_`; webhook secret ≥ 16 chars.
- Epson API key/client ID/client secret required.
- All four Redis URLs must be valid and use non-default passwords.
- `CELERY_BROKER_URL` and `CELERY_RESULT_BACKEND` required.
- `FIELD_ENCRYPTION_KEY` must be a valid Fernet key.
- `METRICS_ENABLED` must be `True`; `METRICS_TOKEN` ≥ 32 chars and not a development value.
- SMTP host must be configured when `EMAIL_NOTIFICATIONS_ENABLED`; `DEFAULT_FROM_EMAIL` must be real.
- `ALLOWED_HOSTS` cannot contain `*`; CORS/CSRF origins must be exact and HTTPS; `FRONTEND_URL` must be HTTPS.
- HSTS, secure cookies, SSL redirect must all be enabled.

This is invoked automatically by `backend/entrypoint.sh` when `DJANGO_ENV=production` via `python manage.py validate_production`, and also exposed as a manual `manage.py validate_production --strict` command.

### Test Configuration

`test_settings.py` imports everything from `settings.py` and overrides media roots, throttle rates, `DEBUG`, `SECRET_KEY`, `FIELD_ENCRYPTION_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `DATABASES` (in-memory SQLite), `PASSWORD_HASHERS`, `EMAIL_BACKEND`, mock modes, `PRODUCTION_MODE=False`, caches (locmem), and Celery (memory broker/result backend). A separate `test_postgres_settings.py` exists for concurrency suites.

## Conventions & Constraints

- **No code-level config objects** — `settings.py` is the only place where env vars are consumed; business modules read them via `django.conf.settings`.
- **Defaults are environment-aware** — `PRODUCTION_MODE` flips defaults for `DEBUG`, `MEDIA_ROOT`, `CACHE_BACKEND`, `SECURE_*`, `LOG_FORMAT`, `CELERY_TASK_ALWAYS_EAGER`, `EPSON_MOCK_MODE`, `PAYMONGO_MOCK_MODE`, `EMAIL_BACKEND`, and more.
- **Required secrets fail loudly** — `docker-compose.yml` uses `${VAR:?set ...}` so Compose refuses to start without them.
- **Mock modes gate external integrations** — `EPSON_MOCK_MODE` and `PAYMONGO_MOCK_MODE` toggle between live APIs and in-process mocks; `validate_production_settings()` rejects them in production.
- **Production hardening is enforced at startup** — `entrypoint.sh` runs `validate_production` before serving traffic; `production_checks.py` enforces HTTPS, HSTS, secure cookies, non-default secrets, and correct origins.
- **`.env` is loaded once at module import** — `load_dotenv(BASE_DIR / ".env")` in `settings.py` means the file path is fixed relative to `backend/`.
- **Frontend config is build-time only** — `VITE_API_URL` is baked into the static bundle; there is no runtime frontend config loader.