/**
 * Client-side mirror of backend/apps/common/criteria.py.
 *
 * Used only for hints and submit gating — the backend always re-checks the
 * merged rules at order creation, so anything this module cannot know yet
 * (e.g. image dimensions still decoding) fails OPEN here and is caught
 * server-side. Rule texts match the backend so hints and 400 responses read
 * identically.
 */
import type { CriteriaOrderField, ValidationCriterion } from "@/lib/types";

/** Short labels used in hints (mirrors `_file_type_label` in criteria.py). */
export const MIME_SHORT_LABELS: Record<string, string> = {
  "image/jpeg": "JPEG",
  "image/png": "PNG",
  "image/webp": "WebP",
  "image/gif": "GIF",
  "application/pdf": "PDF",
};

/** Human labels for order-level fields (mirrors REQUIRED_FIELDS_ALLOWLIST). */
export const REQUIRED_FIELD_LABELS: Record<CriteriaOrderField, string> = {
  guest_name: "your name",
  guest_contact_method: "a contact method",
  guest_contact_value: "your contact details (email or phone)",
  instructions: "notes for the shop",
};

/** Raised when product + promotion accept-lists leave no common MIME type. */
export class CriteriaConflictError extends Error {
  readonly detail: string;

  constructor(detail: string) {
    super(detail);
    this.detail = detail;
  }
}

export interface CriteriaFieldValues {
  guest_name?: string;
  guest_contact_method?: string;
  guest_contact_value?: string;
  instructions?: string;
}

export interface CriteriaCheckFailure {
  rule: ValidationCriterion;
  hint: string;
  /** True when the rule is a dimension check whose dimensions are unresolved. */
  pending?: boolean;
}

export interface CriteriaCheckResult {
  /** Rules the current selection provably violates (blocks submit). */
  failures: CriteriaCheckFailure[];
  /** Rules that would block but for pending image decoding (do not block). */
  pending: CriteriaCheckFailure[];
}

// ---------------------------------------------------------------------------
// Human-readable descriptions
// ---------------------------------------------------------------------------

export function describeSize(numBytes: number): string {
  if (numBytes >= 1024 * 1024) {
    const value = numBytes / (1024 * 1024);
    return Number.isInteger(value) ? `${value} MB` : `${value.toFixed(1)} MB`;
  }
  if (numBytes >= 1024) return `${Math.round(numBytes / 1024)} KB`;
  return `${numBytes} B`;
}

export function defaultHint(rule: ValidationCriterion): string {
  switch (rule.type) {
    case "minimum_files":
      return `Upload at least ${rule.value} ${rule.value === 1 ? "file" : "files"}.`;
    case "required_file_type":
      return (
        "Upload only these file types: " +
        rule.accept.map((mime) => MIME_SHORT_LABELS[mime] ?? mime).join(", ") +
        "."
      );
    case "minimum_file_size":
      return `Every file must be at least ${describeSize(rule.bytes)}.`;
    case "maximum_file_size":
      return `Every file must be no larger than ${describeSize(rule.bytes)}.`;
    case "min_resolution":
      return `Every image must be at least ${rule.width}×${rule.height} pixels.`;
    case "required_fields":
      return (
        "Fill in: " + rule.fields.map((name) => REQUIRED_FIELD_LABELS[name]).join(", ") + "."
      );
  }
}

/** Custom admin message wins over the generated text. */
export function hintFor(rule: ValidationCriterion): string {
  return rule.message?.trim() || defaultHint(rule);
}

export function describeCriteria(rules: readonly ValidationCriterion[]): string[] {
  return rules.map(hintFor);
}

// ---------------------------------------------------------------------------
// Merging (additive union, strictest bound wins per type)
// ---------------------------------------------------------------------------

function mergePair(current: ValidationCriterion, incoming: ValidationCriterion): ValidationCriterion {
  let merged: ValidationCriterion;
  switch (current.type) {
    case "minimum_files":
      if (incoming.type !== "minimum_files") return incoming;
      merged = { ...incoming, value: Math.max(current.value, incoming.value) };
      break;
    case "minimum_file_size":
      if (incoming.type !== "minimum_file_size") return incoming;
      merged = { ...incoming, bytes: Math.max(current.bytes, incoming.bytes) };
      break;
    case "maximum_file_size":
      if (incoming.type !== "maximum_file_size") return incoming;
      merged = { ...incoming, bytes: Math.min(current.bytes, incoming.bytes) };
      break;
    case "min_resolution":
      if (incoming.type !== "min_resolution") return incoming;
      merged = {
        ...incoming,
        width: Math.max(current.width, incoming.width),
        height: Math.max(current.height, incoming.height),
      };
      break;
    case "required_file_type": {
      if (incoming.type !== "required_file_type") return incoming;
      const intersection = current.accept.filter((mime) => incoming.accept.includes(mime));
      if (intersection.length === 0) {
        throw new CriteriaConflictError(
          "The product and the promotion require incompatible file types, so no upload could satisfy both.",
        );
      }
      merged = { ...incoming, accept: intersection };
      break;
    }
    case "required_fields":
      if (incoming.type !== "required_fields") return incoming;
      merged = {
        ...incoming,
        fields: [...new Set([...current.fields, ...incoming.fields])].sort(),
      };
      break;
  }
  // The first custom message (the product's, merged first) survives.
  if (!merged.message && current.message) {
    merged = { ...merged, message: current.message };
  }
  return merged;
}

