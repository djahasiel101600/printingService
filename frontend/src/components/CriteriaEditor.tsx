import { useState } from "react";
import { ListChecks, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { hintFor } from "@/lib/criteria";
import {
  CRITERIA_ALLOWED_MIME_TYPES,
  type CriteriaOrderField,
  type ValidationCriterion,
  type ValidationCriterionType,
} from "@/lib/types";

/** Mirrors MAX_CRITERIA_RULES in apps/common/criteria.py. */
const MAX_RULES = 10;

const TYPE_LABELS: Record<ValidationCriterionType, string> = {
  minimum_files: "Minimum files",
  required_file_type: "Allowed file types",
  minimum_file_size: "Minimum file size",
  maximum_file_size: "Maximum file size",
  min_resolution: "Minimum image resolution",
  required_fields: "Required order fields",
};

const FIELD_OPTIONS: Record<CriteriaOrderField, string> = {
  guest_name: "Customer name",
  guest_contact_method: "Contact method",
  guest_contact_value: "Contact details (email/phone)",
  instructions: "Notes / instructions",
};

const MIME_LABELS: Record<string, string> = {
  "image/jpeg": "JPEG",
  "image/png": "PNG",
  "image/webp": "WebP",
  "image/gif": "GIF",
  "application/pdf": "PDF",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "Word",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "Excel",
  "application/vnd.openxmlformats-officedocument.presentationml.presentation": "PowerPoint",
  "text/plain": "Plain text",
  "text/markdown": "Markdown",
  "text/csv": "CSV",
};

function defaultRule(type: ValidationCriterionType): ValidationCriterion {
  switch (type) {
    case "minimum_files":
      return { type, value: 1 };
    case "required_file_type":
      return { type, accept: ["image/jpeg"] };
    case "minimum_file_size":
      return { type, bytes: 1024 * 1024 };
    case "maximum_file_size":
      return { type, bytes: 5 * 1024 * 1024 };
    case "min_resolution":
      return { type, width: 600, height: 600 };
    case "required_fields":
      return { type, fields: ["guest_name"] };
  }
}

/** Bytes -> editable MB string (trims float noise like 5000001/1MB -> "4.77"). */
function bytesToMbText(numBytes: number): string {
  const mb = numBytes / (1024 * 1024);
  return String(Number(mb.toFixed(2)));
}

function wholeNumber(value: string, fallback: number): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed >= 0 ? Math.round(parsed) : fallback;
}

interface CriteriaEditorProps {
  rules: ValidationCriterion[];
  onChange: (rules: ValidationCriterion[]) => void;
  disabled?: boolean;
  /** Prefix for element ids so both admin dialogs can host the editor. */
  idPrefix?: string;
}

/**
 * Admin editor for the ordered `validation_criteria` rule list attached to a
 * catalogue product or a promotion. One rule per type; the list ships as-is
 * to the API and is re-validated server-side.
 */
