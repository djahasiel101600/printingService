---
kind: external_dependency
name: Epson Connect API v2.0 — target printer job submission
slug: epson-connect-api-v2
category: external_dependency
category_hints:
    - vendor_identity
    - auth_protocol
    - client_constraint
scope:
    - '**'
---

### Epson Connect API v2.0
- **Role:** The physical printer integration: after admin approval the system authenticates against an authorized printer, creates a print job, uploads the (edited) file to the job's upload URI, triggers execution, and polls/listens for status.
- **Auth protocol:** Device/subject-level access token obtained per the printer's registered email and client ID/secret through Epson Connect's OAuth flow; no password grant exists — the device token can only be obtained interactively via the authorization URL shown in Admin → API Settings → Epson device authorization.
- **Mapping:** Client-facing fields map directly to Epson parameters (`job_name`, `print_mode` inferred from file type, `print_setting.media_size`/`media_type`/`borderless`/`print_quality`/`source`/`color_mode`/`2_sided`/`copies`/`collate`/`reverse_order`). Guided forms query the printer capabilities endpoint per `print_mode` so only supported sizes/types/qualities are offered.
- **Client constraint:** v1.3 is retired; the project targets v2.0 exclusively. Printer errors (offline, paper jam, unsupported settings) surface as `On Hold – Printer Issue` rather than silently failing.
- **Operational note:** `FIELD_ENCRYPTION_KEY` is required at runtime to decrypt stored Epson credentials; misconfigured tokens produce an explanatory error instead of being redirected to Epson's `error400` page.