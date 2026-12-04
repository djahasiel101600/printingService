---
kind: build_system
name: Docker Compose + Multi-Stage Container Build for Django Backend and Vite/React Frontend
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
    - DOCKER.md
---

## Build & Artifact Management Overview

The PrintEasy Print Service is built and deployed entirely through **Docker Compose** with per-service `Dockerfile`s. There is no Makefile, no CI pipeline file (no `.github/workflows`), no `build.sh`, and no cross-compilation tooling in the repository — the build system is the compose stack plus the two Dockerfiles.

### What is used

- **Backend image**: `python:3.12-slim` → installs `requirements.txt` via pip, copies source, creates `/app/data`, `/app/media`, `/app/staticfiles`, `/backups`, `/offsite`, `/restore-media`, runs `entrypoint.sh` as unprivileged user `appuser` (uid 1000). The image also bundles `postgresql-client-16` so the backup profile can run `pg_dump` against a PostgreSQL 16 server.
- **Frontend image**: multi-stage build using `node:22-alpine` to run `npm ci` then `npm run build` (which runs `tsc -b && vite build`), then serves the resulting `dist/` from `nginx:1.27-alpine`. The API base URL is injected at build time via the `VITE_API_URL` build arg (default `/api`).
- **Orchestration**: `docker-compose.yml` defines six services (`printservice-backend`, `printservice-worker`, `printservice-beat`, `printservice-frontend`, `printservice-db` on `postgres:16-alpine`, `printservice-redis` on `redis:7-alpine`) plus a `backup` profile that runs `backend/tools/backup.py`.
- **Development override**: `docker-compose.dev.yml` uses Compose v2.24+ `!reset` to drop production-only `depends_on` entries, switches `DJANGO_ENV=development`, `DB_ENGINE=sqlite`, enables Epson/PayMongo mocks and console email, and exposes port `8080:80` on the frontend. PostgreSQL is gated behind the `postgres` profile.
- **Runtime entrypoint**: `backend/entrypoint.sh` validates production config (`validate_production`), waits for Postgres if `DB_ENGINE=postgres`, conditionally runs `migrate` / `collectstatic` / `seed_demo`, then execs gunicorn with `gthread` workers. If any arguments are passed (Celery worker/beat), it skips web-only steps and just executes them.

### Key files

- `docker-compose.yml` — production service graph, shared environment block `x-backend-environment`, healthchecks, volumes, networks (`default` + external `jdp-network`).
- `docker-compose.dev.yml` — development overlay using `!reset` and SQLite.
- `backend/Dockerfile` — Python 3.12 backend image.
- `backend/entrypoint.sh` — startup orchestration script.
- `frontend/Dockerfile` — Node 22 build stage + nginx runtime stage.
- `frontend/package.json` — scripts: `dev`, `build` (`tsc -b && vite build`), `preview`, `test` (`vitest run`), `test:watch`, `check:file-url`.
- `frontend/vite.config.ts` — React plugin, `@` alias to `./src`, test globals/jsdom setup.
- `DOCKER.md` — deployment documentation covering prerequisites, tunnel wiring, first-time setup, database, encrypted backup/restore, health checks, Epson integration, and a file reference table.
- `backend/tools/backup.py` and `backend/tools/run_backup.sh` — encrypted bundle creation and host wrapper that quiesces writers before backing up.

### Architecture and conventions

- **Two images, one compose stack.** The backend image is reused by three services (`backend`, `worker`, `beat`) via different commands; the frontend image is a single nginx container. This avoids duplicating dependency installation.
- **Configuration via environment variables only.** All secrets and toggles flow through `.env` / `.env.example` / `.env.dev.example`; the compose file documents required vs optional variables and fails loudly when required ones are missing (`:?set ... in .env`).
- **Healthchecks everywhere.** Every service declares a `healthcheck`: the backend polls `/api/health/ready/`, the frontend polls `/readyz`, Redis uses `redis-cli ping`, Postgres uses `pg_isready`. Services depend on each other's health (`condition: service_healthy`).
- **Multi-stage frontend build.** Source never reaches the runtime image; only `dist/` is copied into nginx.
- **Unprivileged runtime.** The backend image creates `appuser` (uid 1000) and chowns all writable directories; named volumes inherit this ownership.
- **Backup/restore as a Compose profile.** The `backup` profile adds a dedicated service running `tools/backup.py` with read-only media volume and separate offsite volume; `run_backup.sh` stops the backend, worker, and beat with a 660-second grace period before invoking it.
- **No CI or automated release pipeline.** There is no `.github/workflows`, no `Makefile`, no `build*.sh`, no version pinning of images beyond the base tags, and no registry push step. Rebuilding is done manually via `docker compose up -d --build` (documented in `DOCKER.md`).

### Conventions and constraints observed

- Production requires `SECRET_KEY`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `DB_PASSWORD`, `REDIS_PASSWORD`, `PAYMONGO_SECRET_KEY`, `PAYMONGO_WEBHOOK_SECRET`, `DEFAULT_FROM_EMAIL`, and `METRICS_TOKEN`; the compose file enforces these with `${VAR:?message}`.
- `DJANGO_ENV=production` triggers `validate_production` and defaults `DB_ENGINE=postgres`; `development` defaults to `sqlite`.
- Migrations and static collection run only when `RUN_MIGRATIONS=true` (default) and are skipped for Celery worker/beat containers (`RUN_MIGRATIONS=False`).
- The frontend API URL is baked at build time via `ARG VITE_API_URL=/api`; default `/api` keeps requests same-origin so nginx can proxy without CORS.
- No ports are published in production; ingress goes through an external cloudflared tunnel attached to the `jdp-network` network.
- Backup bundles use AES-256-GCM encryption and HMAC-SHA256 manifest authentication; the tool refuses to restore to a live database or non-empty media directory.
- Health probes are defined both in the `Dockerfile` (backend, frontend) and duplicated in `docker-compose.yml` for the compose-level healthcheck.