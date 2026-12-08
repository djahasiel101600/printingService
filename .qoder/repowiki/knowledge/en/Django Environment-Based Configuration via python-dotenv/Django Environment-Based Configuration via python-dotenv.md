---
kind: configuration_system
name: Django Environment-Based Configuration via python-dotenv
category: configuration_system
scope:
    - '**'
source_files:
    - backend/print_service/settings.py
    - backend/.env.example
    - backend/print_service/test_settings.py
    - backend/print_service/production_checks.py
    - backend/manage.py
---

## What system/approach is used

The backend uses a **pure environment-variable configuration model** driven by Django's `settings.py` plus the `python-dotenv` package. There are no YAML/JSON/TOML config files, no feature-flag service, and no centralized config server — every runtime value (database, Redis, Celery, Epson Connect, PayMongo, email, logging, security, business rules) is read from `os.environ`, with defaults supplied in code.

## Key files and packages

- `backend/print_service/settings.py` — the single source of truth; loads `.env` and defines all Django settings.
- `backend/.env.example` — canonical list of every supported environment variable with comments describing each one.
- `backend/print_service/test_settings.py` — test profile that imports `from .settings import *` and overrides values for in-memory DB, locmem cache, mock backends, and eager Celery.
- `backend/print_service/production_checks.py` — validates production-only constraints at startup (secret strength, PostgreSQL requirement, non-default passwords, HTTPS/HSTS, CORS/CSRF origins, Fernet key validity).
- `backend/manage.py` — sets `DJANGO_SETTINGS_MODULE = "print_service.settings"` before importing Django.
- `backend/print_service/celery.py` — consumes the same env-driven settings (`CELERY_*`).

## Architecture and conventions

### Loading order
1. `settings.py` calls `load_dotenv(BASE_DIR / ".env")` at module import time (line 15), so any `.env` file under `backend/` is loaded before any setting is evaluated.
2. A `DJANGO_ENV` variable selects the deployment mode: `PRODUCTION_MODE = DJANGO_ENV == "production"` (line 18). This flag drives many defaults (e.g. `DEBUG`, database engine, cache backend, cookie security flags).
3. Two small helpers centralize parsing:
   - `env_bool(name, default)` — treats `1|true|yes|on` as `True`.
   - `env_list(name, default)` — splits a comma-separated string into a trimmed list.

### Layering
- **Defaults in code**: Every setting has an inline default in `settings.py`, so the app runs without a `.env` file.
- **`.env` overrides**: Values in `backend/.env` override the in-code defaults.
- **Shell/process env overrides**: Because `os.getenv` reads the process environment, exporting variables in Docker/Compose or the host shell takes precedence over `.env`.
- **Test profile**: `test_settings.py` re-imports `settings.py` and then patches `MEDIA_ROOT`, `DATABASES`, `CACHES`, `CELERY_*`, and mock flags — it does not define a separate full settings tree.

### Grouping convention
Settings are organized into labeled sections inside `settings.py`: apps, middleware, database, auth, i18n, static/media, CORS, business rules, shared services (Redis/Celery), Epson Connect, PayMongo, email, upload/file retention, production security, observability/logging. Each external service gets its own block with `*_MOCK_MODE` toggles.

### Production hardening
`production_checks.validate_production_settings()` is called at startup to fail fast when `DJANGO_ENV=production`. It checks:
- `SECRET_KEY` length/uniqueness and rejects known development values.
- `DEBUG` must be `False`.
- Database engine must be PostgreSQL (SQLite rejected).
- Default DB/Redis passwords rejected.
- `PAYMONGO_MOCK_MODE` / `EPSON_MOCK_MODE` / `PAYMONGO_SIMULATION_ENABLED` must be off.
- `PAYMONGO_SECRET_KEY` must start with `sk_live_`; webhook secret ≥ 16 chars.
- Epson API key/client ID/client secret required.
- All four Redis URLs must be valid and use non-default passwords.
- `FIELD_ENCRYPTION_KEY` must be a valid Fernet key.
- `METRICS_TOKEN` ≥ 32 chars and unique.
- SMTP host and `DEFAULT_FROM_EMAIL` configured.
- `ALLOWED_HOSTS` cannot contain `*`; CORS/CSRF origins must be explicit and HTTPS; `FRONTEND_URL` must be HTTPS.
- HSTS, secure cookies, SSL redirect, and `AUTH_COOKIE_SECURE`/`GUEST_COOKIE_SECURE` all enabled.

### Secrets handling
Secrets are plain environment variables (`SECRET_KEY`, `EPSON_API_KEY`, `EPSON_CLIENT_SECRET`, `PAYMONGO_SECRET_KEY`, `PAYMONGO_WEBHOOK_SECRET`, `METRICS_TOKEN`, `FIELD_ENCRYPTION_KEY`). No vault integration is present. `FIELD_ENCRYPTION_KEY` is validated as a Fernet key at startup.

### Feature flags / toggles
Boolean switches follow the `*_MOCK_MODE` / `*_ENABLED` naming pattern and are parsed through `env_bool`:
- `EPSON_MOCK_MODE`, `PAYMONGO_MOCK_MODE`, `PAYMONGO_SIMULATION_ENABLED`
- `EMAIL_NOTIFICATIONS_ENABLED`, `ASYNC_FILE_PROCESSING_ENABLED`
- `LEGACY_TRACKING_EXCHANGE_ENABLED`, `LEGACY_BEARER_EXCHANGE_ENABLED`
- `METRICS_ENABLED`, `CELERY_TASK_ALWAYS_EAGER`

### Business rules as env vars
`MIN_PARTIAL_PERCENT` and `DUPLEX_DISCOUNT_FACTOR` are read directly from the environment and also seeded into the database via `apps/pricing/migrations/0002_pricingsettings.py`, keeping the two sources consistent.

## Conventions and constraints

- **All configuration comes from environment variables.** `settings.py` never reads files other than `.env` via `python-dotenv`; there is no config file format parser.
- **`DJANGO_ENV` controls deployment mode.** Setting it to `production` flips defaults for `DEBUG`, database engine, cache backend, cookie security, and enables `production_checks`.
- **Boolean env vars accept `1|true|yes|on`** (case-insensitive) via `env_bool`; everything else is falsy.
- **List env vars are comma-separated** strings parsed by `env_list` (used for `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`).
- **Every setting has a documented default** in `settings.py`; `.env.example` mirrors them for discoverability.
- **Production deployments must pass `validate_production_settings()`.** The function is the enforced gate — it returns actionable error messages and is invoked at startup when `DJANGO_ENV=production`.
- **Mock modes default to `True` in development and `False` in production**, forcing operators to explicitly opt into real integrations.
- **Test settings reuse the production settings tree** via `from .settings import *` rather than duplicating configuration, ensuring tests stay in sync with base defaults.