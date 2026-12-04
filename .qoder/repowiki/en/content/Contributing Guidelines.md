# Contributing Guidelines

<cite>
**Referenced Files in This Document**
- [SETUP.md](file://SETUP.md)
- [Print_Service_PRD.md](file://Print_Service_PRD.md)
- [DOCKER.md](file://DOCKER.md)
- [models.py](file://backend/apps/printing/models.py)
- [views.py](file://backend/apps/printing/views.py)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Dependency Analysis](#dependency-analysis)
7. [Performance Considerations](#performance-considerations)
8. [Troubleshooting Guide](#troubleshooting-guide)
9. [Conclusion](#conclusion)
10. [Appendices](#appendices)

## Introduction
This document defines the contributing workflow for the printing service. It covers development setup, code style expectations, commit message conventions, pull request procedures, naming conventions, testing requirements, documentation standards, security considerations, branching strategy, version control practices, and release procedures. The goal is to help contributors ship reliable changes that integrate cleanly with the Django backend, React frontend, Epson Connect integration, and PayMongo payment flow.

## Project Structure
The repository follows a clear separation between backend and frontend:

- Backend (`backend/`)
  - Django application with feature apps under `apps/`.
  - Core printing integration lives in `backend/apps/printing/`.
  - Settings, migrations, management commands, and utilities are at the backend root.
- Frontend (`frontend/`)
  - React + Vite + TypeScript application.
  - UI components live under `frontend/src/components/`.
  - Pages, API client, types, and utilities live under `frontend/src/pages/` and `frontend/src/lib/`.

```mermaid
graph TB
subgraph "Backend"
DJ["Django App<br/>settings, urls, apps"]
PRD["Printing App<br/>models, views, services"]
ORD["Orders App"]
PAY["Payments App"]
DB[("PostgreSQL / SQLite")]
end
subgraph "Frontend"
SPA["React SPA<br/>Vite build"]
UI["UI Components"]
PAGES["Pages & Routes"]
end
subgraph "External"
EPSON["Epson Connect API v2"]
PM["PayMongo API"]
end
SPA --> DJ
DJ --> PRD
DJ --> ORD
DJ --> PAY
DJ --> DB
PRD --> EPSON
PAY --> PM
```

**Diagram sources**
- [models.py:10-88](file://backend/apps/printing/models.py#L10-L88)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)

**Section sources**
- [SETUP.md:29-62](file://SETUP.md#L29-L62)
- [DOCKER.md:1-18](file://DOCKER.md#L1-L18)

## Core Components
- Printing app
  - Models define print job lifecycle, stages, snapshots, retries, and printer metadata.
  - Views expose capabilities, device info, authorization flows, connection tests, and admin job listing/sync.
- Orders and payments
  - Orders track status transitions, tracking IDs, and payment state.
  - Payments integrate with PayMongo QR Ph and webhooks.
- Catalogue
  - Admin-managed fixed-price products with snapshots on order creation.
- External integrations
  - Epson Connect API v2 for print jobs and capabilities.
  - PayMongo for checkout and webhook handling.

Key responsibilities:
- Printing app: translate approved orders into Epson print jobs, handle uploads, execution, polling, retries, cancellations, and reconciliation.
- Orders app: manage order lifecycle, approvals, revisions, and tracking.
- Payments app: create intents, attach methods, handle webhooks, and update order balances.
- Catalogue app: manage products, pricing, and catalogue-specific ordering rules.

**Section sources**
- [models.py:10-88](file://backend/apps/printing/models.py#L10-L88)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [Print_Service_PRD.md:194-226](file://Print_Service_PRD.md#L194-L226)

## Architecture Overview
The system is a two-tier web application:

- Frontend serves the React SPA and calls the backend REST API.
- Backend exposes APIs for authentication, orders, payments, catalogue, and printing.
- Epson Connect API v2 handles actual print jobs.
- PayMongo handles QR Ph payments and sends webhooks.

```mermaid
sequenceDiagram
participant Client as "Client Browser"
participant Frontend as "React SPA"
participant Backend as "Django REST API"
participant Epson as "Epson Connect API v2"
participant PayMongo as "PayMongo API"
Client->>Frontend : Open print order page
Frontend->>Backend : GET capabilities (document/photo)
Backend->>Epson : Get capabilities
Epson-->>Backend : Supported sizes/types/qualities
Backend-->>Frontend : Capabilities payload
Client->>Frontend : Submit order with files/specs
Frontend->>Backend : POST create order
Backend->>PayMongo : Create Payment Intent (QR Ph)
PayMongo-->>Backend : Intent + next_action
Backend-->>Frontend : Checkout response
Client->>Frontend : Scan QR / complete payment
PayMongo->>Backend : Webhook payment.paid
Backend-->>Frontend : Order status updated
Client->>Backend : Track order by ID
Backend-->>Client : Status and details
```

**Diagram sources**
- [views.py:21-59](file://backend/apps/printing/views.py#L21-L59)
- [Print_Service_PRD.md:214-226](file://Print_Service_PRD.md#L214-L226)

## Detailed Component Analysis

### Printing Service Models and Lifecycle
The printing service models capture the full lifecycle of an Epson print job, including stages, retries, snapshots, and cancellation semantics.

```mermaid
classDiagram
class PrintJob {
+order
+order_file
+epson_job_id
+stage
+attempt_count
+next_retry_at
+idempotency_key
+last_error_code
+remote_status_at
+upload_uri
+artifact_signature
+artifact_checksum
+output_pages_snapshot
+cancel_requested
+lease_expires_at
+lease_token
+printer_name
+print_mode
+print_settings_snapshot
+pages_snapshot
+run_id
+segment_index
+copy_index
+segment_count
+is_reprint
+status
+epson_status
+pages_printed
+error_message
+submitted_at
+completed_at
+created_at
+updated_at
+is_printer_cancelled()
+pages_label()
}
class EpsonCredential {
+refresh_token
+pending_state
+updated_at
+load()
}
PrintJob --> EpsonCredential : "uses refresh token"
```

**Diagram sources**
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)

**Section sources**
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)

### Printing Service Views and Workflows
Views provide printer capabilities, device info, authorization flows, connection tests, and admin job listing/sync.

```mermaid
flowchart TD
Start(["Capabilities Request"]) --> CheckMode{"Mock Mode?"}
CheckMode --> |Yes| ReturnMock["Return Mock Capabilities"]
CheckMode --> |No| CallAPI["Call Epson Capabilities"]
CallAPI --> CacheOK{"Cache Available?"}
CacheOK --> |Yes| UseCache["Use Cached Payload"]
CacheOK --> |No| FetchCaps["Fetch from Epson"]
FetchCaps --> StoreCache["Store in Cache"]
UseCache --> Respond["Return Response"]
StoreCache --> Respond
ReturnMock --> Respond
```

**Diagram sources**
- [views.py:21-59](file://backend/apps/printing/views.py#L21-L59)

Authorization flow sequence:

```mermaid
sequenceDiagram
participant Admin as "Shop Admin"
participant Backend as "Django API"
participant Epson as "Epson Auth Server"
Admin->>Backend : GET authorization URL
Backend->>Epson : Pre-flight application token
Epson-->>Backend : Token OK or error
Backend-->>Admin : Authorization URL + state
Admin->>Epson : Sign-in and authorize
Epson-->>Backend : Redirect with code
Backend->>Epson : Exchange code for tokens
Epson-->>Backend : Refresh token
Backend-->>Admin : Device connected
```

**Diagram sources**
- [views.py:94-169](file://backend/apps/printing/views.py#L94-L169)

Connection test sequence:

```mermaid
sequenceDiagram
participant Admin as "Shop Admin"
participant Backend as "Django API"
participant Epson as "Epson API"
Admin->>Backend : POST test connection
Backend->>Epson : Application token
Epson-->>Backend : Token result
Backend->>Epson : Device token
Epson-->>Backend : Token result
Backend->>Epson : Device info
Epson-->>Backend : Info result
Backend->>Epson : Capabilities
Epson-->>Backend : Caps result
Backend-->>Admin : Overall success/failure
```

**Diagram sources**
- [views.py:172-228](file://backend/apps/printing/views.py#L172-L228)

**Section sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)

### Development Workflow Expectations
- Local development
  - Backend: Python virtual environment, install dependencies, run migrations, seed demo data, start server.
  - Frontend: Install Node dependencies, copy environment file, start dev server.
  - Quick-start mock mode requires no external keys; optional Epson and PayMongo integrations can be enabled later.
- Docker deployment
  - Services include frontend (nginx + SPA), backend (Django + gunicorn), and PostgreSQL.
  - Health checks, backup/restore, and tunnel configuration are documented.

Recommended steps before submitting changes:
- Run backend tests and linting tools if configured.
- Run frontend tests and build.
- Verify migrations and database schema drift.
- Confirm external integrations are mocked unless explicitly required.

**Section sources**
- [SETUP.md:86-155](file://SETUP.md#L86-L155)
- [SETUP.md:329-373](file://SETUP.md#L329-L373)
- [DOCKER.md:75-131](file://DOCKER.md#L75-L131)

### Naming Conventions
- Django apps
  - Use lowercase, hyphen-free names under `backend/apps/`.
  - Keep app responsibilities focused (e.g., `printing`, `orders`, `payments`, `catalogue`).
- Django models and fields
  - Use descriptive singular nouns for models and camelCase-like field names where appropriate.
  - Snapshots should clearly indicate they preserve historical values (e.g., `print_settings_snapshot`, `pages_snapshot`).
- Frontend components
  - PascalCase component filenames and identifiers.
  - Group related components under `frontend/src/components/` and pages under `frontend/src/pages/`.
- URLs and endpoints
  - RESTful paths under `/api/...` with clear resource names (e.g., `/api/orders/`, `/api/catalogue/products/`).

**Section sources**
- [models.py:10-88](file://backend/apps/printing/models.py#L10-L88)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [SETUP.md:41-62](file://SETUP.md#L41-L62)

### Testing Requirements Before Submission
- Backend
  - Run `python manage.py test` from the backend directory.
  - Ensure migrations are consistent with models using `makemigrations --check --dry-run`.
  - Validate external integrations are mocked unless real credentials are intentionally used.
- Frontend
  - Run tests via `npm --prefix frontend test`.
  - Build the frontend with `npm run build` to catch compilation issues.
- Integration points
  - Epson capabilities and device authorization flows should be tested in mock mode during development.
  - PayMongo checkout and webhook handling should be validated against simulator or test credentials.

**Section sources**
- [SETUP.md:346-373](file://SETUP.md#L346-L373)
- [SETUP.md:486-493](file://SETUP.md#L486-L493)
- [SETUP.md:532-545](file://SETUP.md#L532-L545)

### Code Review Guidelines
- Scope
  - Keep pull requests small and focused on one feature or fix.
  - Include clear descriptions of behavior changes and affected areas.
- Quality
  - Ensure tests pass locally and in CI.
  - Avoid introducing new dependencies without justification.
  - Follow existing patterns for serializers, views, services, and frontend components.
- Security
  - Do not hardcode secrets; use environment variables and secret vaults.
  - Validate inputs and enforce permissions on admin endpoints.
  - Respect mock modes for external integrations in development.
- Documentation
  - Update relevant sections of this guide when workflows change.
  - Add inline comments for complex logic, especially around retries, snapshots, and idempotency.

### Documentation Standards
- Product requirements
  - Refer to the product requirements document for functional scope and user flows.
- Setup and deployment
  - Use the setup guide for local development and the Docker guide for containerized deployments.
- API references
  - Maintain endpoint tables and describe access levels and purposes.

**Section sources**
- [Print_Service_PRD.md:1-14](file://Print_Service_PRD.md#L1-L14)
- [SETUP.md:1-26](file://SETUP.md#L1-L26)
- [DOCKER.md:1-18](file://DOCKER.md#L1-L18)

### Security Considerations
- Secrets
  - Generate and store `SECRET_KEY` securely; never commit it.
  - Use separate keys for field encryption and backups; keep them in a secret vault.
- Environment
  - Set `DEBUG=False` in production and configure `ALLOWED_HOSTS` and CORS origins correctly.
  - Use PostgreSQL in production; avoid SQLite outside development.
- Integrations
  - Epson device tokens are stored encrypted and renewed automatically; do not paste long-lived tokens into `.env`.
  - PayMongo webhooks must be verified; failures return structured JSON rather than bare 500 errors.
- Backups
  - Encrypt bundles, verify checksums, and maintain offsite retention policies.
  - Schedule daily backups and perform quarterly restore drills.

**Section sources**
- [SETUP.md:166-205](file://SETUP.md#L166-L205)
- [SETUP.md:617-687](file://SETUP.md#L617-L687)
- [DOCKER.md:170-232](file://DOCKER.md#L170-L232)

### Branching Strategy and Version Control Practices
- Branches
  - Use feature branches named after the work item (e.g., `feature/order-tracking`).
  - Keep main stable; merge via pull requests with reviews.
- Commits
  - Write concise, descriptive commit messages referencing tickets or features.
  - Avoid mixing unrelated changes in a single commit.
- Pull Requests
  - Include description, testing notes, and screenshots for UI changes.
  - Ensure all checks pass before requesting review.
- Releases
  - Apply backend migrations before deploying the frontend.
  - Build and deploy frontend artifacts after verifying API compatibility.

**Section sources**
- [SETUP.md:653-667](file://SETUP.md#L653-L667)
- [DOCKER.md:75-131](file://DOCKER.md#L75-L131)

### Release Procedures
- Pre-deployment
  - Run migrations and checks.
  - Verify health endpoints for backend and frontend.
- Deployment
  - Rebuild containers and restart services.
  - Confirm public hostname is allowed and CORS is configured.
- Post-deployment
  - Seed demo data if needed (development only).
  - Test Epson connection and PayMongo webhook endpoints.
  - Monitor logs and health probes.

**Section sources**
- [SETUP.md:329-373](file://SETUP.md#L329-L373)
- [DOCKER.md:75-131](file://DOCKER.md#L75-L131)
- [DOCKER.md:378-388](file://DOCKER.md#L378-L388)

## Dependency Analysis
The printing service depends on several internal and external components:

- Internal dependencies
  - Printing app depends on orders for order context and files.
  - Views depend on Epson client, serializers, and pagination utilities.
- External dependencies
  - Epson Connect API v2 for capabilities, device info, and print jobs.
  - PayMongo for payment intent creation and webhook handling.

```mermaid
graph TB
PRD["Printing Views"] --> EPSON["Epson Client"]
PRD --> ORD["Orders Models"]
PRD --> SER["Serializers"]
PRD --> PAG["Pagination Utility"]
PAY["Payments App"] --> PM["PayMongo API"]
ORD --> DB[("Database")]
PRD --> DB
```

**Diagram sources**
- [views.py:1-18](file://backend/apps/printing/views.py#L1-L18)
- [models.py:1-8](file://backend/apps/printing/models.py#L1-L8)

**Section sources**
- [views.py:1-18](file://backend/apps/printing/views.py#L1-L18)
- [models.py:1-8](file://backend/apps/printing/models.py#L1-L8)

## Performance Considerations
- Caching
  - Epson capabilities are cached per print mode and mock/live mode to reduce external calls.
- Retries and idempotency
  - Print jobs track attempts, retry schedules, and idempotency keys to handle transient failures.
- Snapshots
  - Artifacts, settings, and page selections are snapshotted to ensure reproducibility across retries and reprints.
- Polling and reconciliation
  - Jobs poll remote status and reconcile outcomes, updating order states accordingly.

**Section sources**
- [views.py:30-59](file://backend/apps/printing/views.py#L30-L59)
- [models.py:37-88](file://backend/apps/printing/models.py#L37-L88)

## Troubleshooting Guide
Common issues and resolutions:
- CORS errors in the browser
  - Ensure `CORS_ALLOWED_ORIGINS` includes the frontend URL.
- Authentication failures
  - Verify JWT tokens and login state.
- Printer connectivity
  - Use the Epson connection test endpoint; check application credentials and redirect URI.
- Payment failures
  - Inspect structured error responses and logs; confirm webhook configuration.
- Database and media
  - Confirm migrations applied and media directories exist and are writable.

Operational checks:
- Health endpoints for backend and frontend.
- Logs for backend and nginx.
- Backup verification and restore drills.

**Section sources**
- [SETUP.md:690-727](file://SETUP.md#L690-L727)
- [DOCKER.md:378-388](file://DOCKER.md#L378-L388)

## Conclusion
Contributors should follow the established development workflow, naming conventions, and testing requirements outlined here. Prioritize small, well-scoped changes, secure handling of secrets, and robust testing of integration points. Use the provided diagrams and references to understand how the printing service interacts with Epson and PayMongo, and ensure your changes align with the project’s architecture and operational standards.

## Appendices
- Quick reference commands
  - Backend tests: `python manage.py test`
  - Frontend tests: `npm --prefix frontend test`
  - Build frontend: `npm run build`
  - Migrations check: `python manage.py makemigrations --check --dry-run`
- External setup
  - Epson Connect: disable mock mode, register printer, connect via authorization flow.
  - PayMongo: configure secret key and webhook secret; validate webhook events.

**Section sources**
- [SETUP.md:346-373](file://SETUP.md#L346-L373)
- [SETUP.md:376-493](file://SETUP.md#L376-L493)
- [SETUP.md:495-545](file://SETUP.md#L495-L545)