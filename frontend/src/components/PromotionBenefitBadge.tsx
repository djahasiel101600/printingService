import { Gift } from "lucide-react";

import type { Quote } from "@/lib/types";
import { cn, formatQuantityUnit } from "@/lib/utils";

/**
 * Customer-facing pill for Buy 1 Take 1 offers.
 *
 * Only the B1T1 benefit gets a badge: percentage and fixed-amount offers already
 * state their saving in the banner or landing copy, and `free_product` offers name
 * their gift through the featured product block. Renders nothing for those so
 * existing pages keep their current wording.
 */

/** Plain-text form of the benefit, for places that cannot show a pill. */
export function b1t1BenefitLabel(threshold?: number | null): string {
  const n = Math.max(1, Math.floor(threshold ?? 1));
  return `Buy ${n}, Get ${n} Free`;
}

/**
 * Spell out what a live Buy 1 Take 1 quote does to the order: the shop produces
 * more pieces than the customer typed, and the price stays where they put it.
 * Returns "" when no gift is attached, so callers can render the string directly.
 */
export function b1t1DeliveryNote(quote: Quote | null | undefined, unitLabel?: string | null): string {
  const bonus = Math.max(0, Math.floor(quote?.bonus_quantity ?? 0));
  if (!bonus) return "";
  const paid = Math.max(0, Math.floor(quote?.paid_quantity ?? 0));
  const delivered = Math.max(0, Math.floor(quote?.delivered_quantity ?? paid + bonus));
  return `You pay for ${formatQuantityUnit(paid, unitLabel)}, we print ${formatQuantityUnit(
    delivered,
    unitLabel,
  )} — ${formatQuantityUnit(bonus, unitLabel)} free.`;
}

interface PromotionBenefitBadgeProps {
  benefit_type?: string;
  b1t1_quantity_threshold?: number | null;
  /** Pieces already applied to a quote; shown as a suffix when known. */
  free_units?: number;
  className?: string;
}

export function PromotionBenefitBadge({
  benefit_type,
  b1t1_quantity_threshold,
  free_units,
  className,
}: PromotionBenefitBadgeProps) {
  if (benefit_type !== "buy1take1") return null;
  const units = Math.max(0, Math.floor(free_units ?? 0));

  return (
    <span className={cn("pill-gold w-fit", className)}>
      <Gift className="h-3 w-3" aria-hidden="true" />
      {b1t1BenefitLabel(b1t1_quantity_threshold)}
      {units > 0 && <span className="font-extrabold"> · {units} free</span>}
    </span>
  );
}

export default PromotionBenefitBadge;
