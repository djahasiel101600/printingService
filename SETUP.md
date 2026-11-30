# Print Service — Setup & Configuration Guide

This guide covers everything needed to run the full application locally, including optional integrations with Epson Connect and PayMongo.

> **Deploying with Docker?** See [DOCKER.md](DOCKER.md) for the containerized
> setup published through the shared `jdp-network` + Cloudflare tunnel
> (`docker compose up -d --build`).

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [Prerequisites](#2-prerequisites)
3. [Quick Start (Mock Mode)](#3-quick-start-mock-mode)
4. [Backend Configuration](#4-backend-configuration)
5. [Frontend Configuration](#5-frontend-configuration)
6. [Database Setup & Seeding](#6-database-setup--seeding)
7. [Running the Application](#7-running-the-application)
8. [Epson Connect API Setup (Optional)](#8-epson-connect-api-setup-optional)
9. [PayMongo Integration Setup (Optional)](#9-paymongo-integration-setup-optional)
10. [Email Notifications (Optional)](#10-email-notifications-optional)
11. [Production Deployment Notes](#11-production-deployment-notes)
12. [Troubleshooting](#12-troubleshooting)
13. [Backup and Restore](#13-backup-and-restore)

---

## 1. Architecture Overview

| Layer | Technology | Purpose |
|-------|-----------|---------|
| Backend | Django 5.2 + Django REST Framework | API, business logic, database |
| Frontend | React 18 + Vite + TypeScript | User interface |
| UI Components | Shadcn UI + Tailwind CSS | Styled components |
| Auth | JWT (simplejwt) | User authentication |
| Database | SQLite (dev) / PostgreSQL (prod) | Data storage |
| External | Epson Connect API v2 | Print job submission |
| External | PayMongo API | QR Ph payments |

**Project Structure:**
```
printingService/
├── backend/               # Django REST API
│   ├── apps/
│   │   ├── accounts/      # User management & auth
│   │   ├── catalogue/     # Fixed-price products & admin management
│   │   ├── orders/        # Order workflow & files
│   │   ├── payments/      # PayMongo integration
│   │   ├── pricing/       # Quotation engine
│   │   └── printing/      # Epson Connect integration
│   ├── print_service/     # Project settings
│   ├── requirements.txt
│   └── .env.example
├── frontend/              # React + Vite
│   ├── src/
│   │   ├── components/    # UI components (shadcn)
│   │   ├── pages/         # Route pages
│   │   └── lib/           # API client, types, utils
│   └── package.json
└── openapi.spec           # Epson Connect API reference
```

---

## 2. Prerequisites

Ensure the following are installed:

| Tool | Minimum Version | Download |
|------|----------------|----------|
| Python | 3.11+ | https://python.org |
| Node.js | 18+ | https://nodejs.org |
| npm | 9+ | Included with Node.js |
| Git | Any | https://git-scm.com |

Verify installations:
```bash
python --version    # Python 3.11+
node --version      # v18+
npm --version       # 9+
```

---

## 3. Quick Start (Mock Mode)

The application runs with **mock integrations** by default — no external API keys required.

### Step 1: Clone and setup backend

```bash
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Copy environment file
cp .env.example .env

# Run migrations
python manage.py migrate
```

### Step 2: Setup frontend

```bash
cd frontend

# Install dependencies
npm install

# Copy environment file
cp .env.example .env
```

### Step 3: Seed demo data

```bash
cd backend
python manage.py seed_demo
```

This creates:
- Default pricing rules
- Admin account: `admin@print.local` / `admin1234`
- Demo client: `client@example.com` / `client1234`

### Step 4: Run both servers

```bash
# Terminal 1 — Backend
cd backend
python manage.py runserver

# Terminal 2 — Frontend
cd frontend
npm run dev
```

### Step 5: Access the app

- Frontend: http://localhost:5173
- Backend API: http://127.0.0.1:8000/api
- Django Admin: http://127.0.0.1:8000/admin
- Quick-print wizard (what the counter QR code opens): http://localhost:5173/q
- Admin pricing page: http://localhost:5173/admin/pricing
- Admin catalogue: http://localhost:5173/admin/catalogue
- Catalogue ordering: http://localhost:5173/order?mode=catalogue
- Staff accounts (add an approver who can approve orders): http://localhost:5173/admin/users

---

## 4. Backend Configuration

Create `backend/.env` from `.env.example`:

```bash
cp backend/.env.example backend/.env
```

### Required Settings

| Variable | Default | Description |
|----------|---------|-------------|
| `SECRET_KEY` | `dev-insecure-secret-key-change-me` | Django secret key (change in production!) |
| `DEBUG` | `True` | Set `False` in production |
| `ALLOWED_HOSTS` | `127.0.0.1,localhost` | Comma-separated allowed hosts |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173,...` | Frontend origins for CORS |

### Business Rules (DB-backed)

Pricing rules and the global pricing knobs live in the **database**, not the
environment. Edit them at runtime from **Admin → Pricing** (`/admin/pricing`):

- **Price rules** — price per printed side for each paper/color/quality
  combination (seeded once with `python manage.py seed_demo`).
- **Double-sided factor** — multiplier applied to duplex jobs (default `0.90`).
- **Minimum down payment** — smallest QR Ph partial payment, as a % of the
  subtotal (default `50`).
- **Fallback price per side** — charged when no rule matches (default `500`
  centavos / ₱5.00).

Catalogue products are separate from these per-side rules. Shop admins manage their
fixed unit prices, quantity limits, print defaults, instructions, and optional cover
photos at **Admin → Catalogue** (`/admin/catalogue`). Catalogue orders snapshot the
pricing values at creation, so later product edits or archival never reprice existing
orders. Catalogue quantity means finished pieces; Epson `copies` is always forced to `1`.

The `MIN_PARTIAL_PERCENT` and `DUPLEX_DISCOUNT_FACTOR` environment variables
are **only read once**, by migration `pricing.0002`, to seed the singleton row
on first deploy — after that the DB value always wins, so changing the env
vars has no effect.

### Generating a Secret Key

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

---

## 5. Frontend Configuration

Create `frontend/.env` from `.env.example`:

```bash
cp frontend/.env.example frontend/.env
```

| Variable | Default | Description |
|----------|---------|-------------|
| `VITE_API_URL` | `http://127.0.0.1:8000/api` | Backend API base URL |

> **Important:** No trailing slash in the URL.

---

## 6. Database Setup & Seeding

### Migrations

```bash
cd backend
python manage.py migrate
```

This creates tables for:
- Users & authentication
- Catalogue products, optional cover photos, and the non-overwriting 2x2 ID Picture seed
- Pricing rules
- Orders, files, specifications, and catalogue snapshots
- Payments
- Print jobs
- Admin logs

### Seed Demo Data

```bash
python manage.py seed_demo
```

**What it creates:**

**Pricing Rules** (price per printed side in centavos):

| Paper | Type | Color | Quality | Price (PHP) |
|-------|------|-------|---------|-------------|
| A4 | Plain | Mono | Normal | ₱3.00 |
| A4 | Plain | Mono | Draft | ₱2.50 |
| A4 | Plain | Mono | High | ₱5.00 |
| A4 | Plain | Color | Normal | ₱10.00 |
| A4 | Plain | Color | Draft | ₱8.00 |
| A4 | Plain | Color | High | ₱15.00 |
| Letter | Plain | Mono | Normal | ₱3.00 |
| Letter | Plain | Color | Normal | ₱10.00 |
| A3 | Plain | Mono | Normal | ₱6.00 |
| A3 | Plain | Color | Normal | ₱20.00 |
| Any | Photo | Color | High | ₱35.00 |

**User Accounts:**

| Role | Email | Password |
|------|-------|----------|
| Admin | `admin@print.local` | `admin1234` |
| Client | `client@example.com` | `client1234` |

### Catalogue Product Seed

Migrations automatically create the featured **2x2 ID Picture** catalogue product
at **₱30.00 per piece** with quantity bounds **1–99**. The seed uses `get_or_create`
by slug (`2x2-id-picture`) and never overwrites an existing admin-edited product.
No extra seed command is required after `python manage.py migrate`.

Manage or archive products from **Admin → Catalogue**. Archiving deactivates a
product for new orders but preserves historical order snapshots. The homepage shows
all active products and gives featured products a badge and highlighted styling.
Selecting **Order this service** opens catalogue ordering with that product already
selected.

A catalogue order cannot be approved until staff upload the shop-prepared layout
through **Upload prepared layout** on its source file. If the shop prints the job
directly in-house, a shop admin can choose **Complete In-House** from the Review
Queue card or the pending review order. This also requires the prepared layout,
marks the order completed, and creates no Epson print job.

### Catalogue Cover Photos

Migration `catalogue.0003_product_cover_image` adds an optional cover photo to each
product. Run `python manage.py migrate` before using the updated catalogue UI or API.

- Upload, preview, replace, or remove covers in the product editor at
  **Admin → Catalogue**. Django admin also shows a cover preview.
- Accepted formats are JPEG, PNG, and WebP, with matching filename extensions.
  The server rejects invalid images, files larger than **5 MB**, and images larger
  than **20 megapixels**.
- Files are stored under `MEDIA_ROOT/catalogue/products/<product-slug>/` with
  unique filenames. The Docker deployment persists them in the `printservice-media`
  volume and serves `/media/` through nginx.
- Public catalogue responses include `cover_image_url`, or `null` when no cover is
  set. Featured products and the catalogue order selector display this photo.
- Admin create/update requests may use multipart `cover_image`. Omitting it keeps
  the existing photo; JSON `{"cover_image": null}` removes it. Successful replacement
  or removal deletes the old file after the database transaction commits.

Cover photos are presentation-only and are not copied into order price snapshots.

### Customize Seed Data

Override defaults via environment variables:

```bash
SEED_ADMIN_EMAIL=my@email.com SEED_ADMIN_PASSWORD=secure123 python manage.py seed_demo
```

| Variable | Default | Description |
|----------|---------|-------------|
| `SEED_ADMIN_EMAIL` | `admin@print.local` | Admin email |
| `SEED_ADMIN_PASSWORD` | `admin1234` | Admin password |
| `SEED_CLIENT_EMAIL` | `client@example.com` | Demo client email |
| `SEED_CLIENT_PASSWORD` | `client1234` | Demo client password |

---

## 7. Running the Application

### Development Mode

**Terminal 1 — Backend:**
```bash
cd backend
source venv/bin/activate  # Windows: venv\Scripts\activate
python manage.py runserver
```

**Terminal 2 — Frontend:**
```bash
cd frontend
npm run dev
```

### Useful Management Commands

```bash
# Sync print job statuses from Epson
python manage.py sync_print_jobs

# Create a superuser (alternative to seed_demo)
python manage.py createsuperuser

# Check model/migration drift
python manage.py makemigrations --check --dry-run

# Run backend tests
python manage.py test

# Run frontend tests (from the repository root)
npm --prefix frontend test
```

### Build for Production

```bash
cd frontend
npm run build
```

Output goes to `frontend/dist/`.

---

## 8. Epson Connect API Setup (Optional)

To use a real Epson printer, disable mock mode and connect the device.

### Step 1: Create an application in the Epson developer portal

1. Sign in at the [Epson Connect API developer portal](https://developer.epsonconnect.com/)
2. Go to **My Apps → Create a New App**
3. Fill in the three fields the portal asks for:

   | Portal field | What to enter |
   |--------------|---------------|
   | Application Name | any name, e.g. `PrintEasy` |
   | Application Overview | a short description of how the app uses the API |
   | **Redirect URI** | the **exact** URL Epson should return the admin to, e.g. `https://print.jdp-homelab.space/epson/callback` |

4. Copy the credentials the app page shows:

   | Portal value | `.env` variable |
   |--------------|-----------------|
   | Client ID | `EPSON_CLIENT_ID` |
   | Client Secret | `EPSON_CLIENT_SECRET` |
   | API Key | `EPSON_API_KEY` |

> ⚠️ The **Redirect URI** is the usual cause of failures. If the `redirect_uri`
> sent by the app is not the exact URI saved on the Epson app, the sign-in page
> answers `invalid_request` / `Forbidden`, and the token exchange answers
> `invalid_client`. Set `EPSON_REDIRECT_URI` to that same registered value —
> it defaults to `<FRONTEND_URL>/epson/callback` when left blank. Also
> make sure `EPSON_CLIENT_SECRET` is copied in full (it is long and easy to
> truncate).

### Step 2: Register the printer

Register the printer to Epson Connect with the Epson account that will own the
print jobs ([how to register a device](https://www.epsonconnect.com/guide/en/html/p01.htm)).
Check [compatible models](https://developer.epsonconnect.com/portals/compatibleModels) first.

That account's `…@print.epsonconnect.com` address is the printer's **Email-Print**
address — it is *not* an API login, and no password is involved anywhere.

### Step 3: Configure Environment

Update `backend/.env`:

```env
# Disable mock mode
EPSON_MOCK_MODE=False

# API endpoints (defaults shown)
EPSON_API_BASE=https://api.epsonconnect.com/api/2
EPSON_UPLOAD_BASE=https://upload.epsonconnect.com
EPSON_AUTH_BASE=https://auth.epsonconnect.com

# App credentials from Step 1
EPSON_API_KEY=your-api-key
EPSON_CLIENT_ID=your-client-id
EPSON_CLIENT_SECRET=your-client-secret
# Exact callback URL registered as "Redirect URI" on the Epson app
EPSON_REDIRECT_URI=https://print.jdp-homelab.space/epson/callback
```

### Step 4: Connect the printer (device authorization)

Epson Connect API v2 issues **device tokens only through the authorization-code
flow** — there is no password grant, so `EPSON_DEVICE_GRANT=password` always
fails with `unsupported_grant_type`.

1. Open **Admin → API Settings → Epson device authorization**
2. Click **Get authorization URL**, then **Open Epson sign-in**
3. Sign in as the Epson account from Step 2
4. Epson redirects to `/epson/callback`, which shows the code — click
   **Complete connection** (or paste the code back into API Settings)

The app builds the exact URL from the tutorial (§4.1):

```
https://auth.epsonconnect.com/auth/authorize?response_type=code&client_id={client_id}&redirect_uri={redirect_uri}&scope=device
```

and exchanges the code with
`grant_type=authorization_code&code=…&redirect_uri=…&client_id=…`.

**Get authorization URL runs a pre-flight check first.** If the app credentials
are wrong or have been rotated, Epson's authorize endpoint answers
`invalid_client` and drops the browser on a bare `error400` page; the pre-flight
catches that and tells you to regenerate the credentials instead of handing out
a dead link.

The refresh token is stored in the database (`EpsonCredential`) and renews
itself, so nothing has to be copied into `.env`. Epson rotates the refresh token
on every use, which is precisely why the app persists it instead of re-reading
the environment.

### Device Grant Types

| Method | Behaviour |
|--------|-----------|
| *(default)* | Reuse the token captured by the UI flow above |
| `refresh_token` | Fall back to `EPSON_DEVICE_REFRESH_TOKEN` from the environment |
| `authorization_code` | One-off exchange of `EPSON_AUTH_CODE` |
| `password` | ❌ Never sent — API v2 answers `unsupported_grant_type` |

### Verifying the connection

Use **Test Epson Connection** in Admin → API Settings. A working setup reports
`application_token`, `device_token`, `device_info` and `capabilities` as success.
You can also point `EPSON_API_BASE` at `https://dummy-api.epsonconnect.com/api/2`
(the spec's demo server) to validate credentials without a real printer.

### Mock Mode Behavior

When `EPSON_MOCK_MODE=True` (default):
- Capabilities return a realistic set of paper sizes/types
- Print jobs are simulated (no actual printing)
- Useful for development and testing

---

## 9. PayMongo Integration Setup (Optional)

To accept real QR Ph payments, disable mock mode and add PayMongo credentials.

### Step 1: Create PayMongo Account

1. Sign up at [PayMongo](https://www.paymongo.com/)
2. Complete verification
3. Get API keys from the dashboard

### Step 2: Configure Environment

Update `backend/.env`:

```env
# Disable mock mode
PAYMONGO_MOCK_MODE=False

# Your PayMongo secret key (starts with sk_live_ or sk_test_)
PAYMONGO_SECRET_KEY=sk_live_your_secret_key

# Webhook secret (for payment confirmations)
PAYMONGO_WEBHOOK_SECRET=your-webhook-secret

# Frontend URL for redirect after payment
FRONTEND_URL=http://localhost:5173
```

### Step 3: Set Up Webhook (Production)

1. In PayMongo dashboard, create a webhook endpoint
2. URL: `https://yourdomain.com/api/payments/webhook/`
   (the short `https://yourdomain.com/webhook` also works — nginx forwards it
   to the same endpoint, see `frontend/nginx.conf`)
3. Select events: `payment.paid`, `payment.failed`, `qrph.expired`
4. Copy the webhook secret to `PAYMONGO_WEBHOOK_SECRET` in your environment

### Mock Mode Behavior

When `PAYMONGO_MOCK_MODE=True` (default):
- QR codes are generated as placeholders
- Payments are simulated (no real charges)
- Webhooks can be triggered manually for testing

> **Testing live credentials:** the "Test PayMongo Connection" button in
> Admin → API Settings only exercises the live API when **Mock Mode is OFF**.
> With mock mode on it hits the simulator and always passes. When mock mode is
> off the test runs the full flow — payment intent → payment method → attach —
> i.e. exactly what a customer's QR Ph checkout does, and it reports each step
> separately so a failure names the step that broke.

---

### Diagnosing checkout failures

`POST /api/payments/checkout/` never returns a bare 500. Failures come back as
JSON so the reason is visible in the UI and the logs:

| Status | Meaning |
|--------|---------|
| 400 | PayMongo rejected the request (message includes the API error, e.g. QR Ph not activated, invalid key, amount outside limits) |
| 503 | The server could not reach PayMongo |
| 502 | Unexpected error while handling the gateway response |

The same message is written to the backend log, e.g.:

```bash
docker compose logs -f printservice-backend
```

---

## 10. Email Notifications (Optional)

The shop is emailed automatically in two situations, both driven by the order's
status transitions (`apps/orders/services/notifications.py`):

| Trigger | Email |
|---------|-------|
| An order is placed | The **tracking ID** (subject and body), order total and balance — the only handle a guest has on their order. |
| Every status update | The new status, the staff note when there is one, the balance due and the tracking link — `pending review`, `revision requested`, `approved`, `printing`, `on hold`, `cancelled at printer`, `ready for pickup`, `rejected`, `cancelled`, `completed`. |

Who receives them:

- **Signed-in customer** → their account email.
- **Guest who chose email** as the contact method → that contact address.
- **Guest who left only a phone/Facebook contact** → no email (they track with
  their tracking ID at `/track`).

Emails are sent as plain text plus an HTML alternative. Re-applying the *same*
status (e.g. the checkout endpoint re-saving "awaiting payment") never sends a
duplicate, and a mail server problem is logged, never raised — a dead SMTP host
can’t fail an order.

By default, emails are printed to the console (DEBUG mode). To send real ones:

```env
# Use SMTP backend
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend

# SMTP server settings
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_HOST_USER=your-email@gmail.com
EMAIL_HOST_PASSWORD=your-app-password
DEFAULT_FROM_EMAIL=printshop@example.com

# Seconds an unreachable mail server may stall a request (emails are sent inline)
EMAIL_TIMEOUT=10

# Master switch — set to false to pause all customer emails
EMAIL_NOTIFICATIONS_ENABLED=True
```

### Gmail Setup

1. Enable 2-Factor Authentication
2. Generate an [App Password](https://myaccount.google.com/apppasswords)
3. Use the app password in `EMAIL_HOST_PASSWORD`

---

## 11. Production Deployment Notes

### Security Checklist

- [ ] Change `SECRET_KEY` to a random value
- [ ] Set `DEBUG=False`
- [ ] Update `ALLOWED_HOSTS` with your domain
- [ ] Configure proper CORS origins
- [ ] Use PostgreSQL instead of SQLite
- [ ] Set up proper email backend
- [ ] Enable HTTPS
- [ ] Set `EPSON_MOCK_MODE=False` (with real credentials)
- [ ] Set `PAYMONGO_MOCK_MODE=False` (with real credentials)
- [ ] Store `FIELD_ENCRYPTION_KEY` and `BACKUP_ENCRYPTION_KEY` in the secret vault
- [ ] Configure a genuinely offsite backup destination and failure webhook
- [ ] Schedule daily backups and verify the newest offsite bundle is under 26 hours old
- [ ] Assign a restore owner and complete a quarterly database-and-media restore drill

### Database (PostgreSQL)

```python
# settings.py override or environment-based config
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.getenv('DB_NAME', 'printservice'),
        'USER': os.getenv('DB_USER', 'postgres'),
        'PASSWORD': os.getenv('DB_PASSWORD', ''),
        'HOST': os.getenv('DB_HOST', 'localhost'),
        'PORT': os.getenv('DB_PORT', '5432'),
    }
}
```

The project uses `psycopg[binary]`, which is already included in `requirements.txt`.

### Catalogue Migration and Deployment Order

Apply backend migrations before deploying the frontend so the catalogue endpoints
and order snapshot fields are available:

```bash
cd backend
python manage.py migrate
python manage.py check
```

After deployment, verify that `2x2-id-picture` exists, is active and featured, and
that only shop admins can access `/admin/catalogue` and the admin catalogue APIs.
Then build and deploy the frontend with `npm --prefix frontend run build`.

### Static Files

```bash
python manage.py collectstatic
```

### Environment Variables for Production

```env
SECRET_KEY=your-random-50-char-string
DEBUG=False
ALLOWED_HOSTS=yourdomain.com,www.yourdomain.com
CORS_ALLOWED_ORIGINS=https://yourdomain.com,https://www.yourdomain.com
FRONTEND_URL=https://yourdomain.com
FIELD_ENCRYPTION_KEY=<from-secret-vault>
BACKUP_ENCRYPTION_KEY=<independent-32-byte-base64-key>
BACKUP_OFFSITE_DESTINATION=/offsite
BACKUP_ALERT_WEBHOOK_URL=<operator-json-webhook>
```

---

## 12. Troubleshooting

### Common Issues

| Issue | Solution |
|-------|----------|
| `CORS error` in browser | Check `CORS_ALLOWED_ORIGINS` includes your frontend URL |
| `401 Unauthorized` | Token expired or missing; log in again |
| `Cannot reach print server` | Backend is not running or `VITE_API_URL` is wrong |
| Files not uploading | Check `MEDIA_ROOT` directory exists and is writable |
| Email not sending | Verify SMTP settings or check console output |
| `ModuleNotFoundError` | Run `pip install -r requirements.txt` |
| `npm install` fails | Delete `node_modules` and `package-lock.json`, retry |
| Catalogue approval returns `409` | Upload the shop-prepared layout through **Upload prepared layout** on every catalogue source file |
| Catalogue quantity update returns `409` | Only shop admins can change unpaid catalogue quantities in draft, awaiting-payment, pending-review, or revision-requested states |
| Featured products do not appear | Confirm the product is active and featured at `/admin/catalogue`; public endpoints hide archived products |
| Cover upload returns `400` | Use a valid JPEG, PNG, or WebP no larger than 5 MB and no more than 20 megapixels; the filename extension must match the image format |
| Product cover photo is broken or missing | Apply `catalogue.0003_product_cover_image`, confirm `MEDIA_ROOT` is writable and persistent, and verify `/media/` is served by Django locally or proxied to the backend by nginx |

### Reset Database

```bash
cd backend
rm db.sqlite3
python manage.py migrate
python manage.py seed_demo
```

### Check API Health

```bash
# Test backend is running
curl http://127.0.0.1:8000/api/printing/capabilities/

# Test frontend
curl http://localhost:5173
```

---

## 13. Backup and Restore

Production backups require PostgreSQL; SQLite is supported only for local
development. The complete operational runbook, cron/systemd examples, offsite
requirements, retention policy, and staging restore drill are in
[DOCKER.md](DOCKER.md#encrypted-backup-and-restore).

Configure an independent `BACKUP_ENCRYPTION_KEY` (or
`BACKUP_ENCRYPTION_KEY_FILE`), `BACKUP_OFFSITE_DESTINATION`, and optionally
`BACKUP_ALERT_WEBHOOK_URL`. Keep the backup key and the original
`FIELD_ENCRYPTION_KEY` in a separate secret vault. Backup bundles contain
configuration names but never secret values.

Create and verify a manual backup from the repository root:

```bash
sh backend/tools/run_backup.sh
docker compose --profile backup run --rm --no-deps --entrypoint python \
  printservice-backup tools/restore.py /backups/<backup-id> --verify-only
```

The wrapper stops the backend, worker, and beat for consistency and restarts them
even after failure. A successful run copies the encrypted bundle offsite and
verifies its checksum. The production targets are a 24-hour RPO, a 4-hour RTO,
30-day local retention with at least 7 valid bundles retained, and quarterly
full restore drills owned by the on-call engineer with the shop owner as backup.

Restore only into a new empty database and a dedicated empty media directory.
`restore.py` refuses the source database and non-empty targets, verifies the
manifest/HMAC, encryption tag, database dump, financial totals, migration count,
and every media checksum before reporting success.

---

## API Endpoints Reference

### Authentication
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/accounts/register/` | Create account |
| POST | `/api/accounts/login/` | Get JWT tokens |
| POST | `/api/accounts/refresh/` | Refresh access token |
| GET | `/api/accounts/me/` | Get profile |

### Catalogue
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/catalogue/products/` | List active products; supports search, category, featured, and pagination |
| GET | `/api/catalogue/products/{slug}/` | Active product detail |
| GET/POST | `/api/admin/catalogue/products/` | List all products / create product, including multipart cover upload (shop admin) |
| GET/PATCH/DELETE | `/api/admin/catalogue/products/{id}/` | Detail / update, including cover replacement or removal / archive (shop admin) |

### Orders
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/orders/` | Create order (multipart) |
| POST | `/api/orders/quote/` | Price custom files or a catalogue product + quantity without creating an order |
| POST | `/api/orders/estimate/` | Count pages of an upload (no order created) |
| GET | `/api/orders/mine/` | List my orders |
| GET | `/api/orders/{id}/` | Order detail |
| GET | `/api/track/{tracking_id}/` | Public tracking |
| DELETE | `/api/admin/orders/{id}/` | Permanently delete an order: refunds paid payments first (shop admin) |

### Payments
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/payments/checkout/` | Create QR Ph checkout or select pay upon pickup when enabled |
| GET | `/api/payments/settings/` | Read checkout options (public) |
| PUT | `/api/payments/settings/` | Update checkout options (shop admin only) |
| POST | `/api/payments/webhook/` | PayMongo webhook |

### Pricing
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/pricing/settings/` | Global pricing knobs (public read) |
| PUT | `/api/pricing/settings/` | Update knobs (admin only) |
| GET/POST | `/api/admin/pricing-rules/` | List / create price rules (admin) |
| PATCH/DELETE | `/api/admin/pricing-rules/{id}/` | Edit / delete a price rule (admin) |

### Admin
---

## Admin Settings Panel

The application includes a built-in admin panel for managing API integrations:

- **URL**: `/admin/settings` (requires shop-admin login; approvers cannot access it)
- **Features**:
  - Test Epson connection with live/mock mode toggle
  - Test PayMongo connection with live/mock mode toggle
  - Turn **Pay upon pickup** ON or OFF without disabling QR Ph
  - Real-time test results with detailed error messages
  - Setup instructions for both services

### Registered customer directory

- **URL**: `/admin/customers` (shop admin only)
- Every account created through `/register` appears automatically.
- Search by name, email, phone number, or Facebook handle; browse pages of customers.
- The directory shows contact details, account status, signup date, last sign-in, order count, and last order date.
- Guest checkout contact details remain on their orders and do not create customer accounts.

### Pay upon pickup behavior

When **Allow "Pay upon pickup"** is ON, customers can choose it in the regular checkout and Quick Print flows. The order moves directly to `pending review` with no online payment created, and staff can record the collected balance from the admin order page. When OFF, the option is hidden and the backend rejects pickup checkout requests; QR Ph full and partial payments remain available.

### Epson OAuth Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/admin/epson/auth-url/` | Get authorization URL |
| POST | `/api/admin/epson/exchange-code/` | Exchange code for tokens |
| POST | `/api/admin/epson/test-connection/` | Test connection |

### PayMongo Test Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/admin/paymongo/test-connection/` | Test PayMongo connection |

### Test Connection Request Body

```json
{
  "mock_mode": false
}
```

### Test Connection Response

```json
{
  "mock_mode": false,
  "overall": "success|failed",
  "tests": {
    "application_token": { "status": "success|failed", "error": "..." },
    "device_token": { "status": "success|failed", "error": "..." },
    "device_info": { "status": "success", "data": {...} },
    "capabilities": { "status": "success", "paper_sizes": [...] }
  }
}
```
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/admin/orders/` | List orders (filter by status) |
| GET | `/api/admin/customers/` | Search registered customers; pass `page` for the paginated directory (shop admin) |
| GET | `/api/admin/orders/{id}/` | Order detail |
| PATCH | `/api/admin/orders/{id}/product/` | Adjust unpaid pre-approval catalogue quantity (shop admin) |
| POST | `/api/admin/orders/{id}/actions/{action}/` | Perform action |
| POST | `/api/admin/print-jobs/` | Sync printer statuses |

### Printing
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/printing/capabilities/` | Get printer capabilities |

---

## Support

For issues with external services:
- **Epson Connect:** https://developer.epson.com/
- **PayMongo:** https://developers.paymongo.com/

---

*Last updated: September 5, 2026*
