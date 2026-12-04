"""Shared validation-criteria engine for catalogue products and promotions.

Admins attach a list of typed rules (``validation_criteria`` JSONField) to a
Product and/or a Promotion. This module is deliberately model-free so it can be
imported from catalogue/promotions validators and order enforcement without
circular dependencies:

* ``validate_validation_criteria`` — save-time schema validation (raises
  ``django.core.exceptions.ValidationError``, mirroring ``validate_default_spec``).
* ``merge_rules`` — additive union with strictest-wins per rule type.
* ``evaluate_rules`` — request-time checks returning structured failures.
* ``humanize_rules`` — customer-facing hint strings for the quote payload.

New criteria types are added by extending the ``CRITERION_CHECKS`` registry
(plus its validators/humanizers below) — never by schema migrations.
"""
from __future__ import annotations

from dataclasses import dataclass

from django.core.exceptions import ValidationError

# Closed MIME allow-list mirroring apps/orders/services/validation.py.
ALLOWED_MIME_TYPES = {
    "image/jpeg": "JPEG photo",
    "image/png": "PNG image",
    "image/webp": "WebP image",
    "image/gif": "GIF image",
    "application/pdf": "PDF document",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "Word document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "Excel spreadsheet",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "PowerPoint presentation",
    "text/plain": "plain-text file",
    "text/markdown": "Markdown file",
    "text/csv": "CSV file",
}

# Order-level request fields an admin may require. ``instructions`` matches both
# the ``instructions`` and ``free_text_instructions`` request keys.
REQUIRED_FIELDS_ALLOWLIST = {
    "guest_name": "your name",
    "guest_contact_method": "a contact method",
    "guest_contact_value": "your contact details (email or phone)",
    "instructions": "notes for the shop",
}

MAX_CRITERIA_RULES = 10
MAX_SIZE_BYTES = 1_000_000_000
MAX_DIMENSION_PX = 20_000


