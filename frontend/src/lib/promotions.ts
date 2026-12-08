import { api } from "@/lib/api";
import type {
  AdminPromotion,
  CurrentUser,
  Promotion,
  PromotionBenefitType,
  PromotionCode,
  PromotionRedemption,
} from "@/lib/types";

export interface PromotionCodeInput {
  code: string;
  is_active?: boolean;
  /** Published on the offer page so the customer can redeem it without asking. */
  is_public?: boolean;
  max_redemptions?: number | null;
}

export interface PromotionPayload {
  name: string;
  slug?: string;
  description?: string;
  benefit_type: PromotionBenefitType;
  value: number;
  free_product?: number | null;
  free_quantity?: number;
  /** Buy 1 Take 1: pieces bought per free piece. */
  b1t1_quantity_threshold?: number;
  eligible_product?: number | null;
  eligible_category?: string;
  min_spend?: number;
  min_quantity?: number;
  starts_at?: string | null;
  ends_at?: string | null;
  status?: "draft" | "active" | "paused" | "ended";
  total_redemption_limit?: number | null;
  per_customer_limit?: number;
  budget_amount?: number | null;
  requires_code?: boolean;
  requires_email_verified?: boolean;
  is_featured?: boolean;
  landing_title?: string;
  landing_message?: string;
  banner_text?: string;
  terms_text?: string;
  cta_label?: string;
  /**
   * Codes to create together with the offer. The write-only half of the codes
   * contract: it never removes or edits a stored code, so a code-required offer
   * can be launched in a single save.
   */
  new_codes?: PromotionCodeInput[];
}

export interface VerificationResponse {
  detail: string;
  email_verified: boolean;
  claimed_orders: string[];
  user?: CurrentUser;
}

export async function fetchActivePromotions(): Promise<Promotion[]> {
  const { data } = await api.get<Promotion[]>("/promotions/active/");
  return data;
}

export async function fetchPromotion(slug: string): Promise<Promotion> {
  const { data } = await api.get<Promotion>(`/promotions/${encodeURIComponent(slug)}/`);
  return data;
}

export async function recordPromotionView(slug: string, utm?: Record<string, string>): Promise<void> {
  await api.post(`/promotions/${encodeURIComponent(slug)}/events/`, {
    event_type: "view",
    ...(utm ?? {}),
  });
}

export async function fetchAdminPromotions(): Promise<AdminPromotion[]> {
  const { data } = await api.get<AdminPromotion[]>("/admin/promotions/");
  return data;
}

export async function createPromotion(payload: PromotionPayload): Promise<AdminPromotion> {
  const { data } = await api.post<AdminPromotion>("/admin/promotions/", payload);
  return data;
}

export async function updatePromotion(
  id: number,
  payload: Partial<PromotionPayload>,
): Promise<AdminPromotion> {
  const { data } = await api.patch<AdminPromotion>(`/admin/promotions/${id}/`, payload);
  return data;
}

export async function deletePromotion(id: number): Promise<void> {
  await api.delete(`/admin/promotions/${id}/`);
}

export async function createPromotionCode(
  promotionId: number,
  payload: PromotionCodeInput,
): Promise<PromotionCode> {
  const { data } = await api.post<PromotionCode>(`/admin/promotions/${promotionId}/codes/`, payload);
  return data;
}

export async function updatePromotionCode(
  id: number,
  payload: Partial<PromotionCodeInput>,
): Promise<PromotionCode> {
  const { data } = await api.patch<PromotionCode>(`/admin/promotions/codes/${id}/`, payload);
  return data;
}

export async function deletePromotionCode(id: number): Promise<void> {
  await api.delete(`/admin/promotions/codes/${id}/`);
}

/** Flattens whatever DRF nested under a row into its first human sentence. */
function firstMessage(value: unknown): string {
  if (typeof value === "string") return value;
  if (Array.isArray(value)) {
    for (const entry of value) {
      const message = firstMessage(entry);
      if (message) return message;
    }
    return "";
  }
  if (value && typeof value === "object") {
    const row = value as Record<string, unknown>;
    // Prefer the fields the form actually renders, then fall back to anything.
    for (const key of ["code", "detail", "non_field_errors"]) {
      const message = firstMessage(row[key]);
      if (message) return message;
    }
    for (const message of Object.values(row)) {
      const nested = firstMessage(message);
      if (nested) return nested;
    }
  }
  return "";
}

/**
 * Per-row rejections for a `new_codes` batch, keyed by the index of the row the
 * admin typed. DRF reports nested `many=True` failures as an object of index to
 * field errors, which `apiErrorMessage` cannot turn into a sentence, so the form
 * needs the split-out map to mark the offending row instead of failing silently.
 */
export function promotionCodeErrors(error: unknown): Record<number, string> {
  const rows = (error as { response?: { data?: { new_codes?: unknown } } })?.response?.data
    ?.new_codes;
  const errors: Record<number, string> = {};
  const entries: [string, unknown][] = Array.isArray(rows)
    ? rows.map((row, index) => [String(index), row])
    : rows && typeof rows === "object"
      ? Object.entries(rows as Record<string, unknown>)
      : [];
  for (const [key, row] of entries) {
    const index = Number(key);
    if (!Number.isInteger(index)) continue;
    const message = firstMessage(row);
    if (message) errors[index] = message;
  }
  return errors;
}

export async function fetchPromotionRedemptions(
  promotionId?: number,
): Promise<PromotionRedemption[]> {
  const { data } = await api.get<PromotionRedemption[]>("/admin/promotions/redemptions/", {
    params: promotionId ? { promotion: promotionId } : undefined,
  });
  return data;
}

export function verifyEmail(token: string): Promise<VerificationResponse> {
  return api.post<VerificationResponse>("/auth/verify-email/", { token }).then(({ data }) => data);
}

export function resendVerificationEmail(): Promise<{ detail: string }> {
  return api.post("/auth/verify-email/resend/", {}).then(({ data }) => data);
}

export function claimGuestOrders(trackingId = ""): Promise<{ claimed_orders: string[]; count: number }> {
  return api.post("/auth/guest-orders/claim/", { tracking_id: trackingId }).then(({ data }) => data);
}
