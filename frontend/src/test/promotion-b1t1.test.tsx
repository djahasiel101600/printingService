import { act, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/components/auth", () => ({ useAuth: () => ({ user: null }) }));

import {
  b1t1BenefitLabel,
  PromotionBenefitBadge,
} from "@/components/PromotionBenefitBadge";
import { PromotionCountdown } from "@/components/PromotionCountdown";
import PromotionOrderFields from "@/components/PromotionOrderFields";
import QuoteBreakdown from "@/components/QuoteBreakdown";
import type { Quote, QuoteLine } from "@/lib/types";

/**
 * Customer-side rendering of the Buy 1 Take 1 benefit.
 *
 * The free pieces come back from the quote engine as their own line kind, so the
 * tests below lock the three places that surface it — the pill, the price
 * breakdown and the applied-promotion row — and re-check that adding a fourth
 * benefit type did not disturb the other three or the live countdown.
 */

function quoteLine(overrides: Partial<QuoteLine> = {}): QuoteLine {
  return {
    label: "Line",
    color_mode: null,
    pages: null,
    copies: null,
    unit_price: 0,
    unit_price_peso: 0,
    sides: null,
    amount: 0,
    amount_peso: 0,
    ...overrides,
  };
}

describe("PromotionBenefitBadge", () => {
  it("names the offer using the gold pill and the stored threshold", () => {
    const { container } = render(<PromotionBenefitBadge benefit_type="buy1take1" />);
    expect(container.firstElementChild).toHaveClass("pill-gold");
    expect(screen.getByText("Buy 1, Get 1 Free")).toBeInTheDocument();

    const raised = render(
      <PromotionBenefitBadge benefit_type="buy1take1" b1t1_quantity_threshold={2} free_units={2} />,
    );
    expect(raised.container.firstElementChild?.textContent).toBe("Buy 2, Get 2 Free · 2 free");
  });

  it("renders nothing for the benefit types that already describe their saving", () => {
    const { container } = render(
      <div>
        <PromotionBenefitBadge benefit_type="percentage" />
        <PromotionBenefitBadge benefit_type="fixed_amount" />
        <PromotionBenefitBadge benefit_type="free_product" />
        <PromotionBenefitBadge />
      </div>,
    );
    expect(container.querySelector(".pill-gold")).toBeNull();
    expect(container.textContent).toBe("");
  });

  it("clamps nonsense thresholds to one block", () => {
    expect(b1t1BenefitLabel()).toBe("Buy 1, Get 1 Free");
    expect(b1t1BenefitLabel(0)).toBe("Buy 1, Get 1 Free");
    expect(b1t1BenefitLabel(-3)).toBe("Buy 1, Get 1 Free");
    expect(b1t1BenefitLabel(2.9)).toBe("Buy 2, Get 2 Free");
  });
});

describe("QuoteBreakdown", () => {
  it("shows the gifted pieces as their own subtracted line", () => {
    render(
      <QuoteBreakdown
        lines={[
          quoteLine({
            label: "2x2 ID Picture",
            kind: "catalogue",
            quantity: 4,
            unit_label: "piece",
            unit_price: 3000,
            unit_price_peso: 30,
            amount: 12000,
            amount_peso: 120,
          }),
          quoteLine({
            label: "Buy 1 Take 1 — 2 free",
            kind: "buy1take1",
            unit_price: -6000,
            unit_price_peso: -60,
            amount: -6000,
            amount_peso: -60,
          }),
        ]}
      />,
    );

    expect(screen.getByText("Buy 1 Take 1 — 2 free")).toBeInTheDocument();
    expect(screen.getByText("Free pieces included")).toBeInTheDocument();
    expect(screen.getByText("−₱60.00")).toBeInTheDocument();
    expect(screen.queryByText("Discount applied")).not.toBeInTheDocument();
  });

  it("keeps the wording of the other discount lines untouched", () => {
    render(
      <QuoteBreakdown
        lines={[
          quoteLine({
            label: "Promotion: Ten percent off",
            kind: "promotion",
            unit_price_peso: -30,
            amount_peso: -30,
          }),
        ]}
      />,
    );

    expect(screen.getByText("Discount applied")).toBeInTheDocument();
    expect(screen.getByText("−₱30.00")).toBeInTheDocument();
    expect(screen.queryByText("Free pieces included")).not.toBeInTheDocument();
  });
});

describe("checkout promotion row", () => {
  const quote: Quote = {
    lines: [],
    subtotal: 6000,
    subtotal_peso: 60,
    min_partial_peso: 30,
    applied_promotions: [
      {
        id: 7,
        name: "Buy 1 Take 1 ID pictures",
        benefit_type: "buy1take1",
        free_units: 2,
        b1t1_quantity_threshold: 1,
        discount_amount: 6000,
        discount_peso: 60,
      },
    ],
  };

  it("badges the applied offer and its free pieces", () => {
    render(
      <MemoryRouter>
        <PromotionOrderFields
          promotion="buy-1-take-1-id-pictures"
          code=""
          quote={quote}
          quoteLoading={false}
          quoteError={null}
          onPromotionChange={vi.fn()}
          onCodeChange={vi.fn()}
        />
      </MemoryRouter>,
    );

    expect(screen.getByText("Buy 1 Take 1 ID pictures")).toBeInTheDocument();
    expect(screen.getByText("Promotion applied")).toBeInTheDocument();
    expect(screen.getByText("Buy 1, Get 1 Free")).toBeInTheDocument();
    expect(screen.getByText("· 2 free")).toBeInTheDocument();
    expect(screen.getByText("−₱60.00")).toBeInTheDocument();
  });
});

describe("Buy 1 Take 1 alongside the live countdown", () => {
  const NOON = new Date("2026-12-05T12:00:00Z");

  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(NOON);
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("keeps ticking every second next to the badge", () => {
    render(
      <div className="flex flex-wrap items-center gap-2">
        <PromotionBenefitBadge benefit_type="buy1take1" b1t1_quantity_threshold={1} />
        <PromotionCountdown
          is_live
          ends_at={new Date(NOON.getTime() + 2 * 60 * 1000 + 10 * 1000).toISOString()}
        />
      </div>,
    );

    expect(screen.getByText("Buy 1, Get 1 Free")).toBeInTheDocument();
    expect(screen.getByRole("timer")).toBeInTheDocument();
    expect(screen.getByText("10")).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(screen.getByText("09")).toBeInTheDocument();
    expect(screen.getByText("Buy 1, Get 1 Free")).toBeInTheDocument();
  });
});