class CriteriaConflictError(ValueError):
    """Product and promotion rules cannot both be satisfied."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


@dataclass(frozen=True)
class CriterionUpload:
    """One upload (or already-stored file) evaluated against file rules."""

    size: int
    content_type: str
    width: int | None = None
    height: int | None = None
    name: str = ""


@dataclass(frozen=True)
class CriterionFailure:
    type: str
    required: object
    actual: object
    hint: str

    def as_dict(self) -> dict:
        return {
            "type": self.type,
            "required": self.required,
            "actual": self.actual,
            "hint": self.hint,
        }


# --------------------------------------------------------------------------
# Per-type definitions: schema validation, check, and humanizer in one place.
# --------------------------------------------------------------------------


def _positive_int(rule, key, *, maximum):
    value = rule.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
        raise ValidationError(f"{key} must be a whole number between 1 and {maximum}.")
    return value


def _validate_minimum_files(rule):
    _positive_int(rule, "value", maximum=100)


def _validate_required_file_type(rule):
    accept = rule.get("accept")
    if not isinstance(accept, list) or not accept or len(accept) > len(ALLOWED_MIME_TYPES):
        raise ValidationError("accept must be a non-empty list of MIME types.")
    if len(set(accept)) != len(accept):
        raise ValidationError("accept must not contain duplicates.")
    for mime in accept:
        if not isinstance(mime, str) or mime not in ALLOWED_MIME_TYPES:
            raise ValidationError(f"Unsupported MIME type '{mime}'.")


def _validate_minimum_file_size(rule):
    _positive_int(rule, "bytes", maximum=MAX_SIZE_BYTES)


def _validate_maximum_file_size(rule):
    _positive_int(rule, "bytes", maximum=MAX_SIZE_BYTES)


def _validate_min_resolution(rule):
    _positive_int(rule, "width", maximum=MAX_DIMENSION_PX)
    _positive_int(rule, "height", maximum=MAX_DIMENSION_PX)


def _validate_required_fields(rule):
    fields = rule.get("fields")
    if not isinstance(fields, list) or not fields:
        raise ValidationError("fields must be a non-empty list.")
    if len(set(fields)) != len(fields):
        raise ValidationError("fields must not contain duplicates.")
    for name in fields:
        if not isinstance(name, str) or name not in REQUIRED_FIELDS_ALLOWLIST:
            raise ValidationError(f"Unknown required field '{name}'.")


CRITERION_TYPES = {
    "minimum_files": _validate_minimum_files,
    "required_file_type": _validate_required_file_type,
    "minimum_file_size": _validate_minimum_file_size,
    "maximum_file_size": _validate_maximum_file_size,
    "min_resolution": _validate_min_resolution,
    "required_fields": _validate_required_fields,
}


def validate_validation_criteria(value) -> None:
    """Model-field validator for the ``validation_criteria`` JSON list."""
    if not isinstance(value, list):
        raise ValidationError("validation_criteria must be a list of rules.")
    if len(value) > MAX_CRITERIA_RULES:
        raise ValidationError(f"At most {MAX_CRITERIA_RULES} rules may be attached.")
    seen: set[str] = set()
    for index, rule in enumerate(value):
        if not isinstance(rule, dict):
            raise ValidationError(f"Rule {index} must be an object.")
        rule_type = rule.get("type")
        if rule_type not in CRITERION_TYPES:
            raise ValidationError(f"Rule {index} has unknown type '{rule_type}'.")
        if rule_type in seen:
            raise ValidationError(f"Duplicate rule type '{rule_type}'.")
        seen.add(rule_type)
        message = rule.get("message")
        if message is not None and (not isinstance(message, str) or not 1 <= len(message.strip()) <= 300):
            raise ValidationError("Rule message must be a non-empty string of at most 300 characters.")
        try:
            CRITERION_TYPES[rule_type](rule)
        except ValidationError as exc:
            raise ValidationError(f"Rule '{rule_type}': {exc.messages[0]}") from exc


def _merge_pair(current: dict, incoming: dict) -> dict:
    """Strictest-wins merge of two same-type rules.

    The first custom ``message`` (i.e. the product's, merged before the
    promotion's) survives so the more specific hint is never dropped.
    """
    rule_type = current["type"]
    if rule_type == "minimum_files":
        merged = {**incoming, "value": max(current["value"], incoming["value"])}
    elif rule_type in {"minimum_file_size", "maximum_file_size"}:
        bound = max if rule_type == "minimum_file_size" else min
        merged = {**incoming, "bytes": bound(current["bytes"], incoming["bytes"])}
    elif rule_type == "min_resolution":
        merged = {
            **incoming,
            "width": max(current["width"], incoming["width"]),
            "height": max(current["height"], incoming["height"]),
        }
    elif rule_type == "required_file_type":
        intersection = [mime for mime in current["accept"] if mime in incoming["accept"]]
        if not intersection:
            raise CriteriaConflictError(
                "The product and the promotion require incompatible file types, "
                "so no upload could satisfy both."
            )
        merged = {**incoming, "accept": intersection}
    elif rule_type == "required_fields":
        merged = {**incoming, "fields": sorted(set(current["fields"]) | set(incoming["fields"]))}
    else:  # pragma: no cover - unknown types are rejected at save time
        merged = dict(incoming)
    if not merged.get("message"):
        if current.get("message"):
            merged["message"] = current["message"]
        else:
            merged.pop("message", None)
    return merged


def merge_rules(*rule_lists) -> list[dict]:
    """Combine product and promotion rule sets into one strictest-wins list."""
    merged: list[dict] = []
    index_by_type: dict[str, int] = {}
    for rules in rule_lists:
        for rule in rules or []:
            position = index_by_type.get(rule["type"])
            if position is None:
                index_by_type[rule["type"]] = len(merged)
                merged.append(dict(rule))
            else:
                merged[position] = _merge_pair(merged[position], dict(rule))
    return merged


# --------------------------------------------------------------------------
# Request-time evaluation
# --------------------------------------------------------------------------


def _describe_size(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        value = num_bytes / (1024 * 1024)
        return f"{value:.0f} MB" if value == int(value) else f"{value:.1f} MB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.0f} KB"
    return f"{num_bytes} B"


def _file_type_label(mime: str) -> str:
    short = {
        "image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WebP", "image/gif": "GIF",
        "application/pdf": "PDF",
    }
    return short.get(mime, ALLOWED_MIME_TYPES.get(mime, mime))


def default_hint(rule: dict) -> str:
    rule_type = rule["type"]
    if rule_type == "minimum_files":
        plural = "file" if rule["value"] == 1 else "files"
        return f"Upload at least {rule['value']} {plural}."
    if rule_type == "required_file_type":
        return "Upload only these file types: " + ", ".join(_file_type_label(m) for m in rule["accept"]) + "."
    if rule_type == "minimum_file_size":
        return f"Every file must be at least {_describe_size(rule['bytes'])}."
    if rule_type == "maximum_file_size":
        return f"Every file must be no larger than {_describe_size(rule['bytes'])}."
    if rule_type == "min_resolution":
        return f"Every image must be at least {rule['width']}×{rule['height']} pixels."
    if rule_type == "required_fields":
        return "Fill in: " + ", ".join(REQUIRED_FIELDS_ALLOWLIST[name] for name in rule["fields"]) + "."
    return rule_type  # pragma: no cover


def humanize_rules(rules) -> list[str]:
    """Customer-facing requirement strings (custom message wins)."""
    return [_hint(rule) for rule in rules or []]


def _hint(rule: dict) -> str:
    return str(rule.get("message") or default_hint(rule))


def _check_minimum_files(rule, uploads, field_values):
    if len(uploads) < rule["value"]:
        return [CriterionFailure(rule["type"], rule["value"], len(uploads), _hint(rule))]
    return []


def _check_required_file_type(rule, uploads, field_values):
    accept = set(rule["accept"])
    invalid = [u for u in uploads if u.content_type not in accept]
    if invalid:
        return [CriterionFailure(
            rule["type"], rule["accept"], sorted({u.content_type for u in invalid}),
            _hint(rule),
        )]
    return []


def _check_minimum_file_size(rule, uploads, field_values):
    offenders = [u for u in uploads if u.size < rule["bytes"]]
    if offenders:
        return [CriterionFailure(
            rule["type"], rule["bytes"], [u.size for u in offenders], _hint(rule),
        )]
    return []


def _check_maximum_file_size(rule, uploads, field_values):
    offenders = [u for u in uploads if u.size > rule["bytes"]]
    if offenders:
        return [CriterionFailure(
            rule["type"], rule["bytes"], [u.size for u in offenders], _hint(rule),
        )]
    return []


def _check_min_resolution(rule, uploads, field_values):
    failures = []
    for upload in uploads:
        if not upload.content_type.startswith("image/"):
            failures.append(CriterionFailure(
                rule["type"], {"width": rule["width"], "height": rule["height"]},
                upload.content_type or upload.name, _hint(rule),
            ))
        elif upload.width is not None and upload.height is not None and (
            upload.width < rule["width"] or upload.height < rule["height"]
        ):
            failures.append(CriterionFailure(
                rule["type"], {"width": rule["width"], "height": rule["height"]},
                {"width": upload.width, "height": upload.height}, _hint(rule),
            ))
        # width is None means "stored file, dimensions unknown" — skip rather
        # than retroactively fail a file validated at creation time.
    return failures[:1] if failures else []


def _check_required_fields(rule, uploads, field_values):
    missing = [name for name in rule["fields"]
               if not str((field_values or {}).get(name) or "").strip()]
    if missing:
        return [CriterionFailure(rule["type"], rule["fields"], missing, _hint(rule))]
    return []


CRITERION_CHECKS = {
    "minimum_files": _check_minimum_files,
    "required_file_type": _check_required_file_type,
    "minimum_file_size": _check_minimum_file_size,
    "maximum_file_size": _check_maximum_file_size,
    "min_resolution": _check_min_resolution,
    "required_fields": _check_required_fields,
}


def criterion_needs_dimensions(rules) -> bool:
    """True when any rule requires decoding image pixels (PIL pass gate)."""
    return any(rule["type"] == "min_resolution" for rule in rules or [])


def evaluate_rules(rules, *, uploads, field_values=None) -> list[CriterionFailure]:
    """Run every registered check; empty rule lists always pass."""
    failures: list[CriterionFailure] = []
    uploads = list(uploads or [])
    for rule in rules or []:
        check = CRITERION_CHECKS.get(rule["type"])
        if check is None:  # Unknown types cannot be saved; fail open defensively.
            continue
        failures.extend(check(rule, uploads, field_values))
    return failures


def criteria_uploads_from_validated(validated_uploads, *, with_dimensions: bool) -> list[CriterionUpload]:
    """Adapt ``ValidatedUpload`` objects (order creation) for ``evaluate_rules``.

    PIL only decodes staged bytes when a ``min_resolution`` rule actually needs
    dimensions, keeping the hot path free of extra image passes.
    """
    uploads: list[CriterionUpload] = []
    for item in validated_uploads or []:
        width = height = None
        if with_dimensions and getattr(item, "file_type", "") == "image":
            try:
                from PIL import Image
                with Image.open(io_bytes(item)) as image:
                    width, height = image.size
            except Exception:  # noqa: BLE001 - unreadable images fail as None dims
                width = height = None
        uploads.append(CriterionUpload(
            size=int(getattr(item, "size", 0) or 0),
            content_type=getattr(item, "content_type", "") or "",
            width=width,
            height=height,
            name=getattr(item, "safe_name", "") or "",
        ))
    return uploads


def io_bytes(item):
    """Return the staged upload bytes as a file-like object.

    ``StagedUpload.read()`` re-reads from disk each call, so this never disturbs
    a shared file pointer for later consumers.
    """
    import io

    staged = item.staged
    if hasattr(staged, "seek"):
        staged.seek(0)
        content = staged.read()
        staged.seek(0)
    else:
        content = staged.read()
    return io.BytesIO(content)


def criteria_uploads_from_order_files(order_files) -> list[CriterionUpload]:
    """Adapt stored ``OrderFile`` rows (re-upload path). Dimensions stay unknown."""
    uploads = []
    for order_file in order_files:
        uploads.append(CriterionUpload(
            size=int(getattr(order_file, "size", 0) or 0),
            content_type=getattr(order_file, "content_type", "") or "",
            name=getattr(order_file, "file_name", "") or "",
        ))
    return uploads
