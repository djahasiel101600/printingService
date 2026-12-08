---
kind: configuration_system
name: Environment-Driven Django Configuration via dotenv and Compose
category: configuration_system
scope:
    - '**'
source_files:
    - backend/print_service/settings.py
    - backend/print_service/test_settings.py
    - backend/print_service/test_postgres_settings.py
    - backend/.env.example
    - backend/.env
    - .env.example
    - .env.dev.example
    - docker-compose.yml
    - docker-compose.dev.yml
    - backend/entrypoint.sh
---

## Approach

The backend uses a plain-Django configuration model: `backend/print_service/settings.py` is the single source of truth, reading every runtime value from environment variables through `os.getenv`, with defaults that flip based on a `DJANGO_ENV` flag. The file calls `dotenv.load_dotenv(BASE_DIR / ".env")` at import time (line 15), so a `.env` file in `backend/` is loaded automatically — no explicit `python -m dotenv` invocation is needed.

There is no third-party config library (no `django-environ`, `dynaconf`, `pydantic-settings`). All parsing helpers live in the same file: `env_bool(name, default)` (line 21) normalizes `"1"|"true"|"yes"|"on"` to `True`, and `env_list(name, default)` splits comma-separated values into trimmed lists (line 25).

## Key files

- `backend/print_service/settings.py` — all Django settings, read from env vars; defines `DJANGO_ENV` and `PRODUCTION_MODE` booleans used as branching switches throughout.
- `backend/print_service/test_settings.py` — inherits everything from `settings.py` (`from .settings import *`) and overrides DB to `:memory:` SQLite, sets `FIELD_ENCRYPTION_KEY`, enables Epson/PayMongo mocks, and forces `CELERY_TASK_ALWAYS_EAGER = True`.
- `backend/print_service/test_postgres_settings.py` — inherits `test_settings.py` and swaps the database to PostgreSQL for concurrency regression suites.
- `backend/.env.example` — developer-facing template listing every env var with comments explaining each group (Django/DRF, business rules, Epson Connect, PayMongo, email, Redis/Celery, observability, encryption).
- `backend/.env` — local checked-in development values (SQLite, console mail, Epson mock mode, PayMongo mock mode, ConvertAPI token).
- `docker-compose.yml` — production stack; defines an `x-backend-environment` anchor that maps ~80 env vars into the backend/worker/beat services, using `${VAR:?error}` syntax to fail fast when required secrets are missing.
- `docker-compose.dev.yml` — development overlay that sets `DJANGO_ENV=development`, `DEBUG=True`, `DB_ENGINE=sqlite`, provider mock modes, and `LOG_FORMAT=text`.
- `.env.example` (repo root) — production Docker Compose template with instructions for generating `SECRET_KEY` and `FIELD_ENCRYPTION_KEY`.
- `.env.dev.example` (repo root) — development-only Compose template; never used in production.
- `backend/entrypoint.sh` — orchestrates startup: runs `validate_production` when `DJANGO_ENV=production`, waits for Postgres if `DB_ENGINE=postgres`, applies migrations/collectstatic/seed_demo conditionally, then execs gunicorn with `GUNICORN_WORKERS`, `GUNICORN_THREADS`, `GUNICORN_TIMEOUT`, `GUNICORN_KEEPALIVE` pulled from env.

## Architecture and conventions

**Single-file settings with env-driven defaults.** Every setting is declared once in `settings.py`. There are no per-environment modules beyond the two test settings files. Production vs development behavior is selected by `DJANGO_ENV` (defaulting to `development`) and the derived `PRODUCTION_MODE` boolean, which gates `DEBUG`, `SECURE_SSL_REDIRECT`, HSTS flags, session/CSRF cookie security, cache backend (Redis vs LocMem), Celery eager mode, and logging format (json vs text).

**Database selection is env-driven.** `DB_ENGINE` controls whether the `DATABASES` dict points at PostgreSQL or SQLite (line 93–114). In production `DB_ENGINE` defaults to `postgres`; in development it defaults to `sqlite`. The entrypoint mirrors this logic (line 14–18) before waiting for the DB.

