# Sales Analytics

<cite>
**Referenced Files in This Document**
- [urls.py](file://backend/apps/payments/urls.py)
- [views.py](file://backend/apps/payments/views.py)
- [models.py](file://backend/apps/payments/models.py)
- [AdminSalesPage.tsx](file://frontend/src/pages/AdminSalesPage.tsx)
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

## Introduction
This document provides detailed API documentation for the sales analytics endpoints that power the admin sales dashboard and transaction ledger. The endpoints expose revenue metrics and a paginated, append-only sales ledger used to compute totals, daily trends, and per-method breakdowns. They are designed for shop administrators and rely on a durable ledger model so that deleted orders do not erase historical revenue.

Key capabilities:
- Revenue summary over a configurable date range (gross, refunds, net, counts).
- Daily time series with gross, refunds, and net values.
- Per-payment-method aggregation including count, gross, refunds, and net.
- Paginated transaction history filtered by kind, method, and tracking ID search.
- Strict access control requiring authenticated shop admins.

## Project Structure
The sales analytics functionality is implemented in the payments application:
- URL routing defines the public-facing admin endpoints under `/admin/sales/*`.
- Views implement request handling, filtering, aggregation, and pagination.
- Models define the append-only `SalesEntry` ledger and related payment/refund entities.
- The frontend consumes these endpoints from the admin sales page.

```mermaid
graph TB
subgraph "Frontend"
SPA["AdminSalesPage.tsx"]
end
subgraph "Backend - Payments App"
URLs["urls.py"]
Views["views.py"]
Models["models.py"]
end
SPA --> |"GET /admin/sales/dashboard/"| URLs
SPA --> |"GET /admin/sales/entries/"| URLs
URLs --> Views
Views --> Models
```

**Diagram sources**
- [urls.py:14-22](file://backend/apps/payments/urls.py#L14-L22)
- [views.py:409-513](file://backend/apps/payments/views.py#L409-L513)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [AdminSalesPage.tsx:103-128](file://frontend/src/pages/AdminSalesPage.tsx#L103-L128)

**Section sources**
- [urls.py:14-22](file://backend/apps/payments/urls.py#L14-L22)
- [views.py:409-513](file://backend/apps/payments/views.py#L409-L513)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [AdminSalesPage.tsx:103-128](file://frontend/src/pages/AdminSalesPage.tsx#L103-L128)

## Core Components
- SalesDashboardView: Aggregates revenue metrics and recent entries for a date window.
- SalesEntryListView: Returns a paginated, filterable list of ledger entries.
- SalesEntry model: Append-only ledger capturing payments and refunds with snapshots of method and tracking ID.
- Date range helper: Validates and normalizes `from`/`to` query parameters into timezone-aware ranges.

Access controls:
- Both endpoints require authentication and shop admin privileges.

Filtering options:
- Date range: `from`, `to` (YYYY-MM-DD), default last 30 days, capped at 366 days.
- Ledger filters: `kind` (payment or refund), `method`, `search` (tracking ID substring).

Aggregation patterns:
- Gross, refunds, and net computed via SQL aggregations over the ledger.
- Daily series built by grouping paid and refunded amounts by date.
- Method-level breakdown includes count, gross, refunds, and net.

Export formats:
- JSON responses only; no server-side export endpoint is provided. Clients should serialize as needed.

**Section sources**
- [views.py:387-513](file://backend/apps/payments/views.py#L387-L513)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

## Architecture Overview
The sales analytics flow reads from an append-only ledger to ensure consistent financial reporting even when orders are deleted. The dashboard aggregates totals, daily series, and method breakdowns; the ledger endpoint returns paginated rows with optional filters.

```mermaid
sequenceDiagram
participant Client as "Admin UI"
participant Router as "URL Router"
participant View as "SalesDashboardView"
participant DB as "SalesEntry Model"
Client->>Router : GET /admin/sales/dashboard/?from&to
Router->>View : Dispatch request
View->>View : Validate date range
View->>DB : Filter by occurred_at range
DB-->>View : QuerySet
View->>View : Aggregate gross/refunds/net
View->>View : Build daily series and methods
View-->>Client : JSON dashboard payload
```

**Diagram sources**
- [urls.py:19-21](file://backend/apps/payments/urls.py#L19-L21)
- [views.py:409-484](file://backend/apps/payments/views.py#L409-L484)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

## Detailed Component Analysis

### Endpoint: Sales Dashboard
- Path: `/admin/sales/dashboard/`
- Method: GET
- Authentication: Required (shop admin)
- Query parameters:
  - `from`: YYYY-MM-DD (default: today minus 29 days)
  - `to`: YYYY-MM-DD (default: today)
  - Range validation: `from` must not be after `to`; maximum 366-day span.

Response fields:
- `from`, `to`: ISO dates defining the window.
- `gross`: Total payment amount in centavos.
- `refunds`: Total refund amount in centavos.
- `net`: `gross - refunds` in centavos.
- `payment_count`: Number of payment entries.
- `refund_count`: Number of refund entries.
- `paid_orders`: Distinct tracked IDs among payments.
- `methods`: Array of per-method stats:
  - `method`: Payment method string.
  - `count`: Number of payment entries.
  - `gross`: Sum of payment amounts.
  - `refunds`: Sum of refund amounts.
  - `net`: `gross - refunds`.
- `daily`: Time series array:
  - `date`: ISO date.
  - `gross`: Daily payment total.
  - `refunds`: Daily refund total.
  - `net`: `gross - refunds`.
- `recent`: Up to 15 most recent ledger entries (serializer fields include id, kind, amount, amount_peso, method, tracking_id, order_id, reason, occurred_at).

Example usage:
- Fetch last 30 days: `GET /admin/sales/dashboard/?from=YYYY-MM-DD&to=YYYY-MM-DD`
- Custom window: `GET /admin/sales/dashboard/?from=2025-01-01&to=2025-01-31`

Error responses:
- 400 Bad Request: Invalid date format or invalid range.
- 401/403: Unauthorized or insufficient permissions.

Data aggregation pattern:
- Uses SQL aggregation (`Sum`, `Count`) grouped by method and date.
- Builds daily series by iterating the date range and merging precomputed maps.

```mermaid
flowchart TD
Start(["Request received"]) --> Parse["Parse 'from'/'to'"]
Parse --> Valid{"Valid range?"}
Valid --> |No| Err400["Return 400 with detail"]
Valid --> |Yes| Filter["Filter SalesEntry by occurred_at"]
Filter --> AggGross["Aggregate gross/refunds/net"]
AggGross --> Methods["Group by method<br/>annotate count/gross/refunds/net"]
Methods --> Daily["Build daily series map"]
Daily --> Recent["Serialize up to 15 recent entries"]
Recent --> Resp["Return JSON payload"]
Err400 --> End(["Done"])
Resp --> End
```

**Diagram sources**
- [views.py:387-484](file://backend/apps/payments/views.py#L387-L484)

**Section sources**
- [views.py:387-484](file://backend/apps/payments/views.py#L387-L484)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

### Endpoint: Sales Entry Listing
- Path: `/admin/sales/entries/`
- Method: GET
- Authentication: Required (shop admin)
- Query parameters:
  - `from`, `to`: Same rules as dashboard.
  - `kind`: Optional filter; must be one of the ledger kinds.
  - `method`: Optional filter by method string.
  - `search`: Optional substring match against tracking ID.
  - Pagination: Standard pagination wrapper applied by the shared paginator.

Response structure:
- Paginated object containing:
  - `results`: Array of ledger entry objects (same serializer fields as dashboard’s `recent`).
  - Pagination metadata (e.g., total count, page info) provided by the shared pagination utility.

Example usage:
- All entries in window: `GET /admin/sales/entries/?from=YYYY-MM-DD&to=YYYY-MM-DD`
- Filter by kind: `...&kind=refund`
- Filter by method: `...&method=qrph`
- Search by tracking ID: `...&search=PSP-XXXX-YYYY`

Error responses:
- 400 Bad Request: Invalid date range or invalid `kind`.
- 401/403: Unauthorized or insufficient permissions.

Filtering logic:
- Applies optional filters sequentially before ordering and pagination.

```mermaid
flowchart TD
Start(["Request received"]) --> Parse["Parse 'from'/'to'"]
Parse --> Valid{"Valid range?"}
Valid --> |No| Err400["Return 400 with detail"]
Valid --> |Yes| Base["Base filter by occurred_at"]
Base --> Kind{"'kind' provided?"}
Kind --> |Yes| KFilter["Filter by kind"]
Kind --> |No| MethodCheck
KFilter --> MethodCheck{"'method' provided?"}
MethodCheck --> |Yes| MFilter["Filter by method"]
MethodCheck --> |No| SearchCheck
MFilter --> SearchCheck{"'search' provided?"}
SearchCheck --> |Yes| SFilter["Filter by tracking_id contains"]
SearchCheck --> |No| Order
SFilter --> Order["Order by occurred_at desc, id desc"]
Order --> Page["Paginate results"]
Page --> Resp["Return paginated JSON"]
Err400 --> End(["Done"])
Resp --> End
```

**Diagram sources**
- [views.py:487-513](file://backend/apps/payments/views.py#L487-L513)

**Section sources**
- [views.py:487-513](file://backend/apps/payments/views.py#L487-L513)

### Data Model: SalesEntry Ledger
The ledger is the authoritative source for sales analytics:
- Fields include `kind` (payment/refund), `amount` (centavos), `method`, `tracking_id`, `reason`, `occurred_at`.
- Foreign keys to `Payment`, `Refund`, and `Order` use `SET_NULL` so deletions do not remove ledger rows.
- Indexes optimize queries on `occurred_at` and `kind`.
- Unique constraints prevent duplicate ledger entries for the same payment or refund.

```mermaid
erDiagram
SALES_ENTRY {
int id PK
char kind
int amount
char method
char tracking_id
char reason
datetime occurred_at
datetime created_at
}
PAYMENT {
int id PK
int order_id FK
int amount
char method
char status
datetime paid_at
}
REFUND {
int id PK
int payment_id FK
int amount
char status
datetime requested_at
}
ORDER {
int id PK
char tracking_id
}
SALES_ENTRY ||--o{ PAYMENT : "links via SET_NULL"
SALES_ENTRY ||--o{ REFUND : "links via SET_NULL"
SALES_ENTRY ||--o{ ORDER : "links via SET_NULL"
```

**Diagram sources**
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

**Section sources**
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

### Frontend Integration
The admin sales page consumes both endpoints:
- Requests the dashboard with `from`/`to` and displays headline totals, per-method breakdown, and daily chart data.
- Requests the ledger with `from`/`to`, `page`, and `page_size`, rendering a paginated table.
- Provides preset date buttons and refresh actions.

```mermaid
sequenceDiagram
participant UI as "AdminSalesPage.tsx"
participant API as "REST API"
participant Server as "SalesDashboardView"
participant Ledger as "SalesEntryListView"
UI->>API : GET /admin/sales/dashboard/?from&to
API->>Server : Handle dashboard
Server-->>UI : Dashboard JSON
UI->>API : GET /admin/sales/entries/?from&to&page&page_size
API->>Ledger : Handle ledger
Ledger-->>UI : Paginated ledger JSON
```

**Diagram sources**
- [AdminSalesPage.tsx:103-128](file://frontend/src/pages/AdminSalesPage.tsx#L103-L128)
- [AdminSalesPage.tsx:370-438](file://frontend/src/pages/AdminSalesPage.tsx#L370-L438)

**Section sources**
- [AdminSalesPage.tsx:103-128](file://frontend/src/pages/AdminSalesPage.tsx#L103-L128)
- [AdminSalesPage.tsx:370-438](file://frontend/src/pages/AdminSalesPage.tsx#L370-L438)

## Dependency Analysis
- Routing depends on view classes defined in the payments app.
- Views depend on Django ORM models and aggregation utilities.
- The dashboard and ledger share the date-range helper and serializer.
- Access control relies on shop admin permission checks.

```mermaid
graph LR
URLs["urls.py"] --> V1["SalesDashboardView"]
URLs --> V2["SalesEntryListView"]
V1 --> M["SalesEntry model"]
V2 --> M
V1 --> P["Django aggregation"]
V2 --> P
V1 --> A["Shop admin check"]
V2 --> A
```

**Diagram sources**
- [urls.py:14-22](file://backend/apps/payments/urls.py#L14-L22)
- [views.py:409-513](file://backend/apps/payments/views.py#L409-L513)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

**Section sources**
- [urls.py:14-22](file://backend/apps/payments/urls.py#L14-L22)
- [views.py:409-513](file://backend/apps/payments/views.py#L409-L513)

## Performance Considerations
- Use narrow date ranges: The maximum allowed range is 366 days; smaller windows reduce aggregation cost.
- Leverage indexes: Queries filter on `occurred_at` and group by `kind`; ensure database indexes exist for these columns.
- Avoid wide searches: `search` uses substring matching on `tracking_id`; prefer specific prefixes when possible.
- Paginate ledger requests: Always specify `page` and `page_size` to limit result sets.
- Cache client-side: The frontend caches dashboard and ledger queries; reuse cached data when appropriate.
- Monitor large datasets: For very large ledgers, consider backend-side materialized views or scheduled rollups if future growth warrants it.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid date format: Ensure `from` and `to` are formatted as `YYYY-MM-DD`.
- Range errors: `from` must not be after `to`, and the span must not exceed 366 days.
- Permission errors: Confirm the user is authenticated and has shop admin privileges.
- Empty results: Verify filters (`kind`, `method`, `search`) and date window; try broadening the range.
- Stale data: Refresh the dashboard and ledger; the frontend supports manual refetch.

**Section sources**
- [views.py:387-484](file://backend/apps/payments/views.py#L387-L484)
- [views.py:487-513](file://backend/apps/payments/views.py#L487-L513)

## Conclusion
The sales analytics endpoints provide robust, auditable revenue insights backed by an append-only ledger. They support flexible date filtering, rich aggregation, and paginated transaction history while enforcing strict admin-only access. By adhering to recommended query practices and leveraging client-side caching, teams can efficiently analyze sales performance across large datasets.

[No sources needed since this section summarizes without analyzing specific files]