export function mergeCriteria(
  ...ruleLists: readonly (readonly ValidationCriterion[])[]
): ValidationCriterion[] {
  const merged: ValidationCriterion[] = [];
  const indexByType = new Map<string, number>();
  for (const rules of ruleLists) {
    for (const rule of rules ?? []) {
      const position = indexByType.get(rule.type);
      if (position === undefined) {
        indexByType.set(rule.type, merged.length);
        merged.push({ ...rule });
      } else {
        merged[position] = mergePair(merged[position], rule);
      }
    }
  }
  return merged;
}

export function criteriaNeedDimensions(rules: readonly ValidationCriterion[]): boolean {
  return rules.some((rule) => rule.type === "min_resolution");
}

// ---------------------------------------------------------------------------
// Image dimension cache (async, best-effort)
// ---------------------------------------------------------------------------

const dimensionMap = new WeakMap<File, { width: number; height: number }>();

/** Kick off async measurement; failures simply leave the file unmeasured. */
export function measureImageDimensions(file: File): void {
  if (!file.type.startsWith("image/") || dimensionMap.has(file)) return;
  if (typeof createImageBitmap !== "function") return;
  createImageBitmap(file)
    .then((bitmap) => {
      dimensionMap.set(file, { width: bitmap.width, height: bitmap.height });
      bitmap.close?.();
    })
    .catch(() => {
      /* unreadable images stay pending; the backend double-checks anyway */
    });
}

export function imageDimensions(file: File): { width: number; height: number } | undefined {
  return dimensionMap.has(file) ? dimensionMap.get(file) : undefined;
}

// ---------------------------------------------------------------------------
// Local checking (submit gating)
// ---------------------------------------------------------------------------

interface UploadSnapshot {
  size: number;
  content_type: string;
  width?: number;
  height?: number;
  /** Dimensions for this image are still being resolved. */
  pending?: boolean;
}

function snapshotFiles(files: readonly File[], rules: readonly ValidationCriterion[]): UploadSnapshot[] {
  const needDimensions = criteriaNeedDimensions(rules);
  return files.map((file) => {
    const snapshot: UploadSnapshot = { size: file.size, content_type: file.type };
    if (needDimensions && file.type.startsWith("image/")) {
      const dims = imageDimensions(file);
      if (dims) {
        snapshot.width = dims.width;
        snapshot.height = dims.height;
      } else {
        measureImageDimensions(file);
        snapshot.pending = true;
      }
    }
    return snapshot;
  });
}

/**
 * Evaluate merged rules against the current selection. `required_fields` rules
 * are advisory on the client (the form already collects contact details), so
 * only file rules produce failures here.
 */
export function checkCriteria(
  rules: readonly ValidationCriterion[],
  files: readonly File[],
  _fields?: CriteriaFieldValues,
): CriteriaCheckResult {
  const failures: CriteriaCheckFailure[] = [];
  const pending: CriteriaCheckFailure[] = [];
  const uploads = snapshotFiles(files, rules);
  for (const rule of rules) {
    switch (rule.type) {
      case "minimum_files":
        if (uploads.length < rule.value) failures.push({ rule, hint: hintFor(rule) });
        break;
      case "required_file_type":
        if (uploads.some((upload) => !rule.accept.includes(upload.content_type))) {
          failures.push({ rule, hint: hintFor(rule) });
        }
        break;
      case "minimum_file_size":
        if (uploads.some((upload) => upload.size < rule.bytes)) {
          failures.push({ rule, hint: hintFor(rule) });
        }
        break;
      case "maximum_file_size":
        if (uploads.some((upload) => upload.size > rule.bytes)) {
          failures.push({ rule, hint: hintFor(rule) });
        }
        break;
      case "min_resolution": {
        for (const upload of uploads) {
          if (!upload.content_type.startsWith("image/")) {
            failures.push({ rule, hint: hintFor(rule) });
          } else if (upload.pending) {
            pending.push({ rule, hint: hintFor(rule), pending: true });
          } else if (
            (upload.width ?? 0) < rule.width ||
            (upload.height ?? 0) < rule.height
          ) {
            failures.push({ rule, hint: hintFor(rule) });
            break;
          }
        }
        break;
      }
      case "required_fields":
        // Order-level fields are enforced server-side; the form itself already
        // requires guest contact fields, so never block on them here.
        break;
    }
  }
  return { failures, pending };
}
