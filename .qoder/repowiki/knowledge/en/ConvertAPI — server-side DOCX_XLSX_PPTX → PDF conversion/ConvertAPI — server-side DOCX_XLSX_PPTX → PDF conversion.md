---
kind: external_dependency
name: ConvertAPI — server-side DOCX/XLSX/PPTX → PDF conversion
slug: convertapi
category: external_dependency
category_hints:
    - vendor_identity
    - sdk_real_api
    - client_constraint
scope:
    - '**'
---

### ConvertAPI
- **Role:** Third-party cloud converter used by the print pipeline to turn `docx`/`xlsx`/`pptx` uploads into printable PDFs; `txt`/`md`/`csv` and installs without a token fall back to the local layout renderer.
- **Configuration:** `CONVERTAPI_SECRET`, `CONVERTAPI_MOCK_MODE` (default `True`), `CONVERTAPI_TIMEOUT` (90 s, under the 120 s gunicorn guard), `CONVERTAPI_BASE_URI`; secret lives only in gitignored `.env` / deployment `.env` — never committed.
- **Client constraint:** `CONVERTAPI_MOCK_MODE=True` is the default so tests and dev runs do not spend money; production requires `CONVERTAPI_MOCK_MODE=False` plus a live token.
- verify exact SDK method/param names against the official `convertapi-python` docs.