---
kind: build_system
name: Docker-based Build & Deployment (Django + Vite/React, Compose Stack)
category: build_system
scope:
    - '**'
source_files:
    - backend/Dockerfile
    - backend/entrypoint.sh
    - backend/requirements.txt
    - frontend/Dockerfile
    - frontend/package.json
    - frontend/vite.config.ts
    - docker-compose.yml
    - docker-compose.dev.yml
    - DOCKER.md
    - SETUP.md
    - backend/tools/run_backup.sh
    - backend/tools/backup.py
    - backend/tools/restore.py
---

## What system/approach is used

The project is built and deployed as a **multi-container Docker stack** orchestrated by Docker Compose. There are no Makefiles or CI pipelines in the repository; the build surface consists of:

- `backend/Dockerfile` — Python 3.12 slim image with pip-installed Django dependencies.
- `frontend/Dockerfile` — two-stage: `node:22-alpine` builds the Vite/React SPA, then `nginx:1.27-alpine` serves it.
- `docker-compose.yml` — production stack (backend, worker, beat, frontend, PostgreSQL, Redis).
- `docker-compose.dev.yml` — development override (SQLite, mock providers, console email, port mapping).
- `backend/entrypoint.sh` — container bootstrap script (wait for DB, migrate, collectstatic, gunicorn).
- `backend/tools/run_backup.sh`, `backend/tools/backup.py`, `backend/tools/restore.py` — backup/restore tooling invoked via a Compose profile.

## Key files and packages

| File | Role |
|------|------|
| `backend/Dockerfile` | Base image, dependency install, user setup, healthcheck, entrypoint install |
| `backend/entrypoint.sh` | Startup orchestration (DB wait → migrate → collectstatic → gunicorn) |
| `backend/requirements.txt` | Pinned dependency ranges (`Django>=5.2,<5.3`, `celery[redis]>=5.4,<6`, etc.) |
| `frontend/Dockerfile` | Multi-stage Vite build + nginx runtime |
| `frontend/package.json` | Scripts: `dev`, `build` (`tsc -b && vite build`), `test` (`vitest run`) |
| `frontend/vite.config.ts` | Vite config with `@` alias, jsdom vitest environment |
| `docker-compose.yml` | Full service graph, shared env block, volumes, networks, profiles |
| `docker-compose.dev.yml` | Dev overrides using Compose v2.24+ `!reset` tag |
| `DOCKER.md` | Deployment, backup/restore, health-check, and troubleshooting runbook |
| `SETUP.md` | Local dev, env vars, seed data, Epson/PayMongo setup |
| `backend/tools/run_backup.sh` | Wrapper that quiesces writers, runs `backup.py`, restarts services |
| `backend/tools/backup.py` | Creates AES-256-GCM encrypted bundle (pg_dump + media tar + manifest) |
| `backend/tools/restore.py` | Verify-only and staged restore into explicit targets |

## Architecture and conventions

### Image construction

- Backend image uses `python:3.12-slim`; dependencies are copied and installed before source (`COPY requirements.txt` first) to preserve layer cache on code changes.
- The backend image installs `postgresql-client-16` so `pg_dump` matches the bundled server version; the Debian codename is derived from `/etc/os-release` rather than pinning a release.
- A non-root `appuser` (uid 1000) owns `/app`, `/backups`, `/offsite`, `/restore-media`. Persistent directories `/app/data`, `/app/media`, `/app/staticfiles` are created at build time.
- CRLF normalization of `entrypoint.sh` happens inside the image (`python -c ... replace(b'\r\n', b'\n')`).
- Frontend uses a multi-stage build: `node:22-alpine` stage runs `npm ci` then `npm run build` (which itself runs `tsc -b && vite build`); the runtime stage is `nginx:1.27-alpine` serving `dist`.
- The frontend API base URL is baked at build time via `ARG VITE_API_URL=/api` (overridable through Compose `args.VITE_API_URL`).

### Service composition

