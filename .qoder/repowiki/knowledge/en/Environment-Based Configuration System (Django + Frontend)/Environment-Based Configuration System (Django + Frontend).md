---
kind: configuration_system
name: Environment-Based Configuration System (Django + Frontend)
category: configuration_system
scope:
    - '**'
source_files:
    - backend/print_service/settings.py
    - backend/.env.example
    - .env.example
    - frontend/.env.example
    - backend/print_service/logging.py
    - backend/print_service/middleware.py
    - backend/print_service/test_settings.py
    - backend/print_service/test_postgres_settings.py
    - docker-compose.yml
    - docker-compose.dev.yml
---

## What system/approach is used

The application uses a **pure environment-variable configuration** approach. There are no YAML/TOML/JSON config files, no Django `settings.py` per-environment split, and no feature-flag framework. All runtime knobs are read from the process environment via `os.getenv`, with defaults that differ between development and production modes.

The backend loads a `.env` file at import time using `python-dotenv` (`dotenv.load_dotenv(BASE_DIR / ".env")`) before any other settings are evaluated, so every subsequent `os.getenv(...)` call resolves to values from that file or the surrounding container/process environment.

## Key files and packages

- `backend/print_service/settings.py` — single source of truth for all Django/DRF/Celery/Epson/PayMongo/email/logging configuration. It defines helper utilities `env_bool(name, default)` and `env_list(name, default)` used throughout.
- `backend/.env.example` — documented template of every supported env var for local/dev runs (SQLite, console email, mock Epson/PayMongo).
- `.env.example` (root) — documented template for the production Docker Compose stack (Postgres, Redis, Gunicorn, backup encryption keys, metrics token, etc.).
- `frontend/.env.example` — only `VITE_API_URL` for the Vite dev server.
- `docker-compose.yml` / `docker-compose.dev.yml` — inject the root `.env` into services; the dev compose also references `.env.dev.example`.
- `backend/print_service/test_settings.py` and `backend/print_service/test_postgres_settings.py` — test overrides that re-import `settings.py` after patching env vars.
- `backend/print_service/logging.py` — custom `JsonFormatter` / `StandardFormatter` and `RedactingFilter` wired through the `LOGGING` dict in `settings.py`.
- `backend/print_service/middleware.py` — `RequestIdMiddleware` adds `X-Request-ID` exposed via `CORS_EXPOSE_HEADERS`.

## Architecture and conventions

### Mode detection
`DJANGO_ENV` is read first (default `"development"`), then `PRODUCTION_MODE = DJANGO_ENV == "production"`. This boolean drives defaults for `DEBUG`, `SECURE_*` flags, cache backend (`LocMemCache` vs `RedisCache`), media root (`media` vs `media/private`), email backend (console vs smtp), and more. The production `.env.example` sets `DJANGO_ENV=production`.

### Typed env helpers
- `env_bool(name, default="False")` — normalizes to `True` when the value is one of `{"1", "true", "yes", "on"}`.
- `env_list(name, default="")` — splits on `,` and strips whitespace, filtering empty items.

These are used consistently for booleans (`DEBUG`, `AUTH_COOKIE_SECURE`, `CELERY_TASK_ALWAYS_EAGER`, `EPSON_MOCK_MODE`, `PAYMONGO_SIMULATION_ENABLED`, `EMAIL_NOTIFICATIONS_ENABLED`, `METRICS_ENABLED`, `ASYNC_FILE_PROCESSING_ENABLED`, `LEGACY_BEARER_EXCHANGE_ENABLED`) and comma-separated lists (`ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`).

### Database selection
If `DB_ENGINE` equals `"postgres"` (default in production mode), a PostgreSQL connection is built from `DB_NAME`/`DB_USER`/`DB_PASSWORD`/`DB_HOST`/`DB_PORT`/`DB_CONN_MAX_AGE`/`DB_CONNECT_TIMEOUT`. Otherwise SQLite is used with `SQLITE_PATH` and `SQLITE_TIMEOUT`.

