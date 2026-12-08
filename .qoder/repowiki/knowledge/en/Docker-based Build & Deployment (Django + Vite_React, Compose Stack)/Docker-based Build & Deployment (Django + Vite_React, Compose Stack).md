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
    - backend/tools/run_backup.sh
    - backend/tools/backup.py
    - backend/tools/restore.py
    - DOCKER.md
    - SETUP.md
---

## What system/approach is used

The project has no Makefile or CI pipeline. Build and deployment are driven entirely by **Docker**:

- Backend image: `backend/Dockerfile` — Python 3.12 slim, installs `requirements.txt`, copies source, creates an unprivileged `appuser`, and sets `entrypoint.sh` as the container entry point.
- Frontend image: `frontend/Dockerfile` — multi-stage build using `node:22-alpine` to run `npm ci && npm run build`, then a runtime stage based on `nginx:1.27-alpine` that serves the built SPA and reverse-proxies `/api`, `/django-admin`, `/static`, `/media` to the backend.
- Orchestration: `docker-compose.yml` (production) and `docker-compose.dev.yml` (development override).
- Entrypoint bootstrapping: `backend/entrypoint.sh` waits for PostgreSQL, runs migrations, collects static files, optionally seeds demo data, then execs gunicorn.
- Documentation of the whole flow lives in `DOCKER.md` and `SETUP.md`.

There is no separate CI configuration file in the repository; the documented workflow is `docker compose up -d --build` from the repo root.

## Key files and packages

| File | Role |
|------|------|
| `backend/Dockerfile` | Builds the Django/gunicorn image; pins `python:3.12-slim`, installs `postgresql-client-16` for backups, creates `/app/data`, `/app/media`, `/app/staticfiles`, `/backups`, `/offsite`, `/restore-media` owned by uid 1000 `appuser`. |
| `backend/entrypoint.sh` | Production config validation (`validate_production`), DB wait loop, `migrate`, `collectstatic`, optional `seed_demo`, then `gunicorn print_service.wsgi:application` with `--worker-class gthread`, workers/threads/timeout/keep-alive read from env. |
| `backend/requirements.txt` | Declares `Django>=5.2,<5.3`, DRF, simplejwt, cors-headers, Pillow, pypdf/pypdfium2, requests, python-dotenv, gunicorn, psycopg[binary], celery[redis], redis, cryptography, filetype, prometheus-client. |
| `frontend/Dockerfile` | Two-stage: `node:22-alpine` build stage running `npm ci` then `npm run build` (which runs `tsc -b && vite build`); nginx runtime stage copying `dist` into `/usr/share/nginx/html`. The API base URL is baked at build time via `ARG VITE_API_URL=/api`. |
| `frontend/package.json` | Scripts: `dev` (vite), `build` (tsc + vite), `preview`, `test` (vitest), `check:file-url`. Dependencies include React 18, react-router-dom, axios, @tanstack/react-query, Radix UI, tailwind-merge. |
| `frontend/vite.config.ts` | React plugin, `@` alias to `./src`, dev server on port 5173, vitest globals/jsdom setup. |
| `docker-compose.yml` | Defines `printservice-backend`, `printservice-worker`, `printservice-beat`, `printservice-backup` (profile `backup`), `printservice-frontend`, `printservice-db` (postgres:16-alpine), `printservice-redis` (redis:7-alpine). Uses YAML anchors for shared environment blocks. No ports published; ingress goes through cloudflared on external network `jdp-network`. |
| `docker-compose.dev.yml` | Development overrides: `DJANGO_ENV=development`, `DEBUG=True`, SQLite, mock Epson/PayMongo, console email, single worker/concurrency, exposes frontend port 8080, excludes postgres service behind profile `postgres`. Requires Docker Compose v2.24+ for `!reset`. |
| `backend/tools/run_backup.sh` | Host wrapper that stops backend/worker/beat with a 660s grace period, runs `tools/backup.py`, and restarts them in an EXIT trap. |
| `backend/tools/backup.py` / `restore.py` | Encrypted (AES-256-GCM) bundle of pg_dump custom archive + media tar + authenticated JSON manifest (SHA-256 checksums, migration count, financial totals, release ID). |
| `DOCKER.md` | Full operational runbook: prerequisites, env setup, tunnel wiring, first-time setup, health checks, backup/restore drill, cron/systemd scheduling. |

## Architecture and conventions

