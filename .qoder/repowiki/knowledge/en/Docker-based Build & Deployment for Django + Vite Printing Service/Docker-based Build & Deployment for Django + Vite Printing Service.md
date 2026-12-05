---
kind: build_system
name: Docker-based Build & Deployment for Django + Vite Printing Service
category: build_system
scope:
    - '**'
source_files:
    - docker-compose.yml
    - docker-compose.dev.yml
    - backend/Dockerfile
    - backend/entrypoint.sh
    - frontend/Dockerfile
    - frontend/package.json
    - frontend/vite.config.ts
    - backend/requirements.txt
    - backend/tools/run_backup.sh
    - DOCKER.md
    - SETUP.md
---

## What system/approach is used

The project has no Makefile, CI pipeline, or release automation. Build and deployment are entirely Docker/Compose-driven:
- Backend: Python 3.12-slim image → `pip install -r requirements.txt` → gunicorn serving Django 5 + DRF.
- Frontend: Node 22 Alpine → `npm ci` → `tsc -b && vite build` → nginx 1.27-alpine serves the static `dist/` bundle and reverse-proxies `/api` to the backend.
- Orchestration: `docker-compose.yml` (production) plus `docker-compose.dev.yml` (development override) compose a stack of `printservice-backend`, `printservice-worker`, `printservice-beat`, `printservice-frontend`, `printservice-db` (PostgreSQL 16), and `printservice-redis` (Redis 7).
- A separate `backend/tools/run_backup.sh` wrapper orchestrates a consistent backup by stopping writers and running the `backup` profile.

There is no CI/CD configuration in the repository — no `.github/workflows`, no Jenkinsfile, no CircleCI config, no Makefile targets. Versioning is minimal: `package.json` declares `"version": "1.0.0"`; images are tagged `printservice-backend:latest` / `printservice-frontend:latest`.

## Key files and packages

- `docker-compose.yml` — production Compose stack; defines all services, shared environment via `x-backend-environment` anchor, named volumes (`printservice-data`, `printservice-media`, `printservice-postgres`, `printservice-redis`, `printservice-backups`, `printservice-backups-offsite`, `printservice-restore-media`), healthchecks, logging drivers, and the `backup` profile.
- `docker-compose.dev.yml` — development override using SQLite (`DB_ENGINE=sqlite`), console email, EPSON/PAYMONGO mock modes, `DEBUG=True`, and exposes port `8080`. Uses `!reset` on `depends_on` to drop PostgreSQL from the default dev set.
- `backend/Dockerfile` — builds the backend image: installs `postgresql-client-16` (for `pg_dump` compatibility with the bundled PG 16 server), copies `requirements.txt` first for layer caching, creates `/app/data`, `/app/media`, `/app/staticfiles`, `/backups`, `/offsite`, `/restore-media`, normalizes CRLF on `entrypoint.sh`, switches to unprivileged `appuser` (uid 1000), exposes 8000, and sets a HEALTHCHECK against `/api/health/ready/`.
- `backend/entrypoint.sh` — runtime bootstrap: validates production config via `manage.py validate_production`, waits for Postgres if `DB_ENGINE=postgres`, short-circuits to `exec "$@"` when an explicit command is passed (Celery worker/beat), otherwise runs migrations, collects static files, optionally seeds demo data, then execs gunicorn with `gthread` workers.
- `frontend/Dockerfile` — two-stage build: `node:22-alpine` stage runs `npm ci` then `npm run build` with `ARG VITE_API_URL=/api` (overridable via Compose `args.VITE_API_URL`); `nginx:1.27-alpine` stage copies `nginx.conf` and the built `dist/` into `/usr/share/nginx/html`, exposes 80, and healthchecks `/readyz`.
- `frontend/package.json` — scripts: `dev` (`vite`), `build` (`tsc -b && vite build`), `preview` (`vite preview`), `test` (`vitest run`), `test:watch` (`vitest`), `check:file-url` (`node tools/check-file-url.mjs`).
- `frontend/vite.config.ts` — React plugin, `@` alias to `./src`, dev server on host `true` port `5173`, Vitest globals/jsdom setup.
- `backend/requirements.txt` — pinned ranges: `Django>=5.2,<5.3`, `djangorestframework>=3.16,<4`, `celery[redis]>=5.4,<6`, `redis>=5.0,<7`, `psycopg[binary]>=3.2,<4.0`, `gunicorn>=23.0,<24.0`, `prometheus-client>=0.21,<1`, etc.
- `backend/tools/run_backup.sh` — stops `printservice-backend`, `printservice-worker`, `printservice-beat`, then runs `docker compose --profile backup run --rm --no-deps printservice-backup`; restores writers on exit.
- `DOCKER.md` and `SETUP.md` — documented entry points: `docker compose up -d --build`, `--env-file .env.dev.example -f docker-compose.yml -f docker-compose.dev.yml up --build`, `docker compose exec ... python manage.py seed_demo`, `docker compose ps`, etc.