### Feature toggles / business rules
Business-level switches live as env vars rather than DB rows:
- `MIN_PARTIAL_PERCENT`, `DUPLEX_DISCOUNT_FACTOR` — pricing rules.
- `EPSON_MOCK_MODE`, `PAYMONGO_MOCK_MODE`, `PAYMONGO_SIMULATION_ENABLED` — third-party service mocks.
- `EMAIL_NOTIFICATIONS_ENABLED` — master switch for customer emails.
- `ASYNC_FILE_PROCESSING_ENABLED`, `LEGACY_TRACKING_EXCHANGE_ENABLED`, `LEGACY_BEARER_EXCHANGE_ENABLED` — migration/feature switches (documented as temporary).
- `SETUP_TOKEN` — one-time bootstrap token consumed once by `/setup` and then permanently disabled.

### Secrets and sensitive values
Secrets are plain env vars: `SECRET_KEY`, `FIELD_ENCRYPTION_KEY` (Fernet key, must be backed up separately), `BACKUP_ENCRYPTION_KEY` / `BACKUP_ENCRYPTION_KEY_FILE`, `EPSON_API_KEY`, `EPSON_CLIENT_ID`, `EPSON_CLIENT_SECRET`, `PAYMONGO_SECRET_KEY`, `PAYMONGO_WEBHOOK_SECRET`, `METRICS_TOKEN`, `REDIS_PASSWORD`, `DB_PASSWORD`, `EMAIL_HOST_PASSWORD`.

### Logging
`LOG_LEVEL` and `LOG_FORMAT` (`text` in dev, `json` in prod) select between `StandardFormatter` and `JsonFormatter`. A `redact` filter is applied to the console handler. SQL logging is explicitly disabled (`django.db.backends` level `WARNING`, no handlers) because queries can contain customer data.

### Celery & scheduling
Celery broker/result/backend URLs default to `REDIS_URL`; task limits are clamped against `EPSON_UPLOAD_TIMEOUT_SECONDS` so durable uploads cannot be killed prematurely. `CELERY_BEAT_SCHEDULE` registers recurring reconciliation tasks (stalled processing, orphan cleanup, expired file purge, Epson job reconciliation, notification outbox, payment webhooks/refunds).

### Frontend configuration
The Vite frontend reads only `VITE_API_URL` (from its own `.env` or `docker-compose.yml`), which is set to `/api` in production so nginx proxies same-origin requests.

## Conventions and constraints observed

- Every setting is declared exactly once in `backend/print_service/settings.py` via `os.getenv("VAR_NAME", default)`; there is no centralized config registry.
- Boolean env vars accept only `1`, `true`, `yes`, `on` (case-insensitive); anything else is falsy.
- List env vars are comma-separated with no quoting support beyond stripping whitespace.
- Production-mode defaults are stricter: `DEBUG=False`, `SECURE_SSL_REDIRECT=True`, `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`, `SECURE_HSTS_SECONDS=31536000`, `SECURE_HSTS_INCLUDE_SUBDOMAINS=True`, `SECURE_HSTS_PRELOAD=True`, cache backend `RedisCache`, email backend `smtp.EmailBackend`, media root `media/private`.
- `SECURE_REDIRECT_EXEMPT` hardcodes exemptions for `^api/health/` and `^api/metrics/$` so internal probes and authenticated metrics scrapes are not redirected to HTTPS before dependency checks run.
- `DATA_UPLOAD_MAX_MEMORY_SIZE` and `FILE_UPLOAD_MAX_MEMORY_SIZE` are derived from `MAX_ORDER_UPLOAD_MB` and `MAX_UPLOAD_MB` respectively.
- `CELERY_TASK_TIME_LIMIT` is computed as `max(configured, EPSON_UPLOAD_TIMEOUT_SECONDS + 120)` and `CELERY_TASK_SOFT_TIME_LIMIT` is clamped to `min(max(...), CELERY_TASK_TIME_LIMIT - 30)` — these bounds are enforced in code, not just documented.
- `EPSON_DEVICE_GRANT` is constrained to `refresh_token` or `authorization_code`; the comment notes `password` always fails with `unsupported_grant_type`.
- `EPSON_REDIRECT_URI` must byte-for-byte match the redirect URI registered in the Epson app.
- `FIELD_ENCRYPTION_KEY` and `BACKUP_ENCRYPTION_KEY` / `BACKUP_ENCRYPTION_KEY_FILE` are documented as secrets that must be backed up offline; losing them makes stored credentials/backups unrecoverable.
- `RUN_MIGRATIONS=true` and `RUN_SEED_DEMO=false` are injected by Compose to control startup behavior.
- Test settings modules re-import `settings.py` after patching env vars, confirming that env-based loading is the intended pattern.