---
kind: external_dependency
name: PayMongo — QR Ph payment intent and webhook handling
slug: paymongo
category: external_dependency
category_hints:
    - vendor_identity
    - auth_protocol
    - client_constraint
scope:
    - '**'
---

### PayMongo
- **Role:** Philippine national QR standard (BSP-supervised) payment provider; the app follows PayMongo's standard Payment Intent workflow to generate a dynamic, single-use, amount-encoded QR code (~30 min expiry) and reconcile `payment.paid`, `qrph.expired`, and `payment.failed` webhooks.
- **Auth protocol:** Server uses `PAYMONGO_SECRET_KEY` to create Payment Intents with `"qrph"` in `payment_method_allowed`; frontend attaches a `qrph` Payment Method using the returned `client_key` and displays `next_action.code.image_url`. Webhook signature is verified with `PAYMONGO_WEBHOOK_SECRET` (`t=...,te=...` header). Card data is collected and tokenized client-side and never touches the backend.
- **Client constraint:** `PAYMONGO_MOCK_MODE=True` is the default so test/dev runs do not charge real money; production requires `PAYMONGO_MOCK_MODE=False` plus live secret key and webhook secret. Partial payments and pay-upon-pickup orders track `amount_paid` vs `balance_due`; refunds are recorded and processed via PayMongo's Refunds API where supported, otherwise flagged for manual handling.