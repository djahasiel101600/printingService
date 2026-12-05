import { api } from "@/lib/api";
import type {
  AdminPromotion,
  CurrentUser,
  Promotion,
  PromotionBenefitType,
  PromotionCode,
  PromotionRedemption,
} from "@/lib/types";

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
  payload: { code: string; is_active?: boolean; max_redemptions?: number | null },
): Promise<PromotionCode> {
  const { data } = await api.post<PromotionCode>(`/admin/promotions/${promotionId}/codes/`, payload);
  return data;
}

export async function updatePromotionCode(
  id: number,
  payload: Partial<{ code: string; is_active: boolean; max_redemptions: number | null }>,
): Promise<PromotionCode> {
  const { data } = await api.patch<PromotionCode>(`/admin/promotions/codes/${id}/`, payload);
  return data;
}

export async function deletePromotionCode(id: number): Promise<void> {
  await api.delete(`/admin/promotions/codes/${id}/`);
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
