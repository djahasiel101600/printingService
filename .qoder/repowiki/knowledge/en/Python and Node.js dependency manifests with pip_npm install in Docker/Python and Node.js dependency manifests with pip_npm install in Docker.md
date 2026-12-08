---
kind: dependency_management
name: Python and Node.js dependency manifests with pip/npm install in Docker
category: dependency_management
scope:
    - '**'
source_files:
    - backend/requirements.txt
    - backend/Dockerfile
    - backend/.dockerignore
    - frontend/package.json
    - frontend/package-lock.json
    - frontend/Dockerfile
---

## What system/approach is used

The repository has two independent dependency-management surfaces:

- **Backend (Python/Django)** — dependencies are declared in a single flat `backend/requirements.txt` and installed via `pip install -r requirements.txt` inside the backend Docker image.
- **Frontend (React/Vite/TypeScript)** — dependencies are declared in `frontend/package.json` and installed via `npm ci` from `frontend/package-lock.json` during the frontend Docker build.

There is no vendoring of Python packages, no `pyproject.toml`, no Poetry/Pipenv lockfile, and no private PyPI registry configured. The only lockfile present is the npm `package-lock.json` for the frontend.

## Key files and packages

- `backend/requirements.txt` — the canonical list of runtime Python dependencies (Django, DRF, SimpleJWT, cors-headers, Pillow, pypdf, pypdfium2, requests, python-dotenv, gunicorn, psycopg[binary], celery[redis], redis, cryptography, filetype, prometheus-client).
- `backend/Dockerfile` — installs Python deps with `pip install --no-cache-dir -r requirements.txt` on top of `python:3.12-slim`.
- `backend/.dockerignore` — excludes `.venv`, `venv`, `__pycache__`, `db.sqlite3`, `media`, `staticfiles`, `.env*`, `.git`, `*.log` so local virtualenvs and generated state are never baked into images.
- `frontend/package.json` — declares `dependencies` (Radix UI primitives, @tanstack/react-query, axios, lucide-react, qrcode.react, react, react-dom, react-router-dom, sonner, tailwind-merge) and `devDependencies` (testing-library, types/node, vite plugins, autoprefixer, postcss, tailwindcss, typescript, vitest).
- `frontend/package-lock.json` — the npm lockfile that pins exact transitive versions; copied alongside `package.json` before `npm ci`.
- `frontend/Dockerfile` — copies `package.json` and `package-lock.json`, runs `npm ci`, then builds with `npm run build`; uses `node:22-alpine` for the build stage and `nginx:1.27-alpine` for runtime.

## Architecture and conventions

**Version pinning style.**
- Backend uses *upper-bound ranges* rather than exact pins: e.g. `Django>=5.2,<5.3`, `djangorestframework>=3.16,<4`, `celery[redis]>=5.4,<6`, `psycopg[binary]>=3.2,<4.0`, `cryptography>=44,<47`. A few entries use bare minimums (`django-cors-headers>=4.4`, `Pillow>=10.4`, `requests>=2.32`, `python-dotenv>=1.0`, `gunicorn>=23.0,<24.0`, `redis>=5.0,<7`, `pypdf>=4.3`, `filetype>=1.2,<2`, `prometheus-client>=0.21,<1`).
- Frontend uses caret ranges (`^`) for all packages in both `dependencies` and `devDependencies`, relying on `package-lock.json` to freeze the resolved tree at install time.

**No lockfile for Python.** There is no `requirements.lock`, `poetry.lock`, or `Pipfile.lock`; reproducibility relies on the upper bounds in `requirements.txt` plus the fixed base image tag `python:3.12-slim`.

**No vendoring.** No `vendor/` directory, no submodules, and no private index configuration (`PIP_INDEX_URL`, `PIP_EXTRA_INDEX_URL`, `GOFLAGS=-insecure`, etc.) is present anywhere in the repo. All packages are pulled from their public registries (PyPI, npm).

**Build-time caching convention.** Both Dockerfiles copy the manifest file(s) first and run the package manager before copying source code, so dependency resolution is cached across rebuilds when source changes but manifests do not.

**Virtual env exclusion.** `backend/.dockerignore` explicitly ignores `.venv` and `venv`, meaning local virtual environments are not part of the build context and are expected to be created per environment rather than committed.

## Conventions and constraints observed

- Python dependencies live only in `backend/requirements.txt`; there is no `setup.py`, `pyproject.toml`, or `Pipfile`.
- Frontend dependencies live only in `frontend/package.json`; there is no Yarn/pnpm lockfile.
- The frontend build always uses `npm ci` (not `npm install`), which enforces an exact match against `package-lock.json`.
- The backend build always uses `pip install --no-cache-dir -r requirements.txt`, so no pip cache layer is persisted in the image.
- Base image tags are pinned (`python:3.12-slim`, `node:22-alpine`, `nginx:1.27-alpine`), providing a second layer of determinism for the Python side.
- No private registry or authentication configuration is present; all third-party packages come from public sources.