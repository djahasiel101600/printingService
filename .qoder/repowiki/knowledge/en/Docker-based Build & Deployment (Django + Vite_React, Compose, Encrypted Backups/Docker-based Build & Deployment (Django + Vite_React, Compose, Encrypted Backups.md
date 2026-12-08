---
kind: build_system
name: Docker-based Build & Deployment (Django + Vite/React, Compose, Encrypted Backups)
category: build_system
scope:
    - '**'
source_files:
    - backend/Dockerfile
    - backend/entrypoint.sh
    - backend/requirements.txt
    - frontend/Dockerfile
    - frontend/package.json
    - frontend/nginx.conf
    - docker-compose.yml
    - docker-compose.dev.yml
    - backend/tools/backup.py
    - backend/tools/restore.py
    - backend/tools/run_backup.sh
    - .env.example
    - .env.dev.example
    - DOCKER.md
---

## What system/approach is used

The project has no Makefile or CI pipeline in the repository. Build and deployment are entirely Docker- and Docker Compose-driven:

- **Backend**: Python 3.12 (`python:3.12-slim`) image built from `backend/Dockerfile`, using `pip` with a pinned `requirements.txt`. The runtime is Django 5.2 served by gunicorn (`gthread` worker class) via `backend/entrypoint.sh`.
- **Frontend**: Multi-stage build — Node 22 (`node:22-alpine`) runs `npm ci` then `vite build`; the resulting static bundle is copied into an `nginx:1.27-alpine` runtime that also reverse-proxies `/api`, `/django-admin`, `/static`, `/media` to the backend.
- **Orchestration**: `docker-compose.yml` defines the production stack; `docker-compose.dev.yml` overlays development overrides (SQLite, provider mocks, console email, port mapping).
- **Deployment surface**: No container ports are published. The frontend is the single ingress target for a shared external `jdp-network` consumed by a cloudflared tunnel (documented in `DOCKER.md`).
- **Backup/restore**: A dedicated `backup` profile runs `backend/tools/backup.py` (encrypted PostgreSQL dump + media tar + authenticated manifest) and `backend/tools/run_backup.sh` quiesces writers before invoking it. Restore is via `backend/tools/restore.py` against explicit staging targets only.

## Key files and packages

| File | Role |
|------|------|
| `backend/Dockerfile` | Base image, apt deps (PostgreSQL 16 client), pip install, unprivileged `appuser`, HEALTHCHECK, ENTRYPOINT |
| `backend/entrypoint.sh` | Wait-for-db → migrate → collectstatic → seed_demo → exec gunicorn |
| `backend/requirements.txt` | Pinned dependency ranges (Django 5.2, DRF 3.16, Celery 5.4, Redis 5.x, cryptography 44–46, …) |
| `frontend/Dockerfile` | Two-stage build: `node:22-alpine` → `npm ci` + `npm run build`; `nginx:1.27-alpine` serving `dist` |
| `frontend/package.json` | Scripts: `dev`, `build` (`tsc -b && vite build`), `test` (`vitest run`), `preview` |
| `frontend/nginx.conf` | SPA host + reverse proxy rules to backend |
| `docker-compose.yml` | Production services: backend, worker, beat, backup, frontend, db (postgres:16-alpine), redis (redis:7-alpine); volumes, networks, healthchecks, logging |
| `docker-compose.dev.yml` | Dev overlay: SQLite, mocks, `!reset` depends_on, port 8080:80, postgres behind `postgres` profile |
| `backend/tools/backup.py` | Encrypted bundle creator (AES-256-GCM + HMAC-SHA256 manifest) |
| `backend/tools/restore.py` | Verify-only and staged restore entry point |
| `backend/tools/run_backup.sh` | Host wrapper: stop writers with 660s grace, run backup, restart on EXIT trap |
| `.env.example` / `.env.dev.example` | Required env vars template per environment |
| `DOCKER.md` | Full deployment, backup/restore, health-check, and Epson setup documentation |

## Architecture and conventions

### Image construction

- Both `Dockerfile`s use the `# syntax=docker/dockerfile:1` directive and copy dependency manifests (`requirements.txt`, `package.json`+`package-lock.json`) before source code so edits do not bust the layer cache.
- Backend installs `postgresql-client-16` from the PGDG repo derived from `VERSION_CODENAME` rather than pinning a Debian release.
- Backend creates `/app/data`, `/app/media`, `/app/staticfiles`, `/backups`, `/offsite`, `/restore-media` and an unprivileged `appuser` (uid 1000) that owns them; containers run as this user.
- Frontend sets `ARG VITE_API_URL=/api` and `ENV VITE_API_URL=${VITE_API_URL}`, baked at build time so API calls stay same-origin and avoid CORS.

### Entrypoint behavior

`backend/entrypoint.sh` enforces a strict startup sequence:

1. If `DJANGO_ENV=production`, call `validate_production`.
2. Default `DB_ENGINE=postgres` in production, `sqlite` otherwise.
3. For Postgres, poll `DB_HOST:DB_PORT` up to 60s before proceeding.
4. If the container was invoked with arguments (Celery worker/beat), skip migrations/collectstatic and `exec "$@"` directly.
5. Otherwise: `migrate --noinput`, `collectstatic --noinput`, optional `seed_demo`.
6. `exec gunicorn print_service.wsgi:application` with `--worker-class gthread`, workers/threads/timeout/keep-alive all sourced from env (`GUNICORN_WORKERS`, `GUNICORN_THREADS`, `GUNICORN_TIMEOUT`, `GUNICORN_KEEPALIVE`).

### Compose service model

- `printservice-backend`: web process, applies migrations, collects static.
- `printservice-worker`: `celery -A print_service worker --queues=default,printing,notifications,maintenance` with `RUN_MIGRATIONS=False`.
- `printservice-beat`: `celery -A print_service beat` with schedule persisted to `/app/data/celerybeat-schedule`.
- `printservice-backup`: `profiles=["backup"]`, runs `tools/backup.py`, mounts media read-only plus backup/offsite/restore volumes.
- `printservice-frontend`: depends on backend being healthy; exposes no ports in production.
- `printservice-db`: `postgres:16-alpine` with `pg_isready` healthcheck.
- `printservice-redis`: `redis:7-alpine` with `--appendonly yes --appendfsync everysec --requirepass $REDIS_PASSWORD`.

All services share a common `x-backend-environment` anchor; required secrets use `${VAR:?message}` to fail fast if unset.

### Health checks

- Backend: HTTP GET `http://127.0.0.1:8000/api/health/ready/` with `X-Forwarded-Proto=https`.
- Frontend: `wget --spider http://127.0.0.1/readyz`.
- DB: `pg_isready`.
- Redis: `redis-cli ping`.
- Worker: `celery inspect ping`.
- Beat: `test -s /app/data/celerybeat-schedule`.

### Logging

All services use `json-file` driver with `max-size: 10m` / `max-file: 5` (backend) or `3` (frontend).

### Backup policy (enforced by tooling)

- Bundle contains pg_dump custom-format archive, tar of private media (including empty dirs), and an authenticated JSON manifest (counts, SHA-256 checksums, migration count, financial totals, release ID, config names).
- Payload encrypted AES-256-GCM; manifest authenticated HMAC-SHA256. Plaintext staging dir removed after encryption.
- `run_backup.sh` stops backend, worker, and beat with a 660-second grace period and uses an `EXIT` trap to always restart them even on failure.
- Restore refuses the source database name and any non-empty database/media target; `--verify-only` never changes state.
- RPO = 24h daily (02:15 Asia/Manila), local retention 30 days keeping newest 7, offsite retention 90 days + 12 monthly copies.

## Conventions and constraints

- **No Makefile, no CI YAML** — builds and deployments are driven exclusively by `docker compose` commands documented in `DOCKER.md`.
- **Environment variables over secrets files** — every runtime setting is injected via `environment:` blocks reading from `.env`/`.env.dev.example`; required values use `${VAR:?…}` to abort early.
- **Production defaults are strict** — `DJANGO_ENV=production` triggers `validate_production`, rejects SQLite/provider mocks/console email; dev mode is opt-in via `docker-compose.dev.yml`.
- **Celery containers reuse the backend image** but override `command` and set `RUN_MIGRATIONS=False`; only the web service performs migrations and `collectstatic`.
- **No ports published in production** — the frontend is reached through the external `jdp-network` and cloudflared tunnel; `ports` mapping is commented out and only enabled locally.
- **Dependency version pinning** — `requirements.txt` uses upper-bounded ranges (e.g. `Django>=5.2,<5.3`, `djangorestframework>=3.16,<4`, `celery[redis]>=5.4,<6`, `redis>=5.0,<7`, `cryptography>=44,<47`); frontend uses `package-lock.json` with `npm ci`.
- **Unprivileged runtime** — backend image creates `appuser` (uid 1000) and switches `USER appuser` before `EXPOSE`/`ENTRYPOINT`.
- **Health probes are mandatory** — every service declares a `healthcheck`; Compose `depends_on` uses `condition: service_healthy`.
- **Backup/restore is operator-gated** — the `backup` profile must be explicitly selected; `run_backup.sh` is the supported invocation path, not direct `backup.py` usage against a live stack.
- **Frontend API URL is baked at build time** via `ARG VITE_API_URL` defaulting to `/api`, keeping requests same-origin so nginx can proxy without CORS.