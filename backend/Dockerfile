# syntax=docker/dockerfile:1
#
# Print Service backend — Django 5 + DRF served by gunicorn.
#
#   docker build -t printservice-backend ./backend
#
# Runtime state lives on volumes:
#   /app/data   -> SQLite database (when DB_ENGINE=sqlite)
#   /app/media  -> uploaded order files
# Configure everything through environment variables (see ../.env.example).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# The backup profile uses PostgreSQL 16's client tools so pg_dump is never
# older than the bundled PostgreSQL 16 server. Derive the distribution codename
# from the base image instead of pinning one Debian release.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && install -d /usr/share/postgresql-common/pgdg \
    && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc \
        -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc \
    && . /etc/os-release \
    && echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt ${VERSION_CODENAME}-pgdg main" \
        > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-16 \
    && rm -rf /var/lib/apt/lists/*

# Dependencies first so source edits don't bust the layer cache.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Persistent runtime directories + an unprivileged user that owns them (named
# volumes inherit this ownership, so no root-owned bind-mount surprises).
RUN mkdir -p /app/data /app/media /app/staticfiles /backups /offsite /restore-media \
    && useradd --create-home --uid 1000 appuser \
    && chown -R appuser:appuser /app /backups /offsite /restore-media

RUN python -c "from pathlib import Path; p = Path('entrypoint.sh'); p.write_bytes(p.read_bytes().replace(b'\\r\\n', b'\\n'))" \
    && install -m 0755 entrypoint.sh /usr/local/bin/entrypoint.sh

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=8s --start-period=45s --retries=3 \
    CMD python -c "import urllib.request as u; r=u.Request('http://127.0.0.1:8000/api/health/ready/', headers={'X-Forwarded-Proto':'https'}); u.urlopen(r, timeout=4)"

ENTRYPOINT ["entrypoint.sh"]