- `printservice-backend` — gunicorn process, binds `0.0.0.0:${PORT:-8000}` with `--worker-class gthread`, workers/threads/timeout/keepalive read from env.
- `printservice-worker` — same image, command `celery -A print_service worker --queues=default,printing,notifications,maintenance`.
- `printservice-beat` — `celery -A print_service beat` with schedule persisted to `/app/data/celerybeat-schedule`.
- `printservice-frontend` — nginx SPA host; also reverse-proxies `/api`, `/django-admin`, `/static`, `/media` to the backend.
- `printservice-db` — `postgres:16-alpine`.
- `printservice-redis` — `redis:7-alpine` with appendonly and `requirepass`.
- `printservice-backup` — `profiles: ["backup"]`, runs `tools/backup.py`; not part of the default stack.

Environment variables are centralized in the `x-backend-environment` anchor and spread across services via YAML anchors (`<<: *backend-environment`). Required secrets use `${VAR:?error}` syntax so Compose fails fast if unset.

### Entrypoint behavior

`entrypoint.sh` performs these steps in order:
1. If `DJANGO_ENV=production`, run `python manage.py validate_production`.
2. Default `DB_ENGINE` to `postgres` in prod, `sqlite` otherwise.
3. If `DB_ENGINE=postgres`, poll `DB_HOST:DB_PORT` until reachable (up to 60 iterations, 2s sleep).
4. If an explicit command was passed (Celery containers), skip migrations and exec the command.
5. Otherwise, if `RUN_MIGRATIONS=true`, run `migrate --noinput` then `collectstatic --noinput`.
6. If `RUN_SEED_DEMO=true`, run `seed_demo`.
7. `exec gunicorn print_service.wsgi:application ...`.

### Health checks

Each service declares a healthcheck:
- Backend: HTTP GET to `http://127.0.0.1:8000/api/health/ready/` with `X-Forwarded-Proto: https`.
- Frontend: `wget --spider http://127.0.0.1/readyz`.
- DB: `pg_isready`.
- Redis: `redis-cli ping`.
- Worker: `celery inspect ping`.
- Beat: `test -s /app/data/celerybeat-schedule`.

### Logging

Backend and frontend logging use the `json-file` driver with `max-size: 10m` and `max-file` rotation (5 for backend, 3 for frontend).

### Backup/restore

- `run_backup.sh` stops backend/worker/beat with a 660-second grace period, invokes `backup.py`, and restarts them in an `EXIT` trap even on failure.
- `backup.py` produces a PostgreSQL custom-format dump, a tar of the private media tree (including empty dirs), and an authenticated JSON manifest (counts, SHA-256 checksums, migration count, financial totals, release ID, configuration names). Payload is AES-256-GCM encrypted; manifest HMAC-SHA256 authenticated.
- `restore.py` refuses the source database name and any non-empty target; verifies manifest/HMAC, encryption tag, dump, financial totals, migration count, and every media checksum before restoring.
- Retention policy documented in `DOCKER.md`: RPO 24h, RTO 4h, daily offsite, 30-day local retention keeping newest 7 bundles, quarterly restore drills.

### Conventions and constraints observed

- Dependencies are pinned with range constraints (e.g. `Django>=5.2,<5.3`, `celery[redis]>=5.4,<6`) in `requirements.txt`; `package-lock.json` pins the frontend.
- Production requires PostgreSQL; SQLite is only enabled by `docker-compose.dev.yml`.
- Production startup rejects SQLite, provider mocks, and console email (enforced by `validate_production` called from the entrypoint when `DJANGO_ENV=production`).
- Secrets are injected exclusively through environment variables; `.env.example` is the template, never committed secrets.
- No ports are published in the production compose file; ingress goes through cloudflared to the frontend on `jdp-network` (an external network declared in compose).
- The frontend is the single ingress target; nginx proxies `/api`, `/django-admin`, `/static`, `/media` to the backend.
- Celery worker/beat share the backend image but pass an explicit command, which short-circuits the web-only startup path in `entrypoint.sh`.
- `RUN_MIGRATIONS=false` is set on worker and beat services so only the backend applies migrations.
- Volume names (`printservice-data`, `printservice-media`, `printservice-postgres`, `printservice-redis`, `printservice-backups`, `printservice-backups-offsite`, `printservice-restore-media`) are declared centrally.
- Healthchecks use `interval`/`timeout`/`start_period`/`retries` consistently across services.
- Development uses Compose v2.24+ features (`!reset` tag) to override `depends_on` without duplicating the whole service block.