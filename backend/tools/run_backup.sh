#!/bin/sh
# Stop every database/media writer, create one consistent backup, then restore
# service even when the backup fails. Run from any directory on the Compose host.
set -eu

PROJECT_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
COMPOSE_FILE=${COMPOSE_FILE:-docker-compose.yml}
WRITERS="printservice-backend printservice-worker printservice-beat"

cd "$PROJECT_ROOT"

cleanup() {
    status=$?
    trap - EXIT INT TERM
    echo "[backup-wrapper] restarting application writers" >&2
    if ! docker compose -f "$COMPOSE_FILE" up -d $WRITERS; then
        echo "[backup-wrapper] ERROR: application writers require manual restart" >&2
        if [ "$status" -eq 0 ]; then
            status=1
        fi
    fi
    exit "$status"
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

echo "[backup-wrapper] ensuring PostgreSQL is running" >&2
docker compose -f "$COMPOSE_FILE" up -d printservice-db

echo "[backup-wrapper] stopping application writers for a consistent snapshot" >&2
docker compose -f "$COMPOSE_FILE" stop --timeout 660 $WRITERS

echo "[backup-wrapper] creating encrypted database-and-media backup" >&2
docker compose -f "$COMPOSE_FILE" --profile backup run --rm --no-deps printservice-backup

echo "[backup-wrapper] backup completed and offsite copy verified" >&2