### Image layering convention
Both Dockerfiles copy dependency manifests (`requirements.txt`, `package.json` + `package-lock.json`) before the rest of the source so that source edits do not bust the pip/npm cache layer. Comments in both files explicitly state this intent.

### Multi-stage frontend build
The frontend is compiled once during the image build; the runtime image only contains the nginx binary plus the static `dist` output. The API base URL is injected at build time via `VITE_API_URL` (default `/api`), which keeps requests same-origin so nginx can proxy them without CORS.

### Shared backend image, different commands
`docker-compose.yml` builds the backend image once and reuses it for four services: the gunicorn web process, a Celery worker, a Celery beat scheduler, and a one-shot backup runner. Worker/beat containers pass an explicit command after the entrypoint, which short-circuits the migration/collectstatic/gunicorn block and just executes the passed command.

### Environment-driven configuration
All runtime behavior is controlled by environment variables defined in `x-backend-environment` anchor and `.env.example`. Required production variables use `${VAR:?set ...}` syntax so Compose fails fast if they are missing. The development override uses `DJANGO_ENV=development` to skip `validate_production` and switch to SQLite.

### Health checks everywhere
Every service defines a health check: backend polls `/api/health/ready/`, frontend polls `/readyz` via wget, postgres uses `pg_isready`, redis uses `redis-cli ping`, worker uses `celery inspect ping`, beat checks the schedule file exists.

### Persistent volumes
Data, media, postgres, redis, backup bundles, offsite storage, and restore staging are all named volumes declared at the bottom of `docker-compose.yml`. Neither database nor media may be baked into an image.

### Non-root user
The backend image creates uid 1000 `appuser` and chowns `/app`, `/backups`, `/offsite`, `/restore-media`; named volumes inherit this ownership so bind-mounts are never root-owned.

### Backup/restore policy
RPO = 24 hours daily at 02:15 Asia/Manila (18:15 UTC), RTO = 4 hours, local retention 30 days with minimum 7 valid bundles retained, offsite retention 90 days plus 12 monthly copies enforced externally. Backups are triggered via cron or systemd timer calling `run_backup.sh`, which quiesces writers before invoking `backup.py`.

## Conventions and constraints

- **Build the stack with Compose**: `docker compose up -d --build` from the repo root; individual images can also be built with `docker build -t printservice-backend ./backend` and `docker build -t printservice-frontend ./frontend` (documented in each Dockerfile header).
- **Frontend build script is `npm run build`**, which runs `tsc -b && vite build`; output lands in `frontend/dist/`.
- **Backend dependencies are pinned with ranges** in `requirements.txt` (e.g. `Django>=5.2,<5.3`, `gunicorn>=23.0,<24.0`, `psycopg[binary]>=3.2,<4.0`, `celery[redis]>=5.4,<6`, `redis>=5.0,<7`, `cryptography>=44,<47`).
- **Production requires PostgreSQL**; SQLite is development-only and rejected by `validate_production` when `DJANGO_ENV=production`.
- **Required secrets must be present**: `SECRET_KEY`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `DB_PASSWORD`, `REDIS_PASSWORD`, `FIELD_ENCRYPTION_KEY`, `METRICS_TOKEN`, `DEFAULT_FROM_EMAIL`, and provider keys (`EPSON_*`, `PAYMONGO_*`) fail Compose startup via `${VAR:?...}`.
- **No ports are published** in production; the frontend is the sole ingress target for the cloudflared tunnel on the external `jdp-network`.
- **Worker/beat disable migrations**: they set `RUN_MIGRATIONS=False` because the backend service owns `migrate` and `collectstatic`.
- **Backup service is opt-in**: it is gated behind the `backup` Compose profile and is excluded from the default stack.
- **Health probes are part of the image**: `HEALTHCHECK` directives exist in both Dockerfiles and are mirrored in Compose service definitions.
- **Logging is centralized**: backend and frontend services use `json-file` driver with `max-size: 10m` and `max-file` limits.
- **Development requires Docker Compose v2.24+** because the dev override uses the `!reset` tag to replace `depends_on` lists.
- **Database migration order rule**: apply backend migrations before deploying the frontend so catalogue endpoints and order snapshot fields are available (stated in `SETUP.md`).
- **Restore safety rules**: `restore.py` refuses the source database name and every non-empty database/media target, verifies manifest HMAC, encryption tag, database dump, financial totals, migration count, and every media checksum before reporting success.
- **Backup consistency rule**: the host wrapper must be used rather than invoking `backup.py` directly against a live, writable stack; external database writers must also be quiesced.