## Architecture and conventions

- **Two-image, one-stack model.** The backend image is reused for three roles — web (`gunicorn`), Celery worker, and Celery beat — differentiated only by the command passed through `entrypoint.sh` (`if [ "$#" -gt 0 ]; then exec "$@"`). This keeps migrations and collectstatic owned by the single backend service while worker/beat skip them.
- **Environment-driven configuration.** Almost every setting is an environment variable with defaults in `docker-compose.yml` (e.g. `GUNICORN_WORKERS:-3`, `CELERY_WORKER_CONCURRENCY:-4`, `REDIS_PASSWORD:?set a strong REDIS_PASSWORD in .env`). Production requires `SECRET_KEY`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `DB_PASSWORD`, `REDIS_PASSWORD`, `FIELD_ENCRYPTION_KEY`, `METRICS_TOKEN`, `DEFAULT_FROM_EMAIL`, and provider keys. Development uses `.env.dev.example` and flips `DJANGO_ENV=development`.
- **Health-first orchestration.** Every service declares a `healthcheck` (backend hits `/api/health/ready/`, frontend hits `/readyz`, DB uses `pg_isready`, Redis uses `redis-cli ping`), and `depends_on` uses `condition: service_healthy` so containers start in dependency order.
- **Persistent state on named volumes.** Database, media, Celery schedule (`/app/data/celerybeat-schedule`), backups (`/backups`), offsite destination (`/offsite`), and restore staging (`/restore-media`) are all named volumes — nothing is bind-mounted at the root level.
- **Frontend API base baked at build time.** `VITE_API_URL` is an `ARG` in `frontend/Dockerfile` (default `/api`), passed via `args.VITE_API_URL` in Compose. Same-origin requests let nginx proxy `/api` without CORS.
- **Unprivileged runtime user.** The backend image creates `appuser` (uid 1000) and chowns `/app`, `/backups`, `/offsite`, `/restore-media` so named volumes inherit correct ownership.
- **Logging** is centralized via `json-file` driver with `max-size: 10m` / `max-file: 5` for backend services and `max-file: 3` for frontend.
- **Backup workflow** is isolated behind the `backup` Compose profile and a shell wrapper that guarantees writer downtime before snapshotting.

## Conventions and constraints

- **No Makefile or CI exists.** All build/launch commands are documented in `DOCKER.md` and `SETUP.md` as `docker compose` invocations; there is no automated test or deploy step in the repository.
- **Production vs development split via Compose overlays.** `docker-compose.yml` is the production baseline; `docker-compose.dev.yml` is layered on top with `docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build`. The dev file explicitly excludes PostgreSQL via `profiles: ["postgres"]` and resets `depends_on` with `!reset`.
- **Secrets must be supplied externally.** Required variables use the `${VAR:?message}` syntax in Compose, forcing operators to provide `.env` values rather than shipping secrets.
- **Image tags are `:latest`.** No semantic versioning or digest pinning is applied to `printservice-backend:latest` / `printservice-frontend:latest`.
- **Dependency ranges are enforced at install time.** `requirements.txt` and `package.json` use strict upper bounds (e.g. `Django>=5.2,<5.3`, `celery[redis]>=5.4,<6`, `redis>=5.0,<7`), so `pip install` / `npm ci` will fail outside those ranges.
- **Entry point behavior is deterministic.** `backend/entrypoint.sh` always validates production config, waits for Postgres when needed, honors `RUN_MIGRATIONS` and `RUN_SEED_DEMO`, and finally execs gunicorn — unless an explicit command is passed, in which case it delegates immediately (used by worker/beat).
- **Health endpoints are mandatory.** Both images declare `HEALTHCHECK` directives pointing at `/api/health/ready/` (backend) and `/readyz` (frontend); Compose `healthcheck` blocks mirror these paths.