**Secrets and service URLs are injected by Compose, not committed.** `docker-compose.yml` uses the `${VAR:?message}` form for required values (`SECRET_KEY`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `DB_PASSWORD`, `REDIS_PASSWORD`, `EPSON_API_KEY`, `EPSON_CLIENT_ID`, `EPSON_CLIENT_SECRET`, `PAYMONGO_SECRET_KEY`, `PAYMONGO_WEBHOOK_SECRET`, `FRONTEND_URL`, `DEFAULT_FROM_EMAIL`, `METRICS_TOKEN`), so Compose fails loudly at compose-up time instead of booting with empty credentials. Optional values use `${VAR:-default}`.

**Three layers of .env templates:**
1. `backend/.env.example` — per-process developer template (loaded by `load_dotenv` inside `settings.py`).
2. `backend/.env` — checked-in local dev values.
3. `.env.example` / `.env.dev.example` at repo root — consumed by `docker compose --env-file`, interpolated into the Compose YAML and passed as container environment variables.

**Feature toggles are env vars, not code branches.** Business and integration toggles such as `MIN_PARTIAL_PERCENT`, `DUPLEX_DISCOUNT_FACTOR`, `EPSON_MOCK_MODE`, `PAYMONGO_MOCK_MODE`, `PAYMONGO_SIMULATION_ENABLED`, `EMAIL_NOTIFICATIONS_ENABLED`, `ASYNC_FILE_PROCESSING_ENABLED`, `LEGACY_BEARER_EXCHANGE_ENABLED`, `METRICS_ENABLED`, and `RUN_MIGRATIONS` / `RUN_SEED_DEMO` are all read from env with typed defaults. This lets operators change behavior without redeploying.

**Test isolation via settings inheritance.** `test_settings.py` imports `*` from `settings.py` and only overrides what differs, so tests run against the same configuration surface as production while swapping DB, media roots (temp dir under `BASE_DIR`), throttling rates, and Celery broker to in-memory backends. `test_postgres_settings.py` extends that to exercise locking/concurrency against real Postgres.

**Startup validation.** `backend/entrypoint.sh` calls `python manage.py validate_production` when `DJANGO_ENV=production`, and the `DJANGO_ENV` value also drives the `validate_production` check command referenced from `production_checks.py`.

## Conventions and constraints

- **All runtime values come from environment variables**, read via `os.getenv` with explicit defaults in `settings.py`. No JSON/YAML/TOML config files are parsed at runtime.
- **`DJANGO_ENV` is the primary switch**: it must be one of `development` or `production` (the code does `DJANGO_ENV == "production"`); it defaults to `development` when unset.
- **Boolean env vars are normalized** through `env_bool`, accepting `"1"`, `"true"`, `"yes"`, `"on"` (case-insensitive, stripped). Any other value is `False`.
- **Comma-list env vars** are split and stripped via `env_list` (used for `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`).
- **Required secrets are enforced at Compose level** using `${VAR:?set ... in .env}`; Compose aborts if they are absent.
- **Production requires `DJANGO_ENV=production`** for `validate_production` to run in the entrypoint and for secure defaults (HSTS, SSL redirect, secure cookies, json logs, Redis cache, SMTP mail backend) to take effect.
- **`FIELD_ENCRYPTION_KEY` is mandatory in production** — `docker-compose.yml` uses `${FIELD_ENCRYPTION_KEY:?set FIELD_ENCRYPTION_KEY in .env}`, and the comment in `.env.example` warns it must be backed up separately because losing it makes stored credentials unrecoverable.
- **`MEDIA_ROOT` defaults differ by mode**: production defaults to `BASE_DIR/media/private`; development defaults to `BASE_DIR/media`.
- **Celery task limits are clamped** in settings: `CELERY_TASK_TIME_LIMIT` is `max(configured, EPSON_UPLOAD_TIMEOUT_SECONDS + 120)` and `CELERY_TASK_SOFT_TIME_LIMIT` is `min(max(...), CELERY_TASK_TIME_LIMIT - 30)`, enforcing a minimum bound regardless of env input.
- **`TEST_DB_*` env vars** (`TEST_DB_NAME`, `TEST_DB_USER`, `TEST_DB_PASSWORD`, `TEST_DB_HOST`, `TEST_DB_PORT`) control the PostgreSQL test database used by `test_postgres_settings.py`.
- **`VITE_API_URL`** is set in both `.env.example` and `.env.dev.example` and passed as a build arg to the frontend service so the frontend knows where the API lives.