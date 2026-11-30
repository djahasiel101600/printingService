# Docker Deployment

This project ships as two containers published through the shared **cloudflared
tunnel** on the external `jdp-network`:

| Service | Image | Role | Network |
|---------|-------|------|---------|
| `printservice-frontend` | nginx + built SPA | Serves the React app and reverse-proxies `/api`, `/django-admin`, `/static`, `/media` to the backend. **This is the tunnel ingress target.** | `default`, `jdp-network` |
| `printservice-backend` | Django 5 + gunicorn | REST API, Django admin, uploaded media. | `default` |
| `printservice-db` | postgres:16-alpine | Production database. | `default` |

```
                    ┌───────────────────────── jdp-network (external) ─────────────────────────┐
 Cloudflare ──────▶ │ cloudflared ──▶ printservice-frontend:80 ──▶ printservice-backend:8000   │
 tunnel             │                   (nginx: SPA + /api proxy)      (gunicorn: API)         │
                    └───────────────────────────────────────────────────────────────────────────┘
                                                        └──▶ printservice-db:5432
```

---

## 1. Prerequisites

* Docker + Docker Compose v2.24+ (the development override uses Compose's `!reset` tag)
* The external network must exist (created once per host):
  ```bash
  docker network create jdp-network
  ```
* A cloudflared tunnel that is attached to `jdp-network`.

## 2. Configure

```bash
cp .env.example .env
```

Edit `.env` and at minimum set:

* `SECRET_KEY` — generate one:
  ```bash
  python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
  ```
* `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `FRONTEND_URL`
  — use the public hostname wired to the tunnel (e.g. `print.jdp-homelab.space`).

> **Business rules are DB-backed.** `MIN_PARTIAL_PERCENT` /
> `DUPLEX_DISCOUNT_FACTOR` only seed the `PricingSettings` row on the *first*
> migration; after that, edit prices and payment knobs in the app at
> **Admin → Pricing** (`/admin/pricing`). The counter's scan-to-print poster is
> on **Admin → API Settings** ("Scan to print" card) and points customers at
> `/q`.

> **Important:** cloudflared forwards the original public hostname as the `Host`
> header. It **must** appear in `ALLOWED_HOSTS`, otherwise Django rejects every
> request with `400 DisallowedHost`.

## 3. Point the tunnel at the frontend

In your `cloudflared` config, add an ingress rule for the hostname:

```yaml
tunnel: <your-tunnel-id>
credentials-file: /etc/cloudflared/<your-tunnel-id>.json

ingress:
  - hostname: print.jdp-homelab.space
    service: http://printservice-frontend:80   # service name = DNS name on jdp-network
  # ... your other projects ...
  - service: http_status:404
```

> The container name is `printservice-frontend`; on `jdp-network` it resolves to
> the frontend. `originRequest` defaults are fine — nginx already forwards the
> `X-Forwarded-*` headers Django needs.
## 4. Run

```bash
docker compose up -d --build
```

Then open `https://print.jdp-homelab.space`.

### First-time setup (create the admin)

A fresh deployment has **no admin user and no pricing rules**. Bootstrap it one
of two ways:

**1. Setup wizard (recommended).** Open `https://<your-host>/setup` and create
the shop administrator from the browser. It is a one-time page: the backend
returns `403` as soon as an admin exists, so it can never mint extra admins. The
account it creates is a full owner (API admin **and** `/django-admin/`). Pricing
rules still need seeding once:

```bash
docker compose exec printservice-backend python manage.py seed_demo
```

**2. Seed the demo data.** `seed_demo` creates the pricing rules *and* known
accounts — convenient for a demo, but **change these passwords before exposing
the site**, since they are public defaults:

| Role | Email | Password |
|------|-------|----------|
| Admin | `admin@print.local` | `admin1234` |
| Client | `client@example.com` | `client1234` |

```bash
docker compose exec printservice-backend python manage.py seed_demo
```

Set `RUN_SEED_DEMO=true` in `.env` to run it automatically on the next boot
(idempotent).

> The `seed_demo` admin has shop-admin rights in the app but is **not** a Django
> `is_staff` user, so it cannot open `/django-admin/`. The setup-wizard account
> can. Use `python manage.py createsuperuser` if you need an extra Django admin.

## 5. Useful commands

```bash
docker compose logs -f printservice-backend     # tail backend logs
docker compose logs -f printservice-frontend    # tail nginx logs
docker compose exec printservice-backend python manage.py migrate
docker compose exec printservice-backend python manage.py collectstatic --noinput
docker compose up -d --build                    # rebuild after code changes
```

Expose the app on the host for local testing (without the tunnel) by
uncommenting the `ports` mapping on `printservice-frontend` in
`docker-compose.yml` (`8080:80`), then browse `http://localhost:8080`.

---

## Database

**PostgreSQL (production default).** The production Compose file always starts
PostgreSQL and stores its data in the `printservice-postgres` volume. Uploaded
files live in `printservice-media` at `/app/media` (Django's production
`MEDIA_ROOT` is `/app/media/private`). Neither volume may be baked into an image.

**SQLite (development only).** `docker-compose.dev.yml` switches the backend,
worker, and beat services to `/app/data/db.sqlite3` in `printservice-data`. Use
the dedicated development environment template so production-only required
variables do not need real credentials:

```bash
docker compose --env-file .env.dev.example -f docker-compose.yml -f docker-compose.dev.yml up --build
```

The values in `.env.dev.example` are development-only placeholders. Production
startup rejects SQLite, provider mocks, and console email.

For a one-time migration of an existing local SQLite database into PostgreSQL,
capture and verify a backup first, then use Django's data tools during a
maintenance window:

```bash
docker compose exec printservice-backend python manage.py dumpdata \
  --exclude contenttypes --exclude auth.permission --indent 2 > backup.json
# Apply PostgreSQL migrations, then load into the maintenance database:
docker compose exec -T printservice-backend python manage.py loaddata - < backup.json
```

Verify row counts, order/payment/sales-ledger totals, and media checksums before
enabling writes on PostgreSQL. Historical hard-deleted orders cannot be
reconstructed. See the backup and restore runbook below for ongoing protection.

---

## Encrypted backup and restore

### Coverage and consistency

`backend/tools/backup.py` creates one bundle containing:

- a PostgreSQL `pg_dump --format=custom` archive;
- a tar archive of the complete private media tree, including empty directories;
- an authenticated JSON manifest with database/file counts, SHA-256 checksums,
  migration count, financial totals, release ID, and configuration **names**.

The payload is encrypted with AES-256-GCM and the manifest is authenticated with
HMAC-SHA256. No passwords, tokens, cookies, customer contact details, `.env`
files, or encryption keys are stored in a bundle. Plaintext exists only in a
private staging directory that is removed after encryption.

A consistent snapshot requires all application writers to be stopped. The host
wrapper `backend/tools/run_backup.sh` stops the backend, Celery worker, and beat
with a 660-second grace period, runs the backup, and restarts them in an `EXIT`
trap even when the backup fails. Do not invoke `backup.py` directly against a
live, writable stack. External database writers must also be quiesced.

### Keys and offsite storage

Generate a dedicated backup key and keep an offline copy in the operator's
secret vault:

```bash
python -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
```

Set exactly one of `BACKUP_ENCRYPTION_KEY` or `BACKUP_ENCRYPTION_KEY_FILE`.
This key is independent of `FIELD_ENCRYPTION_KEY`. A restored database still
needs the original `FIELD_ENCRYPTION_KEY` to decrypt Epson credentials; neither
key belongs in the backup bundle.

The default Compose profile copies verified bundles from `/backups` to the
separate `/offsite` volume. Two volumes on one host are **not** disaster
protection. Before production, mount external/object storage at `/offsite` with
a deployment-specific Compose override, restrict access, enable versioning or
immutable retention, and test retrieval from that destination. The tool refuses
a local-only run and fails if the offsite copy cannot be verified.

Provision at least enough free space for the uncompressed database/media tar,
the encrypted local bundle, and the offsite copy simultaneously.

### Service policy and ownership

| Control | Production target |
|--------|-------------------|
| Recovery point objective (RPO) | 24 hours; daily verified offsite backup |
| Recovery time objective (RTO) | 4 hours from incident declaration to validated service |
| Schedule | 02:15 Asia/Manila daily (18:15 UTC) |
| Local retention | 30 days, never delete the newest 7 valid bundles |
| Offsite retention | 90 days plus 12 monthly copies, enforced by external storage policy |
| Restore owner | Primary on-call engineer; secondary shop owner |
| Drill cadence | Quarterly and after backup, storage, or major schema changes |

Backup/restore failures return a nonzero exit code and emit safe JSON. Set
`BACKUP_ALERT_WEBHOOK_URL` to an operator-controlled JSON webhook for paging.
Also alert independently when the newest verified offsite bundle is older than
26 hours or the last full restore drill is older than 90 days; a failed webhook
or stopped host scheduler must not silently satisfy the RPO.

### Schedule with cron

Run as a dedicated host account with Docker access. `flock` prevents overlapping
runs; adapt the checkout path and log destination to the host:

```cron
# /etc/cron.d/printservice-backup
15 2 * * * /usr/bin/flock -n /run/printservice-backup.lock /bin/sh /opt/printingService/backend/tools/run_backup.sh >> /var/log/printservice-backup.log 2>&1
```

Ensure the host timezone is `Asia/Manila`, or change the schedule and document
the equivalent UTC time. Monitor both the exit status and offsite bundle age.

### Schedule with systemd

Create `/etc/systemd/system/printservice-backup.service`:

```ini
[Unit]
Description=Print Service encrypted database and media backup
After=docker.service network-online.target
Requires=docker.service

[Service]
Type=oneshot
User=backupops
Group=docker
WorkingDirectory=/opt/printingService
ExecStart=/usr/bin/flock -n /run/printservice-backup.lock /bin/sh /opt/printingService/backend/tools/run_backup.sh
Nice=10
```

Create `/etc/systemd/system/printservice-backup.timer`:

```ini
[Unit]
Description=Daily Print Service backup at 18:15 UTC

[Timer]
OnCalendar=*-*-* 18:15:00 UTC
Persistent=true
Unit=printservice-backup.service

[Install]
WantedBy=timers.target
```

Replace `backupops`/`docker` with the host's actual dedicated backup account and
docker group, then enable the timer:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now printservice-backup.timer
sudo systemctl start printservice-backup.service  # first verified run
```

### Manual backup and verification

After rebuilding the backend image, run:

```bash
docker compose build printservice-backend
sh backend/tools/run_backup.sh
```

The command prints the local and offsite bundle paths. Verify a bundle without
changing PostgreSQL or media (this still decrypts and extracts to temporary
storage):

```bash
docker compose --profile backup run --rm --no-deps --entrypoint python \
  printservice-backup tools/restore.py /backups/<backup-id> --verify-only
```

A successful verification reports `backup_verified`, the database migration
count, financial totals, media file count, and media SHA-256. Checksum, manifest
HMAC, encryption-tag, archive-path, database-dump, and media-checksum failures
all abort before any restore target is changed.

### Full staging restore drill

Perform this drill on a staging host or with isolated staging targets. Never
point it at the source database. The restore command deliberately refuses the
source database name and every non-empty database/media target.

1. Reconstruct configuration from `.env.example` and the secret vault. Restore
   the original `FIELD_ENCRYPTION_KEY`, database/Redis credentials, Django
   secret, provider keys, SMTP credentials, and metrics token. The manifest only
   lists required variable names; it never supplies secret values.
2. Select a bundle whose offsite copy has been retrieved and run `--verify-only`.
3. Create a new empty PostgreSQL target using the database container's admin
   user:

   ```bash
   docker compose exec printservice-db sh -c \
     'createdb -U "$POSTGRES_USER" printservice_restore_drill'
   ```

4. Restore the database and media into the dedicated drill volume:

   ```bash
   docker compose --profile backup run --rm --no-deps --entrypoint python \
     printservice-backup tools/restore.py /backups/<backup-id> \
     --database-name printservice_restore_drill --media-dir /restore-media
   ```

   The first drill uses the empty `printservice-restore-media` volume. For later
   drills, use a staging deployment with a fresh drill volume; do not reuse or
   clear a production media volume.
5. Confirm Django loads against the restored database/media:

   ```bash
   docker compose --profile backup run --rm --no-deps --entrypoint python \
     -e DB_NAME=printservice_restore_drill -e MEDIA_ROOT=/restore-media \
     printservice-backup manage.py check
   ```

6. Compare the restore command's `financial_totals` and media checksum with the
   bundle manifest. Spot-check critical aggregates through PostgreSQL:

   ```bash
   docker compose exec printservice-db sh -c '
     psql -U "$POSTGRES_USER" -d printservice_restore_drill -c "
       SELECT count(*) AS orders, COALESCE(sum(subtotal),0) AS subtotal_cents,
              COALESCE(sum(amount_paid),0) AS paid_cents FROM orders_order;
       SELECT status, count(*) AS payments, COALESCE(sum(amount),0) AS amount_cents
         FROM payments_payment GROUP BY status ORDER BY status;
       SELECT kind, count(*) AS entries, COALESCE(sum(amount),0) AS amount_cents
         FROM payments_salesentry GROUP BY kind ORDER BY kind;"'
   ```

7. Start an isolated backend against the restored targets and smoke-test login,
   an order detail with private media, the sales ledger, and printer settings.
   Record the bundle ID, checksums, totals, elapsed restore time, operator, and
   any defects. Remove only the disposable drill database/volume after evidence
   is retained.

For disaster cutover, freeze writes, take and verify a final backup, restore to a
fresh production database and media volume, repeat the checks above, then switch
`DB_NAME`/volume configuration and restart. The tool never overwrites a live
database or non-empty media directory; cutover is an explicit operator action.

---

## Health checks

| Container | Probe |
|-----------|-------|
| `printservice-backend` | `http://127.0.0.1:8000/api/health/` |
| `printservice-frontend` | `http://127.0.0.1/` |
| `printservice-db` | `pg_isready` |

```bash
docker compose ps        # STATES should show "healthy"
```

---

## Connecting the Epson printer

`EPSON_MOCK_MODE=True` simulates printing, so nothing else is needed to try the
app. To print for real:

1. Put your **application** credentials in `.env` (create the app at the
   [Epson developer portal](https://developer.epsonconnect.com/) → *My Apps*):

   ```env
   EPSON_MOCK_MODE=False
   EPSON_API_KEY=<api key>
   EPSON_CLIENT_ID=<client id>
   EPSON_CLIENT_SECRET=<client secret>
   ```

   then recreate the backend so the new env is picked up:

   ```bash
   docker compose up -d --force-recreate printservice-backend
   ```

2. Register the printer to Epson Connect with the Epson account that will own
   the jobs, then connect it from the app: **Admin → API Settings → Epson device
   authorization → Get authorization URL → Open Epson sign-in**.

   Before handing you a link, that button pre-flights the app credentials
   against Epson's token endpoint — if they are wrong or rotated you get an
   explanatory error instead of a browser dropped on Epson's `error400` page.

   Epson Connect API v2 has **no password grant** — the device token can only be
   minted through this authorization-code flow, so `EPSON_DEVICE_GRANT=password`
   always fails with `unsupported_grant_type`.

   The resulting refresh token is stored encrypted in PostgreSQL and renews itself,
   so it does **not** need to be copied into `.env`. It survives rebuilds through
   the `printservice-postgres` volume. Keep `FIELD_ENCRYPTION_KEY` in a separate
   secret vault; restoring the database without the same key makes the token
   unrecoverable.

3. Confirm with **Test Epson Connection** — all four checks should pass.

> The `redirect_uri` is `$FRONTEND_URL/epson/callback` unless you set
> `EPSON_REDIRECT_URI`. It must **byte-for-byte match** the "Redirect URI" saved
> on the Epson app — otherwise the sign-in page answers `invalid_request` /
> `Forbidden`, and the token exchange fails with `invalid_client`.

---

## Files

| File | Purpose |
|------|---------|
| `docker-compose.yml` | Service definitions, `jdp-network`, volumes |
| `.env.example` | Template for all runtime configuration |
| `backend/Dockerfile` | Django + gunicorn image |
| `backend/entrypoint.sh` | Wait for DB → migrate → collectstatic → gunicorn |
| `backend/tools/backup.py` | Create an encrypted, verified PostgreSQL-and-media bundle |
| `backend/tools/restore.py` | Verify a bundle and restore only to explicit staging targets |
| `backend/tools/run_backup.sh` | Quiesce writers, run the backup, and always restart service |
| `backend/.dockerignore` | Keeps the build context lean |
| `frontend/Dockerfile` | Multi-stage Vite build → nginx |
| `frontend/nginx.conf` | SPA host + reverse proxy to the backend |
| `frontend/.dockerignore` | Keeps the build context lean |