export default function CriteriaEditor({
  rules,
  onChange,
  disabled,
  idPrefix = "criteria",
}: CriteriaEditorProps) {
  // MB inputs are edited as free text; the rule only updates on valid commit.
  const [sizeDrafts, setSizeDrafts] = useState<Record<string, string>>({});

  function replaceRule(index: number, next: ValidationCriterion) {
    onChange(rules.map((rule, position) => (position === index ? next : rule)));
  }

  function removeRule(index: number) {
    onChange(rules.filter((_, position) => position !== index));
  }

  function addRule(type: ValidationCriterionType) {
    if (rules.length >= MAX_RULES) return;
    onChange([...rules, defaultRule(type)]);
  }

  const usedTypes = new Set(rules.map((rule) => rule.type));
  const availableTypes = (Object.keys(TYPE_LABELS) as ValidationCriterionType[]).filter(
    (type) => !usedTypes.has(type),
  );

  function sizeInput(
    ruleKey: string,
    rule: ValidationCriterion & { bytes: number },
    update: (bytes: number) => void,
  ) {
    const draft = sizeDrafts[ruleKey];
    return (
      <div className="flex items-center gap-2">
        <Input
          aria-label={`${TYPE_LABELS[rule.type]} (MB)`}
          type="number"
          min={0.01}
          step={0.01}
          className="max-w-28"
          disabled={disabled}
          value={draft ?? bytesToMbText(rule.bytes)}
          onChange={(event) => {
            const text = event.target.value;
            const parsed = Number(text);
            if (text.trim() && Number.isFinite(parsed) && parsed > 0) {
              setSizeDrafts((current) => ({ ...current, [ruleKey]: text }));
              update(Math.round(parsed * 1024 * 1024));
            } else {
              setSizeDrafts((current) => ({ ...current, [ruleKey]: text }));
            }
          }}
          onBlur={() => {
            setSizeDrafts((current) => {
              const next = { ...current };
              delete next[ruleKey];
              return next;
            });
          }}
        />
        <span className="text-sm text-muted-foreground">MB</span>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="brand-wash space-y-1 rounded-xl border border-primary/15 p-3">
        <h3 className="flex items-center gap-2 font-bold text-primary">
          <ListChecks aria-hidden className="h-4 w-4" />
          Order requirements (validation criteria)
        </h3>
        <p className="text-xs text-muted-foreground">
          Conditions the customer&apos;s upload and order must satisfy before it can be placed.
          Products and promotions combine additively — the strictest bound wins. No rules means
          orders are accepted as before.
        </p>
      </div>
      {rules.length === 0 && (
        <p className="rounded-xl border-2 border-dashed border-primary/30 brand-wash p-3 text-sm text-muted-foreground">
          No requirements — any valid upload is accepted.
        </p>
      )}
      <ul className="space-y-3">
        {rules.map((rule, index) => {
          const ruleKey = `${idPrefix}-${rule.type}`;
          return (
            <li key={rule.type} className="space-y-3 rounded-xl border border-primary/15 bg-card p-3 shadow-card">
              <div className="flex items-center justify-between gap-3">
                <span className="pill-soft">{TYPE_LABELS[rule.type]}</span>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => removeRule(index)}
                  disabled={disabled}
                  aria-label={`Remove ${TYPE_LABELS[rule.type]} rule`}
                >
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                </Button>
              </div>
              {rule.type === "minimum_files" && (
                <div className="flex items-center gap-2">
                  <Label htmlFor={`${ruleKey}-value`} className="text-xs text-muted-foreground">
                    At least this many files
                  </Label>
                  <Input
                    id={`${ruleKey}-value`}
                    type="number"
                    min={1}
                    max={100}
                    step={1}
                    className="max-w-24"
                    disabled={disabled}
                    value={rule.value}
                    onChange={(event) =>
                      replaceRule(index, {
                        ...rule,
                        value: wholeNumber(event.target.value, rule.value) || rule.value,
                      })
                    }
                  />
                </div>
              )}
              {rule.type === "required_file_type" && (
                <div className="flex flex-wrap gap-x-4 gap-y-2">
                  {CRITERIA_ALLOWED_MIME_TYPES.map((mime) => (
                    <label key={mime} className="flex items-center gap-2 text-sm">
                      <Checkbox
                        disabled={disabled}
                        checked={rule.accept.includes(mime)}
                        onCheckedChange={(checked) => {
                          const accept =
                            checked === true
                              ? [...rule.accept, mime]
                              : rule.accept.filter((entry) => entry !== mime);
                          if (accept.length > 0) {
                            replaceRule(index, { ...rule, accept });
                          }
                        }}
                      />
                      {MIME_LABELS[mime] ?? mime}
                    </label>
                  ))}
                </div>
              )}
              {(rule.type === "minimum_file_size" || rule.type === "maximum_file_size") &&
                sizeInput(ruleKey, rule, (bytes) => replaceRule(index, { ...rule, bytes }))}
              {rule.type === "min_resolution" && (
                <div className="flex flex-wrap items-center gap-3">
                  <div className="flex items-center gap-2">
                    <Label htmlFor={`${ruleKey}-width`} className="text-xs text-muted-foreground">
                      Width ≥
                    </Label>
                    <Input
                      id={`${ruleKey}-width`}
                      type="number"
                      min={1}
                      step={1}
                      className="max-w-24"
                      disabled={disabled}
                      value={rule.width}
                      onChange={(event) =>
                        replaceRule(index, {
                          ...rule,
                          width: wholeNumber(event.target.value, rule.width) || rule.width,
                        })
                      }
                    />
                  </div>
                  <div className="flex items-center gap-2">
                    <Label htmlFor={`${ruleKey}-height`} className="text-xs text-muted-foreground">
                      Height ≥
                    </Label>
                    <Input
                      id={`${ruleKey}-height`}
                      type="number"
                      min={1}
                      step={1}
                      className="max-w-24"
                      disabled={disabled}
                      value={rule.height}
                      onChange={(event) =>
                        replaceRule(index, {
                          ...rule,
                          height: wholeNumber(event.target.value, rule.height) || rule.height,
                        })
                      }
                    />
                    <span className="text-sm text-muted-foreground">px</span>
                  </div>
                </div>
              )}
              {rule.type === "required_fields" && (
                <div className="flex flex-wrap gap-x-4 gap-y-2">
                  {(Object.keys(FIELD_OPTIONS) as CriteriaOrderField[]).map((name) => (
                    <label key={name} className="flex items-center gap-2 text-sm">
                      <Checkbox
                        disabled={disabled}
                        checked={rule.fields.includes(name)}
                        onCheckedChange={(checked) => {
                          const fields =
                            checked === true
                              ? [...new Set([...rule.fields, name])]
                              : rule.fields.filter((entry) => entry !== name);
                          if (fields.length > 0) {
                            replaceRule(index, { ...rule, fields });
                          }
                        }}
                      />
                      {FIELD_OPTIONS[name]}
                    </label>
                  ))}
                </div>
              )}
              <div className="space-y-1">
                <Label htmlFor={`${ruleKey}-message`} className="text-xs text-muted-foreground">
                  Customer hint (optional)
                </Label>
                <Input
                  id={`${ruleKey}-message`}
                  maxLength={300}
                  disabled={disabled}
                  value={rule.message ?? ""}
                  onChange={(event) => {
                    const message = event.target.value;
                    replaceRule(
                      index,
                      message.trim() ? { ...rule, message } : { ...rule, message: undefined },
                    );
                  }}
                  placeholder={hintFor(rule)}
                />
              </div>
              <p className="rounded-lg bg-primary/5 px-2.5 py-1.5 text-xs text-muted-foreground">
                {hintFor(rule)}
              </p>
            </li>
          );
        })}
      </ul>
      {rules.length < MAX_RULES && availableTypes.length > 0 && (
        <Select
          value=""
          disabled={disabled}
          onValueChange={(value) => addRule(value as ValidationCriterionType)}
        >
          <SelectTrigger
            aria-label="Add a requirement rule"
            className="max-w-64 rounded-pill border-dashed"
            id={`${idPrefix}-add`}
          >
            <SelectValue placeholder="+ Add requirement" />
          </SelectTrigger>
          <SelectContent>
            {availableTypes.map((type) => (
              <SelectItem key={type} value={type}>
                {TYPE_LABELS[type]}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}
    </div>
  );
}
