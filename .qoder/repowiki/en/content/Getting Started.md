# Getting Started

<cite>
**Referenced Files in This Document**
- [SETUP.md](file://SETUP.md)
- [Print_Service_PRD.md](file://Print_Service_PRD.md)
- [backend/requirements.txt](file://backend/requirements.txt)
- [frontend/package.json](file://frontend/package.json)
- [backend/.env.example](file://backend/.env.example)
- [frontend/.env.example](file://frontend/.env.example)
- [backend/print_service/settings.py](file://backend/print_service/settings.py)
</cite>

## Table of Contents

1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Prerequisites](#prerequisites)
4. [Quick Start with Mock Mode](#quick-start-with-mock-mode)
5. [Environment Configuration](#environment-configuration)
6. [Database Setup and Seeding](#database-setup-and-seeding)
7. [Running the Application](#running-the-application)
8. [Development Workflow](#development-workflow)
9. [Common URLs and Basic Usage](#common-urls-and-basic-usage)
10. [Troubleshooting](#troubleshooting)
11. [Next Steps](#next-steps)

## Introduction

The printingService project is an on-demand printing platform that lets clients submit digital files, choose simple print options, pay online, and have their jobs printed by a shop operator through an Epson printer. Clients do not need to understand printer settings; the system guides them through paper size, color mode, copies, sides, and quality, while an administrator reviews and approves every job before it reaches the physical printer.

At a high level:

- The **backend** is a Django application exposing a REST API for authentication, catalogue products, orders, pricing, payments, printing, and admin tools.
- The **frontend** is a React application built with Vite and TypeScript. It provides the client ordering flow, the quick-print wizard, the admin review queue, and the public tracking page.
- External integrations include **Epson Connect API v2** for real or simulated printing and **PayMongo QR Ph** for online or partial payments. Both can run in mock mode so beginners can start without third-party accounts.

This guide explains what the project does, how its pieces fit together, and how to install, configure, seed, and run it locally.

**Section sources**
- [Print_Service_PRD.md:10-28](file://Print_Service_PRD.md#L10-L28)
- [SETUP.md:29-62](file://SETUP.md#L29-L62)

## Project Structure

The repository contains two main applications plus shared configuration:

| Area | Purpose |
|---|---|
| `backend/` | Django project, DRF API, apps for accounts, catalogue, orders, pricing, payments, printing, activity logging, and notifications |
| `frontend/` | React + Vite + TypeScript client, UI components, pages, API client, and build scripts |
| `openapi.spec` | Epson Connect API reference used by the printing integration |
| `SETUP.md` | Full local setup, configuration, seeding, optional integrations, and troubleshooting guide |
| `Print_Service_PRD.md` | Product requirements, user roles, flows, endpoints, and data model overview |

```mermaid
graph TB
Client["Client Browser"] --> Frontend["React Frontend<br/>Vite + TypeScript"]
Frontend --> BackendAPI["Django REST API<br/>/api/*"]
BackendAPI --> Database["SQLite or PostgreSQL"]
BackendAPI --> Epson["Epson Connect API v2"]
BackendAPI --> PayMongo["PayMongo QR Ph"]
Admin["Shop Admin"] --> Frontend
Admin --> DjangoAdmin["Django Admin"]
```

**Diagram sources**
- [SETUP.md:29-62](file://SETUP.md#L29-L62)
- [backend/print_service/settings.py:33-56](file://backend/print_service/settings.py#L33-L56)

The backend registers business apps such as accounts, catalogue, promotions, pricing, orders, payments, printing, activity log, and notifications. The frontend depends on React, React Router, Axios, Radix UI primitives, Tailwind utilities, and Vite for development and builds.

**Section sources**
- [backend/print_service/settings.py:33-56](file://backend/print_service/settings.py#L33-L56)
- [frontend/package.json:1-55](file://frontend/package.json#L1-L55)
- [SETUP.md:41-62](file://SETUP.md#L41-L62)

## Prerequisites

Install these tools before running the project:

| Tool | Minimum Version | Why It Is Needed |
|---|---:|---|
| Python | 3.11+ | Runs the Django backend and management commands |
| Node.js | 18+ | Builds and runs the React frontend |
| npm | 9+ | Installs frontend dependencies |
| Git | Any | Clones the repository |

Verify your environment with:

```bash
python --version
node --version
npm --version
```

Backend dependencies are declared in `backend/requirements.txt`, including Django, Django REST Framework, JWT authentication, CORS headers, image and PDF libraries, Redis and Celery packages, cryptography, Prometheus metrics, and more. Frontend dependencies are declared in `frontend/package.json`.

**Section sources**
- [SETUP.md:66-82](file://SETUP.md#L66-L82)
- [backend/requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [frontend/package.json:14-53](file://frontend/package.json#L14-L53)

## Quick Start with Mock Mode

Mock mode is enabled by default for both Epson printing and PayMongo payments. You can run the full experience without external API keys.

### Step 1: Clone the Repository

Clone the repository into your workspace and navigate into it.

### Step 2: Set Up the Backend Virtual Environment

Create a Python virtual environment inside `backend`, activate it, and install dependencies from `backend/requirements.txt`. Then copy the example environment file to `.env`.

Run database migrations after installing dependencies.

### Step 3: Set Up the Frontend

Navigate into `frontend`, install dependencies with npm, and copy the example frontend environment file to `.env`.

### Step 4: Seed Demo Data

Run the demo seed command from the backend directory. This creates sample pricing rules, an admin account, and a demo client account.

### Step 5: Run Both Servers

Open one terminal for the backend and another for the frontend. Start the Django development server and the Vite development server.

### Step 6: Access the App

Open the frontend at `http://localhost:5173`. The backend API is available at `http://127.0.0.1:8000/api`. Use the seeded admin credentials to explore the admin interface and ordering flow.

**Section sources**
- [SETUP.md:86-155](file://SETUP.md#L86-L155)

## Environment Configuration

Both the backend and frontend read configuration from `.env` files created from the provided examples.

### Backend Environment

Copy `backend/.env.example` to `backend/.env`. Important variables include:

| Variable | Default Behavior | Description |
|---|---|---|
| `SECRET_KEY` | Development placeholder | Django secret key; change this in production |
| `DEBUG` | `True` in development | Enables debug output; set to `False` in production |
| `ALLOWED_HOSTS` | `127.0.0.1,localhost` | Allowed backend hostnames |
| `CORS_ALLOWED_ORIGINS` | Includes `http://localhost:5173` | Allows the frontend to call the API |
| `EPSON_MOCK_MODE` | `True` | Simulates Epson printing without a real printer |
| `PAYMONGO_MOCK_MODE` | `True` | Simulates QR Ph payments without live credentials |
| `MIN_PARTIAL_PERCENT` | `50` | Minimum partial payment percentage |
| `DUPLEX_DISCOUNT_FACTOR` | `0.90` | Multiplier applied to double-sided jobs |
| `REDIS_URL` | Local Redis URL | Used by Celery and background tasks |
| `FIELD_ENCRYPTION_KEY` | Empty until generated | Used for encrypted fields |

The backend loads `.env` automatically when Django starts. Settings also decide whether SQLite or PostgreSQL is used based on `DJANGO_ENV` and `DB_ENGINE`.

### Frontend Environment

Copy `frontend/.env.example` to `frontend/.env`. The only required variable is:

| Variable | Default | Description |
|---|---|---|
| `VITE_API_URL` | `http://127.0.0.1:8000/api` | Base URL for backend API calls |

Do not add a trailing slash to `VITE_API_URL`.

**Section sources**
- [backend/.env.example:1-98](file://backend/.env.example#L1-L98)
- [frontend/.env.example:1-3](file://frontend/.env.example#L1-L3)
- [backend/print_service/settings.py:14-18](file://backend/print_service/settings.py#L14-L18)
- [backend/print_service/settings.py:89-115](file://backend/print_service/settings.py#L89-L115)

## Database Setup and Seeding

After installing backend dependencies, create the database tables and then seed demo data.

### Migrations

Run migrations from the backend directory. This creates tables for users, authentication, catalogue products, pricing rules, orders, files, specifications, payments, print jobs, and admin logs.

### Seed Demo Data

Run the demo seed command. It creates:

- Pricing rules for common paper sizes, types, colors, and qualities.
- An admin account.
- A demo client account.
- Catalogue product entries where applicable.

You can override seed values through environment variables such as admin email, admin password, client email, and client password.

### Resetting the Database

If you need a clean state, remove the SQLite database file, rerun migrations, and reseed demo data.

**Section sources**
- [SETUP.md:223-327](file://SETUP.md#L223-L327)

## Running the Application

### Development Mode

Start the backend in one terminal:

```bash
cd backend
source venv/bin/activate
python manage.py runserver
```

Start the frontend in another terminal:

```bash
cd frontend
npm run dev
```

### Useful Management Commands

| Command | Purpose |
|---|---|
| `python manage.py migrate` | Apply database migrations |
| `python manage.py seed_demo` | Create demo pricing, users, and catalogue data |
| `python manage.py createsuperuser` | Create an admin user without the demo seed |
| `python manage.py sync_print_jobs` | Sync print job statuses from Epson |
| `python manage.py test` | Run backend tests |
| `npm --prefix frontend test` | Run frontend tests |
| `npm --prefix frontend build` | Build the frontend for production |

**Section sources**
- [SETUP.md:329-373](file://SETUP.md#L329-L373)

## Development Workflow

A typical development workflow looks like this:

1. Install backend dependencies and create the virtual environment.
2. Copy and adjust `backend/.env`.
3. Run migrations.
4. Seed demo data if you want ready-to-use accounts and pricing.
5. Start the backend server.
6. Install frontend dependencies.
7. Copy and adjust `frontend/.env`.
8. Start the Vite development server.
9. Open the frontend at `http://localhost:5173`.
10. Log in as admin or demo client and test ordering, quoting, and admin review.
11. When ready for production, build the frontend and deploy both servers behind a reverse proxy.

For production, remember to set `DEBUG=False`, generate a secure `SECRET_KEY`, update `ALLOWED_HOSTS`, configure proper CORS origins, switch to PostgreSQL, and disable mock modes only after adding real Epson and PayMongo credentials.

**Section sources**
- [SETUP.md:158-220](file://SETUP.md#L158-L220)
- [SETUP.md:617-687](file://SETUP.md#L617-L687)

## Common URLs and Basic Usage

| URL | Purpose |
|---|---|
| `http://localhost:5173` | Frontend application |
| `http://127.0.0.1:8000/api` | Backend API base |
| `http://127.0.0.1:8000/admin` | Django admin interface |
| `http://localhost:5173/q` | Quick-print wizard opened by counter QR codes |
| `http://localhost:5173/admin/pricing` | Admin pricing configuration |
| `http://localhost:5173/admin/catalogue` | Admin catalogue management |
| `http://localhost:5173/order?mode=catalogue` | Catalogue ordering flow |

### Basic Usage Examples

- **Guest order:** Enter name and contact information, upload files, choose print options, get a quote, and complete checkout.
- **Registered order:** Log in, reuse saved details, place orders, and view order history.
- **Catalogue service:** Choose a fixed-price service such as ID pictures, enter quantity, upload one source file, and submit.
- **Admin review:** Log in as admin, open the review queue, approve, request revision, reject, or mark orders completed.
- **Tracking:** Use the tracking ID and contact information to check order status without creating an account.

**Section sources**
- [SETUP.md:145-155](file://SETUP.md#L145-L155)
- [Print_Service_PRD.md:81-111](file://Print_Service_PRD.md#L81-L111)

## Troubleshooting

Common issues and fixes:

| Issue | Solution |
|---|---|
| CORS error in browser | Ensure `CORS_ALLOWED_ORIGINS` includes your frontend URL |
| `401 Unauthorized` | Token expired or missing; log in again |
| Cannot reach print server | Backend may be stopped or `VITE_API_URL` may be wrong |
| Files not uploading | Check that `MEDIA_ROOT` exists and is writable |
| Email not sending | Verify SMTP settings or check console output |
| `ModuleNotFoundError` | Install backend dependencies from `requirements.txt` |
| `npm install` fails | Delete `node_modules` and lock file, then retry |
| Catalogue approval returns `409` | Upload the prepared layout through the source file actions |
| Featured products do not appear | Confirm the product is active and featured |
| Cover upload returns `400` | Use a valid JPEG, PNG, or WebP under the allowed size and pixel limits |

To verify the backend, test the printing capabilities endpoint. To verify the frontend, fetch the root URL.

**Section sources**
- [SETUP.md:690-727](file://SETUP.md#L690-L727)

## Next Steps

Once the basic setup works, consider:

- Connecting a real Epson printer by disabling `EPSON_MOCK_MODE` and completing device authorization.
- Enabling real PayMongo payments by disabling `PAYMONGO_MOCK_MODE` and configuring webhook secrets.
- Configuring email delivery for order and status notifications.
- Switching from SQLite to PostgreSQL for production.
- Building the frontend and deploying both services behind HTTPS.
- Reading the full setup guide for backups, Docker deployment, and advanced configuration.

**Section sources**
- [SETUP.md:376-687](file://SETUP.md#L376-L687)
- [Print_Service_PRD.md:192-225](file://Print_Service_PRD.md#L192-L225)