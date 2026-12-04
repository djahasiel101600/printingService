# Database Schema

<cite>
**Referenced Files in This Document**
- [settings.py](file://backend/print_service/settings.py)
- [accounts/models.py](file://backend/apps/accounts/models.py)
- [orders/models.py](file://backend/apps/orders/models.py)
- [payments/models.py](file://backend/apps/payments/models.py)
- [pricing/models.py](file://backend/apps/pricing/models.py)
- [printing/models.py](file://backend/apps/printing/models.py)
- [activitylog/models.py](file://backend/apps/activitylog/models.py)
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
This document describes the data model for the printing service database. It focuses on the core entities User, Order, OrderFile, Payment, PriceRule, PrintJob, and ActivityLog, including their fields, keys, indexes, constraints, validation rules, business logic, cascading behavior, lifecycle management, audit trail, access patterns, caching considerations, and migration strategy. The schema is implemented with Django models backed by either SQLite (development) or PostgreSQL (production).

## Project Structure
The database schema is defined across several Django applications:
- Accounts: user roles and bootstrap state.
- Orders: order lifecycle, files, specifications, status history, and soft deletes.
- Payments: payment intents, refunds, financial adjustments, webhook events, sales ledger, and shop settings.
- Pricing: per-side price rules and shop pricing settings.
- Printing: Epson Connect job stages, retries, snapshots, and printer credentials.
- Activity Log: append-only audit trail.

```mermaid
graph TB
subgraph "Accounts"
A_User["User"]
A_Bootstrap["BootstrapState"]
A_Token["EmailVerificationToken"]
end
subgraph "Orders"
O_Order["Order"]
O_File["OrderFile"]
O_Version["OrderFileVersion"]
O_Spec["PrintSpecification"]
O_History["OrderStatusHistory"]
end
subgraph "Payments"
P_Payment["Payment"]
P_Refund["Refund"]
P_Adjustment["FinancialAdjustment"]
P_Webhook["WebhookEvent"]
P_Settings["PaymentSettings"]
P_Sales["SalesEntry"]
end
subgraph "Pricing"
PR_Rule["PriceRule"]
PR_Settings["PricingSettings"]
end
subgraph "Printing"
PJ_Job["PrintJob"]
PJ_Cred["EpsonCredential"]
end
subgraph "Activity"
AL_Log["ActivityLog"]
end
A_User --> |"FK"| O_Order
O_Order --> |"FK"| O_File
O_File --> |"FK"| O_Version
O_Order --> |"FK"| O_Spec
O_Order --> |"FK"| O_History
O_Order --> |"FK"| P_Payment
P_Payment --> |"FK"| P_Refund
O_Order --> |"FK"| P_Adjustment
P_Payment --> |"FK"| P_Adjustment
P_Refund --> |"FK"| P_Adjustment
O_Order --> |"FK"| PJ_Job
PJ_Job --> |"FK"| O_File
O_Order --> |"FK"| AL_Log
A_User --> |"FK"| AL_Log
```

**Diagram sources**
- [accounts/models.py:5-118](file://backend/apps/accounts/models.py#L5-L118)
- [orders/models.py:27-531](file://backend/apps/orders/models.py#L27-L531)
- [payments/models.py:8-287](file://backend/apps/payments/models.py#L8-L287)
- [pricing/models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [printing/models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [activitylog/models.py:5-40](file://backend/apps/activitylog/models.py#L5-L40)

**Section sources**
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:117-118](file://backend/print_service/settings.py#L117-L118)

## Core Components
- User: Application user with role-based access; email verified flags; marketing opt-in; signup tracking.
- Order: Print order with lifecycle status, guest snapshot, payment type/method, quote breakdown, promotion linkage, soft delete, processing metadata, reprint count, timestamps.
- OrderFile: Uploaded file with preview/edit/final artifacts, checksum, processing status, color analysis, page selection, versioning.
- Payment: PayMongo intent linked to an order, idempotency, gateway identifiers, QR checkout expiry, paid/refund status, raw response.
- Refund: Per-payment refund with idempotency, gateway ID, retry schedule, request context.
- FinancialAdjustment: Audited post-payment price change with signed delta and old/new subtotal.
- WebhookEvent: Provider event deduplication via payload hash and event ID.
- SalesEntry: Append-only sales ledger keyed by payment/refund/order with occurrence time.
- PriceRule: Per-side price lookup by media size/type/color/quality with effective date and active flag.
- PrintJob: Epson Connect job stage, retries, snapshots, run segmentation, cancellation, lease, and completion metrics.
- EpsonCredential: Singleton encrypted refresh token and pending auth state.
- ActivityLog: Append-only staff/admin action log with actor/object snapshots and changes.

**Section sources**
- [accounts/models.py:5-118](file://backend/apps/accounts/models.py#L5-L118)
- [orders/models.py:27-531](file://backend/apps/orders/models.py#L27-L531)
- [payments/models.py:8-287](file://backend/apps/payments/models.py#L8-L287)
- [pricing/models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [printing/models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [activitylog/models.py:5-40](file://backend/apps/activitylog/models.py#L5-L40)

## Architecture Overview
The data architecture centers around Order as the primary business entity. Payments attach to orders, print jobs segment order files, and activity logs record administrative actions. Price rules drive quoting, while sales entries provide a permanent financial ledger.

```mermaid
erDiagram
USER {
int id PK
string email UK
string phone
string facebook_handle
string role
boolean email_verified
datetime email_verified_at
boolean marketing_opt_in
datetime marketing_opt_in_at
string signup_source
string signup_campaign
json signup_utm
datetime date_joined
datetime last_login
}
ORDER {
int id PK
string tracking_id UK
int user_id FK
string guest_name
string guest_contact_method
string guest_contact_value
string status
string payment_type
string payment_method
int subtotal
int gross_subtotal
int discount_total
json quote_breakdown
int amount_paid
int catalogue_product_id FK
string product_name_snapshot
int product_unit_price_snapshot
string product_unit_label_snapshot
text product_instructions_snapshot
smallint product_min_quantity_snapshot
smallint product_max_quantity_snapshot
smallint product_quantity
int promotion_id FK
string promotion_code_input
datetime pricing_locked_at
datetime deleted_at
int deleted_by FK
text deletion_reason
string processing_status
string processing_error_code
smallint processing_attempts
datetime processing_completed_at
string processing_key
datetime files_purged_at
text admin_notes
text revision_note
smallint reprint_count
datetime created_at
datetime updated_at
datetime approved_at
datetime completed_at
}
ORDER_FILE {
int id PK
int order_id FK
string file_path
string edited_file_path
string final_file_path
string file_name
string file_type
string content_type
int size
string checksum
string processing_status
string processing_error_code
string processing_key
int page_count
json color_analysis
json color_page_overrides
json edit_actions
json page_selection
boolean replaced_by_admin
boolean rendered_by_admin
int current_version
datetime uploaded_at
}
ORDER_FILE_VERSION {
int id PK
int order_file_id FK
int version_number
string file_path
string file_name
string file_type
string content_type
int size
int page_count
json edit_actions
int uploaded_by FK
datetime created_at
}
PRINT_SPECIFICATION {
int id PK
int order_id FK
int order_file_id FK
string media_size
string media_type
string color_mode
string sides
string print_quality
smallint copies
boolean borderless
string orientation
string source
boolean reverse_order
boolean collate
text free_text_instructions
}
PAYMENT {
int id PK
int order_id FK
string idempotency_key UK
string payment_intent_id
string payment_id
int amount
string currency
string method
string status
string gateway_status
datetime last_gateway_event_at
datetime superseded_at
string failure_code
string qr_image_url
datetime checkout_expires_at
datetime paid_at
string refund_status
json raw_response
datetime created_at
datetime updated_at
}
REFUND {
int id PK
int payment_id FK
int amount
string reason
string method
string idempotency_key UK
string gateway_refund_id
string status
datetime requested_at
datetime completed_at
smallint attempt_count
datetime next_retry_at
string error_code
int requested_by FK
string request_id
}
FINANCIAL_ADJUSTMENT {
int id PK
int order_id FK
int actor_id FK
text reason
int delta
int old_subtotal
int new_subtotal
int payment_id FK
int refund_id FK
datetime created_at
}
WEBHOOK_EVENT {
int id PK
string provider
string event_id
string event_type
string payload_hash
json payload
string status
datetime received_at
datetime processed_at
smallint attempt_count
string error_code
}
SALES_ENTRY {
int id PK
int payment_id FK
int refund_id FK
int order_id FK
string kind
int amount
string method
string tracking_id
string reason
datetime occurred_at
datetime created_at
}
PRICE_RULE {
int id PK
string media_size
string media_type
string color_mode
string print_quality
int price_per_page
date effective_date
boolean is_active
}
PRINT_JOB {
int id PK
int order_id FK
int order_file_id FK
string epson_job_id
string stage
smallint attempt_count
datetime next_retry_at
string idempotency_key UK
string last_error_code
datetime remote_status_at
string upload_uri
string artifact_signature
string artifact_checksum
json output_pages_snapshot
boolean cancel_requested
datetime lease_expires_at
uuid lease_token
string printer_name
string print_mode
json print_settings_snapshot
json pages_snapshot
uuid run_id
smallint segment_index
smallint copy_index
smallint segment_count
boolean is_reprint
string status
string epson_status
int pages_printed
text error_message
datetime submitted_at
datetime completed_at
datetime created_at
datetime updated_at
}
EPSON_CREDENTIAL {
int id PK
text refresh_token
string pending_state
datetime updated_at
}
ACTIVITY_LOG {
int id PK
int actor_id FK
string actor_email
string action
string object_type
int object_id
string object_repr
text detail
json changes
string outcome
string request_id
datetime created_at
}
USER ||--o{ ORDER : "places"
ORDER ||--o{ ORDER_FILE : "contains"
ORDER_FILE ||--o{ ORDER_FILE_VERSION : "versions"
ORDER ||--o{ PRINT_SPECIFICATION : "has specs"
ORDER ||--o{ PAYMENT : "paid by"
PAYMENT ||--o{ REFUND : "refunded"
ORDER ||--o{ FINANCIAL_ADJUSTMENT : "adjusted"
PAYMENT ||--o{ FINANCIAL_ADJUSTMENT : "adjusted"
REFUND ||--o{ FINANCIAL_ADJUSTMENT : "adjusted"
ORDER ||--o{ PRINT_JOB : "jobs"
ORDER_FILE ||--o{ PRINT_JOB : "segments"
PAYMENT ||--o{ SALES_ENTRY : "recorded"
REFUND ||--o{ SALES_ENTRY : "recorded"
ORDER ||--o{ SALES_ENTRY : "tracked"
ORDER ||--o{ ACTIVITY_LOG : "audited"
USER ||--o{ ACTIVITY_LOG : "performed"
```

**Diagram sources**
- [accounts/models.py:5-118](file://backend/apps/accounts/models.py#L5-L118)
- [orders/models.py:27-531](file://backend/apps/orders/models.py#L27-L531)
- [payments/models.py:8-287](file://backend/apps/payments/models.py#L8-L287)
- [pricing/models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [printing/models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [activitylog/models.py:5-40](file://backend/apps/activitylog/models.py#L5-L40)

## Detailed Component Analysis

### User Model
- Primary key: auto-increment integer.
- Unique email; optional phone, Facebook handle.
- Role choices: client, approver, admin; default client.
- Email verification flags and timestamp.
- Marketing opt-in flags and timestamp.
- Signup source/campaign/UTM JSON.
- Indexes: role + date_joined + id.
- Behavior:
  - save() sets is_staff based on role or superuser.
  - Properties: is_shop_admin, is_approver, can_review_orders, is_staff_member.
- Relationships:
  - One-to-many orders.
  - One-to-many activity logs.
  - One-to-many file version uploads.
  - One-to-many requested refunds.
  - Bootstrap initialization reference.

Validation and constraints:
- Email uniqueness enforced at DB level.
- Role choices enforced via TextChoices.

Cascading behaviors:
- No cascade from User to Order; Order.user uses SET_NULL.

Sample data structure:
- id: 1
- email: "client@example.com"
- role: "client"
- email_verified: true
- email_verified_at: "2024-01-01T10:00:00Z"
- marketing_opt_in: false
- signup_source: "web"
- signup_campaign: "promo"
- signup_utm: {"source": "google", "medium": "cpc"}

**Section sources**
- [accounts/models.py:5-118](file://backend/apps/accounts/models.py#L5-L118)

### Order Model
- Primary key: auto-increment integer.
- Unique tracking_id generated on save.
- Optional user FK (SET_NULL); guest contact snapshot fields.
- Status choices: draft, awaiting_payment, pending_review, revision_requested, approved_queued, printing, on_hold, printed_ready, print_cancelled, rejected, cancelled, completed.
- Payment type and method choices.
- Financials: subtotal, gross_subtotal, discount_total, quote_breakdown JSON, amount_paid.
- Catalogue product snapshot with PROTECT FK; product name/unit price/unit label/instructions/min/max quantity/product quantity snapshots.
- Promotion FK (SET_NULL), promotion code input.
- Pricing locked timestamp.
- Soft delete: deleted_at, deleted_by, deletion_reason.
- Processing metadata: status, error code, attempts, completed timestamp, processing key.
- Files purged timestamp.
- Admin notes, revision note.
- Reprint count.
- Timestamps: created_at, updated_at, approved_at, completed_at.
- Indexes: status+created_at, user+created_at.
- Business logic:
  - set_status delegates to transition_order service; must persist through it.
  - quote_specs builds printable specs from files and selected pages.
  - balance_due and is_paid_in_full derived properties.
  - refunded_amount aggregates succeeded refunds across payments.
  - client_display_name and contact helpers.

Validation and constraints:
- tracking_id unique and generated if missing.
- Status and choice fields constrained by TextChoices.

Cascading behaviors:
- OrderFile and PrintSpecification use CASCADE.
- OrderFileVersion uses CASCADE.
- OrderStatusHistory uses CASCADE.
- Payment uses PROTECT.
- Promotion uses SET_NULL.
- deleted_by uses SET_NULL.

Sample data structure:
- id: 1
- tracking_id: "PSP-ABCD-EFGH"
- user_id: 1
- status: "approved_queued"
- payment_type: "full"
- payment_method: "qrph"
- subtotal: 15000
- amount_paid: 15000
- quote_breakdown: [{"label":"A4 Color","page_count":4,"media_size":"ps_a4","color_mode":"color","copies":1}]
- deleted_at: null
- created_at: "2024-01-01T10:00:00Z"

**Section sources**
- [orders/models.py:27-241](file://backend/apps/orders/models.py#L27-L241)
- [orders/models.py:284-419](file://backend/apps/orders/models.py#L284-L419)
- [orders/models.py:427-463](file://backend/apps/orders/models.py#L427-L463)
- [orders/models.py:482-514](file://backend/apps/orders/models.py#L482-L514)
- [orders/models.py:516-531](file://backend/apps/orders/models.py#L516-L531)

### OrderFile Model
- Primary key: auto-increment integer.
- FK to Order (CASCADE).
- File fields: file, edited_file, final_file with upload paths.
- Metadata: file_name, file_type, content_type, size, checksum (indexed).
- Processing status, error code, processing key (indexed).
- Page count, color analysis JSON, color overrides JSON.
- Edit actions JSON, page selection JSON.
- Flags: replaced_by_admin, rendered_by_admin.
- current_version counter.
- uploaded_at timestamp.
- Indexes: checksum, processing_key.
- Derived properties:
  - extension, print_ready, selected_pages, selected_page_count, page_selection_active, page_selection_label.
  - print_file prefers final_file when valid; falls back to edited_file or original.
  - print_file_name and print_content_type computed.

Validation and constraints:
- FileExtensionValidator enforces allowed extensions.
- Page selection validated and bounded by page_count.

Cascading behaviors:
- OrderFile versions cascade on delete.
- PrintSpecification references OrderFile via OneToOne (CASCADE).
- PrintJob references OrderFile via SET_NULL.

Sample data structure:
- id: 1
- order_id: 1
- file_name: "brochure.pdf"
- file_type: "pdf"
- size: 2048000
- checksum: "a1b2c3d4e5f6..."
- processing_status: "ready"
- page_count: 8
- page_selection: [1,2,5]
- uploaded_at: "2024-01-01T10:05:00Z"

**Section sources**
- [orders/models.py:284-419](file://backend/apps/orders/models.py#L284-L419)

### OrderFileVersion Model
- Primary key: auto-increment integer.
- FK to OrderFile (CASCADE).
- version_number positive integer.
- Immutable snapshot of original file bytes and metadata.
- Constraints: unique (order_file, version_number).
- Ordering: version_number.

Cascading behaviors:
- Deleted when parent OrderFile is deleted.

Sample data structure:
- id: 1
- order_file_id: 1
- version_number: 1
- file_name: "brochure_v1.pdf"
- page_count: 8
- created_at: "2024-01-01T10:05:00Z"

**Section sources**
- [orders/models.py:427-463](file://backend/apps/orders/models.py#L427-L463)

### PrintSpecification Model
- Primary key: auto-increment integer.
- FK to Order (CASCADE).
- Optional OneToOne FK to OrderFile (CASCADE).
- Epson Connect parameter mapping: media_size, media_type, color_mode, sides, print_quality, copies, borderless, orientation, source.
- Advanced options: reverse_order, collate.
- Free text instructions.

Cascading behaviors:
- Deleted when parent Order or OrderFile is deleted.

Sample data structure:
- id: 1
- order_id: 1
- order_file_id: 1
- media_size: "ps_a4"
- color_mode: "auto"
- copies: 1
- orientation: "portrait"
- collate: true

**Section sources**
- [orders/models.py:482-514](file://backend/apps/orders/models.py#L482-L514)

### OrderStatusHistory Model
- Primary key: auto-increment integer.
- FK to Order (CASCADE).
- from_status, to_status, note, actor (SET_NULL), created_at.
- Ordering: created_at.

Cascading behaviors:
- Deleted when parent Order is deleted.

Sample data structure:
- id: 1
- order_id: 1
- from_status: "pending_review"
- to_status: "approved_queued"
- note: "Approved by staff"
- actor_id: 2
- created_at: "2024-01-01T11:00:00Z"

**Section sources**
- [orders/models.py:516-531](file://backend/apps/orders/models.py#L516-L531)

### Payment Model
- Primary key: auto-increment integer.
- FK to Order (PROTECT).
- Idempotency key (unique).
- Gateway identifiers: payment_intent_id (indexed), payment_id (indexed).
- Amount in centavos, currency PHP default.
- Method default "qrph".
- Status choices: pending, paid, failed, expired, refunded.
- Gateway status and last event timestamp.
- Superseded timestamp.
- Failure code, QR image URL, checkout expiry, paid timestamp, refund status.
- Raw response JSON.
- Timestamps: created_at, updated_at.
- Indexes: order+status, status+created_at.
- Constraints:
  - Unique non-empty payment_intent_id.
  - Unique non-empty payment_id.
  - One active QRPH intent per order (conditional unique).

Business logic:
- Protects Order integrity; cannot delete Order with active payments.
- Conditional unique ensures only one active QRPH intent per order.

Sample data structure:
- id: 1
- order_id: 1
- idempotency_key: "pay-intent-key-1"
- payment_intent_id: "pm_abc123"
- payment_id: "pay_xyz456"
- amount: 15000
- method: "qrph"
- status: "paid"
- paid_at: "2024-01-01T12:00:00Z"

**Section sources**
- [payments/models.py:8-62](file://backend/apps/payments/models.py#L8-L62)

### Refund Model
- Primary key: auto-increment integer.
- FK to Payment (PROTECT).
- Amount in centavos, reason, method default "gateway".
- Idempotency key (unique), gateway refund id.
- Status choices: requested, processing, succeeded, failed, canceled, unknown.
- Requested/completed timestamps, attempt count, next retry timestamp (indexed), error code.
- Requested by User (SET_NULL), request id (indexed).
- Constraints: unique non-empty gateway_refund_id.

Cascading behaviors:
- Protected by Payment; cannot delete Payment with refunds.

Sample data structure:
- id: 1
- payment_id: 1
- amount: 5000
- reason: "Customer requested partial refund"
- status: "succeeded"
- completed_at: "2024-01-02T09:00:00Z"

**Section sources**
- [payments/models.py:64-102](file://backend/apps/payments/models.py#L64-L102)

### FinancialAdjustment Model
- Primary key: auto-increment integer.
- FK to Order (CASCADE), Actor (SET_NULL).
- Reason text, signed delta, old/new subtotal.
- Optional FK to Payment (SET_NULL), Refund (SET_NULL).
- Timestamp: created_at.

Cascading behaviors:
- Deleted when Order is deleted.

Sample data structure:
- id: 1
- order_id: 1
- actor_id: 2
- reason: "Reprint surcharge"
- delta: 2000
- old_subtotal: 15000
- new_subtotal: 17000

**Section sources**
- [payments/models.py:104-131](file://backend/apps/payments/models.py#L104-L131)

### WebhookEvent Model
- Primary key: auto-increment integer.
- Provider default "paymongo", event id, event type.
- Payload hash (indexed), payload JSON.
- Status choices: received, processing, processed, failed, ignored.
- Received/processed timestamps, attempt count, error code.
- Constraints:
  - Unique (provider, event_id) when event_id not empty.
  - Unique (provider, payload_hash) when event_id empty.

Sample data structure:
- id: 1
- provider: "paymongo"
- event_id: "evt_123"
- payload_hash: "sha256hash..."
- status: "processed"
- received_at: "2024-01-01T12:01:00Z"

**Section sources**
- [payments/models.py:133-167](file://backend/apps/payments/models.py#L133-L167)

### PaymentSettings Model
- Singleton row pk=1.
- allow_pay_on_pickup boolean default True.
- updated_at timestamp.

Sample data structure:
- id: 1
- allow_pay_on_pickup: true
- updated_at: "2024-01-01T10:00:00Z"

**Section sources**
- [payments/models.py:169-189](file://backend/apps/payments/models.py#L169-L189)

### SalesEntry Model
- Primary key: auto-increment integer.
- Optional FKs: Payment (SET_NULL), Refund (SET_NULL), Order (SET_NULL).
- Kind choices: payment, refund.
- Amount in centavos, method snapshot, tracking_id snapshot (indexed), reason.
- occurred_at (indexed), created_at.
- Indexes: occurred_at+kind.
- Constraints:
  - Unique sales payment entry.
  - Unique sales refund entry.
- Methods: record_payment, record_refund (idempotent).

Cascading behaviors:
- Uses SET_NULL so deletions do not erase ledger rows.

Sample data structure:
- id: 1
- payment_id: 1
- order_id: 1
- kind: "payment"
- amount: 15000
- method: "qrph"
- tracking_id: "PSP-ABCD-EFGH"
- occurred_at: "2024-01-01T12:00:00Z"

**Section sources**
- [payments/models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

### PriceRule Model
- Primary key: auto-increment integer.
- Fields: media_size, media_type, color_mode, print_quality.
- price_per_page in centavos with MinValueValidator(1).
- effective_date auto_now_add, is_active boolean.
- Constraints: unique combination of media_size/media_type/color_mode/print_quality.
- Ordering: effective_date desc, id.

Lookup behavior:
- Exact match first; then progressively relaxed matches (drop quality, type, size) so quoting never breaks.

Sample data structure:
- id: 1
- media_size: "ps_a4"
- media_type: "pt_plainpaper"
- color_mode: "color"
- print_quality: "normal"
- price_per_page: 1500
- effective_date: "2024-01-01"
- is_active: true

**Section sources**
- [pricing/models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)

### PricingSettings Model
- Singleton row pk=1.
- duplex_discount_factor float default 0.90.
- min_partial_percent positive smallint default 50.
- fallback_price_per_side positive int default 500.
- updated_at timestamp.

Migration note:
- Previously env vars; now DB singleton seeded by migration.

Sample data structure:
- id: 1
- duplex_discount_factor: 0.9
- min_partial_percent: 50
- fallback_price_per_side: 500
- updated_at: "2024-01-01T10:00:00Z"

**Section sources**
- [pricing/models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)

### PrintJob Model
- Primary key: auto-increment integer.
- FK to Order (CASCADE), OrderFile (SET_NULL).
- epson_job_id (indexed), stage choices, attempt count, next_retry_at (indexed).
- idempotency_key unique.
- last_error_code, remote_status_at, upload_uri.
- Snapshots: artifact_signature, artifact_checksum, output_pages_snapshot, print_settings_snapshot, pages_snapshot.
- cancel_requested boolean, lease_expires_at (indexed), lease_token UUID.
- Printer info: printer_name, print_mode.
- Run segmentation: run_id (indexed), segment_index, copy_index, segment_count, is_reprint.
- Status choices: created, submitted, executed, printing, completed, on_hold, canceled, failed.
- epson_status, pages_printed, error_message.
- Timestamps: submitted_at, completed_at, created_at, updated_at.
- Indexes: order+status, status+updated_at.
- Constraints: unique non-empty epson_job_id.

Cascading behaviors:
- Deleted when Order is deleted.
- OrderFile reference preserved via SET_NULL.

Sample data structure:
- id: 1
- order_id: 1
- order_file_id: 1
- epson_job_id: "epson_job_123"
- stage: "executed"
- attempt_count: 1
- run_id: "uuid-run-1"
- segment_index: 1
- segment_count: 1
- status: "completed"
- pages_printed: 4
- submitted_at: "2024-01-01T12:10:00Z"

**Section sources**
- [printing/models.py:10-104](file://backend/apps/printing/models.py#L10-L104)

### EpsonCredential Model
- Singleton row pk=1.
- Encrypted refresh token field.
- pending_state for authorization flow.
- updated_at timestamp.

Security:
- EncryptedTextField used for sensitive token storage.

Sample data structure:
- id: 1
- refresh_token: "encrypted_refresh_token"
- pending_state: "state_abc"
- updated_at: "2024-01-01T10:00:00Z"

**Section sources**
- [printing/models.py:106-133](file://backend/apps/printing/models.py#L106-L133)

### ActivityLog Model
- Primary key: auto-increment integer.
- FK to User (SET_NULL), actor_email snapshot.
- action (indexed), object_type (indexed), object_id, object_repr snapshot.
- detail text, changes JSON, outcome default "success".
- request_id (indexed), created_at (indexed).
- Ordering: created_at desc, id desc.

Audit trail:
- Append-only; never mutated or deleted.
- Snapshot fields ensure meaningful records after actor/object deletion.

Sample data structure:
- id: 1
- actor_id: 2
- actor_email: "admin@example.com"
- action: "order.approve"
- object_type: "Order"
- object_id: 1
- object_repr: "PSP-ABCD-EFGH"
- changes: {"from_status":"pending_review","to_status":"approved_queued"}
- outcome: "success"
- created_at: "2024-01-01T11:00:00Z"

**Section sources**
- [activitylog/models.py:5-40](file://backend/apps/activitylog/models.py#L5-L40)

## Dependency Analysis
Key relationships and constraints:
- Order → OrderFile (CASCADE): deleting an order removes its files.
- OrderFile → OrderFileVersion (CASCADE): versioning archived on delete.
- Order → PrintSpecification (CASCADE): specs removed with order.
- Order → Payment (PROTECT): prevents accidental deletion of orders with payments.
- Payment → Refund (PROTECT): protects payment integrity.
- Order → FinancialAdjustment (CASCADE): adjustments removed with order.
- Payment → FinancialAdjustment (SET_NULL): adjustment remains even if payment removed.
- Refund → FinancialAdjustment (SET_NULL): adjustment remains even if refund removed.
- Order → PrintJob (CASCADE): jobs removed with order.
- OrderFile → PrintJob (SET_NULL): job retains file reference if file removed.
- User → ActivityLog (SET_NULL): log remains after user deletion.
- Order → ActivityLog (SET_NULL): log remains after order deletion.

```mermaid
classDiagram
class User {
+int id
+string email
+string role
+boolean email_verified
+datetime email_verified_at
}
class Order {
+int id
+string tracking_id
+int user_id
+string status
+int subtotal
+int amount_paid
+datetime deleted_at
}
class OrderFile {
+int id
+int order_id
+string file_name
+string file_type
+int page_count
+json page_selection
}
class OrderFileVersion {
+int id
+int order_file_id
+int version_number
}
class PrintSpecification {
+int id
+int order_id
+int order_file_id
+string media_size
+string color_mode
}
class Payment {
+int id
+int order_id
+string payment_intent_id
+string payment_id
+int amount
+string status
}
class Refund {
+int id
+int payment_id
+int amount
+string status
}
class FinancialAdjustment {
+int id
+int order_id
+int payment_id
+int refund_id
+int delta
}
class PrintJob {
+int id
+int order_id
+int order_file_id
+string stage
+string status
}
class ActivityLog {
+int id
+int actor_id
+string action
+string object_type
+string object_repr
}
User "1" --> "many" Order : "FK SET_NULL"
Order "1" --> "many" OrderFile : "CASCADE"
OrderFile "1" --> "many" OrderFileVersion : "CASCADE"
Order "1" --> "many" PrintSpecification : "CASCADE"
Order "1" --> "many" Payment : "PROTECT"
Payment "1" --> "many" Refund : "PROTECT"
Order "1" --> "many" FinancialAdjustment : "CASCADE"
Payment "1" --> "many" FinancialAdjustment : "SET_NULL"
Refund "1" --> "many" FinancialAdjustment : "SET_NULL"
Order "1" --> "many" PrintJob : "CASCADE"
OrderFile "1" --> "many" PrintJob : "SET_NULL"
User "1" --> "many" ActivityLog : "SET_NULL"
Order "1" --> "many" ActivityLog : "SET_NULL"
```

**Diagram sources**
- [accounts/models.py:5-118](file://backend/apps/accounts/models.py#L5-L118)
- [orders/models.py:27-531](file://backend/apps/orders/models.py#L27-L531)
- [payments/models.py:8-287](file://backend/apps/payments/models.py#L8-L287)
- [printing/models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [activitylog/models.py:5-40](file://backend/apps/activitylog/models.py#L5-L40)

**Section sources**
- [orders/models.py:27-531](file://backend/apps/orders/models.py#L27-L531)
- [payments/models.py:8-287](file://backend/apps/payments/models.py#L8-L287)
- [printing/models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [activitylog/models.py:5-40](file://backend/apps/activitylog/models.py#L5-L40)

## Performance Considerations
- Indexes:
  - Order: status+created_at, user+created_at.
  - OrderFile: checksum, processing_key.
  - Payment: order+status, status+created_at.
  - Refund: next_retry_at, request_id.
  - WebhookEvent: payload_hash.
  - SalesEntry: occurred_at+kind.
  - PrintJob: order+status, status+updated_at, epson_job_id, lease_expires_at, run_id.
  - ActivityLog: action, object_type, request_id, created_at.
- Caching:
  - Redis-backed cache configured in settings with key prefix and timeout.
  - Pricing settings and payment settings are singletons suitable for cache warming.
- Query optimization:
  - Use manager filters like Order.objects.active to exclude soft-deleted rows.
  - Leverage indexed foreign keys and composite indexes for common queries.
- Storage:
  - Media files stored under MEDIA_ROOT; retention policies managed by scheduled tasks.
  - Encrypted fields for sensitive tokens reduce exposure risk.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Duplicate payment intent:
  - Ensure idempotency_key is provided and unique.
  - Check conditional unique constraint for active QRPH intent per order.
- Orphaned files:
  - Scheduled cleanup tasks purge orphaned and expired files; verify STAGING_ROOT and FILE_RETENTION_DAYS.
- Stalled print jobs:
  - Scheduled reconciliation task requeues stalled jobs; check next_retry_at and attempt_count.
- Webhook duplicates:
  - Deduplicate via payload_hash and event_id constraints; review status transitions.
- Soft-deleted orders:
  - Use all_objects manager to include deleted rows; track deleted_by and deletion_reason.
- Audit trail gaps:
  - Verify log_activity calls on admin endpoints; ensure actor_email and object_repr snapshots are populated.

**Section sources**
- [settings.py:251-282](file://backend/print_service/settings.py#L251-L282)
- [payments/models.py:133-167](file://backend/apps/payments/models.py#L133-L167)
- [printing/models.py:10-104](file://backend/apps/printing/models.py#L10-L104)
- [activitylog/models.py:5-40](file://backend/apps/activitylog/models.py#L5-L40)

## Conclusion
The schema implements a robust, auditable, and resilient data model for the printing service. Orders anchor the workflow with strong lifecycle controls, while payments and refunds maintain financial integrity through protective constraints and append-only ledgers. Print jobs capture detailed staging and retry semantics, and activity logs preserve a complete audit trail. Indexes and constraints support performance and correctness, and configuration-driven caching and scheduled tasks enhance operational reliability.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Data Validation Rules and Business Logic Constraints
- Order status transitions must go through transition_order service; direct set_status is restricted.
- OrderFile extensions validated against PREVIEWABLE_EXTENSIONS.
- PriceRule prices must be >= 1 centavo.
- Payment conditional unique ensures one active QRPH intent per order.
- SalesEntry recording methods enforce idempotency.

**Section sources**
- [orders/models.py:197-241](file://backend/apps/orders/models.py#L197-L241)
- [orders/models.py:284-319](file://backend/apps/orders/models.py#L284-L319)
- [pricing/models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)
- [payments/models.py:8-62](file://backend/apps/payments/models.py#L8-L62)
- [payments/models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

### Migration Strategy
- Pricing settings migrated from environment variables to a singleton DB row; seeding performed by migration.
- Default auto field is BigAutoField; consistent across models.
- Database engine configurable via DB_ENGINE; production defaults to PostgreSQL.

**Section sources**
- [pricing/models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:178-179](file://backend/print_service/settings.py#L178-L179)