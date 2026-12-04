---
kind: dependency_management
name: Python and Node.js Dependency Management via requirements.txt and package-lock.json
category: dependency_management
scope:
    - '**'
source_files:
    - backend/requirements.txt
    - backend/Dockerfile
    - frontend/package.json
    - frontend/package-lock.json
---

## What system/approach is used

The repository manages third-party dependencies for two separate runtimes using their standard tooling:

- **Backend (Django/Python)** — `pip` with a single flat `backend/requirements.txt` manifest. There is no `Pipfile`, `pyproject.toml`, `poetry.lock`, or vendored `vendor/` directory. The Dockerfile installs directly from this file.
- **Frontend (React/Vite/TypeScript)** — `npm` with `frontend/package.json` plus a committed `frontend/package-lock.json` (lockfileVersion 3). No `yarn.lock`, `pnpm-lock.yaml`, or `node_modules` in version control.

There is no private PyPI registry, no `pip.conf`, no `GOFLAGS=-insecure`, and no GOPRIVATE configuration anywhere in the repo — all packages come from public indexes (PyPI / npmjs.org).

## Key files and packages

- `backend/requirements.txt` — declares 16 runtime dependencies for the Django service: `Django>=5.2,<5.3`, `djangorestframework>=3.16,<4`, `celery[redis]>=5.4,<6`, `psycopg[binary]>=3.2,<4.0`, `pypdf>=4.3`, `pypdfium2>=4.30,<5`, `cryptography>=44,<47`, `prometheus-client>=0.21,<1`, etc.
- `backend/Dockerfile` — copies `requirements.txt` and runs `RUN pip install --no-cache-dir -r requirements.txt` (line 35–36), so the container image pins the resolved set at build time.
- `frontend/package.json` — declares production `dependencies` (react, axios, @radix-ui/*, tailwind-merge, lucide-react, qrcode.react, react-router-dom, sonner) and `devDependencies` (vite, vitest, typescript ~5.6.2, tailwindcss, postcss, autoprefixer, testing-library/*).
- `frontend/package-lock.json` — committed lockfile that records exact versions and integrity hashes for every transitive dependency; it is consumed by `npm ci` in CI and `node_modules/` is gitignored.

## Architecture and conventions

- **Single manifest per language.** Python has one `requirements.txt`; JavaScript has one `package.json`. There is no split between `requirements-dev.txt` / `requirements-test.txt` — test-only packages (`pytest`, `factory-boy`, `responses`) appear alongside runtime deps in the same file.
- **Upper-bound pinning on major/minor versions.** Every entry in `requirements.txt` uses a caret-style range with an explicit upper bound (e.g. `Django>=5.2,<5.3`, `celery[redis]>=5.4,<6`, `psycopg[binary]>=3.2,<4.0`, `cryptography>=44,<47`). This constrains upgrades to a single minor line rather than allowing arbitrary future releases.
- **Lockfile only for the frontend.** The backend does not commit a `requirements.lock` / `pipenv.lock` / `poetry.lock`; reproducibility relies on the Docker build step and the upper bounds in `requirements.txt`. The frontend commits `package-lock.json` so `npm ci` produces byte-identical trees.
- **No vendoring.** Neither `node_modules` nor a Python `vendor/` tree is tracked. Both are generated locally and excluded via `.gitignore` (the root `.gitignore` ignores `**/__pycache__`, `*.sqlite3`, `media/`, `staging/`, `.venv/`, and `node_modules/`).
- **Containerized install as the source of truth.** `backend/Dockerfile` is the authoritative installation point; `pip install -r requirements.txt` is invoked with `--no-cache-dir`, meaning the resulting image is reproducible from the manifest alone.

## Conventions and constraints observed

- Dependencies are declared as `name>=X.Y,<Z.W` ranges in `backend/requirements.txt`; there are no bare `name==X.Y.Z` pins except where a tight upper bound is needed.
- Extras are used where relevant: `celery[redis]`, `psycopg[binary]`.
- Frontend dependencies use caret ranges (`^1.1.2`, `~5.6.2`) in `package.json`; the lockfile resolves these to exact versions.
- No private registries, authentication tokens, or proxy settings are present in any config file checked into the repo.
- The `backend/.dockerignore` and root `.gitignore` keep generated artifacts out of version control, reinforcing that manifests + lockfiles are the only durable dependency declarations.