import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError } from "axios";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import PromotionForm, { suggestCode } from "@/components/PromotionForm";
import OfferPage from "@/pages/OfferPage";
import type { AdminPromotion, Promotion, PromotionCode } from "@/lib/types";

/**
 * Promo codes end to end in the UI.
 *
 * Admin side: a code-required offer used to be un-creatable in one save — the codes
 * panel only rendered for an already-saved promotion, and the API refused `active` +
 * `requires_code` while no code existed. These tests lock the queued codes, the guard
 * that mirrors the server rule, and the row-level error mapping.
 *
 * Customer side: `?code=` was already honoured by checkout but nothing ever set it, so
 * the offer page has to name a published code and hand it to the order.
 */

const mocks = vi.hoisted(() => ({
  createPromotion: vi.fn(),
  updatePromotion: vi.fn(),
  updatePromotionCode: vi.fn(),
  deletePromotionCode: vi.fn(),
  fetchPromotion: vi.fn(),
  recordPromotionView: vi.fn(),
  fetchAllCatalogueProducts: vi.fn(),
}));

vi.mock("@/lib/promotions", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/promotions")>()),
  createPromotion: mocks.createPromotion,
  updatePromotion: mocks.updatePromotion,
  updatePromotionCode: mocks.updatePromotionCode,
  deletePromotionCode: mocks.deletePromotionCode,
  fetchPromotion: mocks.fetchPromotion,
  recordPromotionView: mocks.recordPromotionView,
}));
vi.mock("@/lib/catalogue", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/catalogue")>()),
  fetchAllCatalogueProducts: mocks.fetchAllCatalogueProducts,
}));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

import { toast } from "sonner";

function adminPromotion(overrides: Partial<AdminPromotion> = {}): AdminPromotion {
  return {
    id: 1,
    name: "Welcome back",
    slug: "welcome-back",
    description: "",
    benefit_type: "percentage",
    value: 20,
    free_product: null,
    free_quantity: 1,
    b1t1_quantity_threshold: 1,
    eligible_product: null,
    eligible_category: "",
    min_spend: 0,
    min_quantity: 1,
    starts_at: null,
    ends_at: null,
    requires_code: true,
    requires_email_verified: true,
    is_featured: false,
    landing_title: "",
    landing_message: "",
    banner_text: "",
    terms_text: "",
    cta_label: "Claim this offer",
    validation_criteria: [],
    is_live: true,
    status: "active",
    total_redemption_limit: null,
    per_customer_limit: 1,
    budget_amount: null,
    redemption_count: 0,
    budget_used: 0,
    remaining_budget: null,
    codes: [],
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:00Z",
    ...overrides,
  };
}

function codeFixture(overrides: Partial<PromotionCode> = {}): PromotionCode {
  return {
    id: 11,
    promotion: 1,
    code: "OPEN",
    is_active: true,
    is_public: true,
    max_redemptions: null,
    redemption_count: 2,
    created_at: "2026-12-01T00:00:00Z",
    ...overrides,
  };
}

function publicPromotion(overrides: Partial<Promotion> = {}): Promotion {
  return {
    id: 1,
    name: "Welcome back",
    slug: "welcome-back",
    description: "Twenty percent off ID pictures",
    benefit_type: "percentage",
    value: 20,
    free_product: null,
    free_quantity: 1,
    b1t1_quantity_threshold: 1,
    eligible_product: null,
    eligible_category: "",
    min_spend: 0,
    min_quantity: 1,
    starts_at: null,
    ends_at: null,
    requires_code: true,
    requires_email_verified: false,
    is_featured: false,
    landing_title: "Welcome back",
    landing_message: "",
    banner_text: "",
    terms_text: "",
    cta_label: "Claim this offer",
    validation_criteria: [],
    is_live: true,
    ...overrides,
  };
}

function renderWithClient(ui: ReactNode): void {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

function renderForm(promotion: AdminPromotion | null): void {
  renderWithClient(
    <MemoryRouter>
      <PromotionForm open promotion={promotion} products={[]} onClose={vi.fn()} onSaved={vi.fn()} />
    </MemoryRouter>,
  );
}

function renderOffer(): void {
  renderWithClient(
    <MemoryRouter initialEntries={["/offers/welcome-back"]}>
      <Routes>
        <Route path="/offers/:slug" element={<OfferPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

const codeInput = () => screen.getByLabelText(/new promotion code/i);
const limitInput = () => screen.getByLabelText(/code redemption limit/i);
const publicToggle = () => screen.getByLabelText(/^show to customers$/i);
const addCode = () => screen.getByRole("button", { name: /add code/i });

/** A 400 body shaped like the ones the promotions API actually returns. */
function axiosResponse(data: unknown) {
  return {
    status: 400,
    statusText: "Bad Request",
    headers: {},
    config: {},
    data,
  } as never;
}

beforeEach(() => {
  vi.clearAllMocks();
  mocks.createPromotion.mockResolvedValue(adminPromotion());
  mocks.updatePromotion.mockResolvedValue(adminPromotion());
  mocks.updatePromotionCode.mockImplementation(async (_id: number, patch: Partial<PromotionCode>) => ({
    ...codeFixture(),
    ...patch,
  }));
  mocks.deletePromotionCode.mockResolvedValue(undefined);
  mocks.recordPromotionView.mockResolvedValue(undefined);
  mocks.fetchAllCatalogueProducts.mockResolvedValue([]);
});

describe("suggestCode", () => {
  it("builds a memorable first draft out of the name and the percentage", () => {
    expect(suggestCode("Welcome back", "percentage", "20")).toBe("WELCOMEBACK20");
    expect(suggestCode("December flyer rush", "percentage", "15")).toBe("DECEMBERFLYERRUSH15");
  });

  it("leaves the money benefits without a number and stays inside the column limit", () => {
    expect(suggestCode("Holiday treat", "fixed_amount", "50.00")).toBe("HOLIDAYTREAT");
    expect(suggestCode("", "percentage", "10")).toBe("OFFER10");
    // Long names contribute at most three words of twenty characters, then the tag.
    expect(suggestCode("a".repeat(40), "percentage", "10")).toBe(`${"A".repeat(20)}10`);
  });
});

describe("the codes panel while creating an offer", () => {
  it("is there before the promotion exists and queues codes for the save", async () => {
    renderForm(null);
    await userEvent.type(screen.getByLabelText(/^name$/i), "Welcome back");
    await userEvent.click(screen.getByLabelText(/requires a code/i));

    // The suggestion is prefilled rather than an empty box the admin must invent for.
    expect(codeInput()).toHaveValue("WELCOMEBACK10");
    await userEvent.type(limitInput(), "50");
    await userEvent.click(addCode());

    await userEvent.type(codeInput(), "PARTNER");
    await userEvent.click(publicToggle());
    await userEvent.click(addCode());

    expect(within(screen.getByRole("list", { name: /codes to create/i })).getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByText("Private code · created on save")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /create promotion/i }));
    await waitFor(() => expect(mocks.createPromotion).toHaveBeenCalled());

    const payload = mocks.createPromotion.mock.calls[0][0];
    expect(payload.requires_code).toBe(true);
    expect(payload.new_codes).toEqual([
      { code: "WELCOMEBACK10", max_redemptions: 50, is_public: true },
      { code: "PARTNER", max_redemptions: null, is_public: false },
    ]);
  });

  it("drops a queued code before it is written", async () => {
    renderForm(null);
    await userEvent.type(screen.getByLabelText(/^name$/i), "Throwaway");
    await userEvent.type(codeInput(), "TEMP");
    await userEvent.click(addCode());
    await userEvent.click(screen.getByRole("button", { name: /remove temp/i }));

    expect(screen.getByText("No codes yet.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /create promotion/i }));
    await waitFor(() => expect(mocks.createPromotion).toHaveBeenCalled());
    expect(mocks.createPromotion.mock.calls[0][0].new_codes).toEqual([]);
  });

  it("refuses to activate a code-required offer until a code is queued", async () => {
    renderForm(null);
    await userEvent.type(screen.getByLabelText(/^name$/i), "Needs a code");
    await userEvent.click(screen.getByLabelText(/requires a code/i));
    await userEvent.click(screen.getByRole("combobox", { name: "Status" }));
    await userEvent.click(await screen.findByRole("option", { name: "Active" }));

    expect(await screen.findByText(/needs a code\. add one above/i)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /create promotion/i }));
    expect(mocks.createPromotion).not.toHaveBeenCalled();
    expect(toast.error).toHaveBeenCalledWith("Add a code before activating an offer that requires one.");

    await userEvent.click(addCode());
    expect(screen.queryByText(/needs a code\. add one above/i)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /create promotion/i }));
    await waitFor(() => expect(mocks.createPromotion).toHaveBeenCalled());
  });

  it("points a rejected batch at the row the admin typed", async () => {
    // DRF keys nested `many=True` failures by list index, so the whole payload has to
    // stay recoverable instead of collapsing into "Something went wrong".
    mocks.createPromotion.mockRejectedValue(
      new AxiosError("Request failed", "ERR_BAD_REQUEST", undefined, undefined, axiosResponse({
        new_codes: { 1: { code: ["That code is already used by another offer."] } },
      })),
    );
    renderForm(null);
    await userEvent.type(screen.getByLabelText(/^name$/i), "Clashing codes");
    await userEvent.type(codeInput(), "FIRST");
    await userEvent.click(addCode());
    await userEvent.type(codeInput(), "TAKEN");
    await userEvent.click(addCode());
    await userEvent.click(screen.getByRole("button", { name: /create promotion/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "That code is already used by another offer.",
    );
    expect(toast.error).toHaveBeenCalledWith(
      "Some codes were rejected. Fix the highlighted rows and save again.",
    );
    // Nothing is thrown away: both rows stay queued so only the clash needs fixing.
    expect(within(screen.getByRole("list", { name: /codes to create/i })).getAllByRole("listitem")).toHaveLength(2);
  });

  it("keeps an unrelated field error as a toast", async () => {
    mocks.createPromotion.mockRejectedValue(
      new AxiosError("Request failed", "ERR_BAD_REQUEST", undefined, undefined, axiosResponse({
        requires_code: "Add an active code before activating this offer.",
      })),
    );
    renderForm(null);
    await userEvent.type(screen.getByLabelText(/^name$/i), "Budget too low");
    await userEvent.type(codeInput(), "FINE");
    await userEvent.click(addCode());
    await userEvent.click(screen.getByRole("button", { name: /create promotion/i }));
    await waitFor(() =>
      expect(toast.error).toHaveBeenCalledWith("Add an active code before activating this offer."),
    );
  });
});

describe("the codes panel on a saved offer", () => {
  it("hides a code from customers without switching it off", async () => {
    const promotion = adminPromotion({
      codes: [codeFixture({ id: 11, code: "OPEN", is_public: true })],
    });
    renderForm(promotion);

    expect(screen.getByText(/2 redeemed · shown to customers/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /make private/i }));

    await waitFor(() => expect(mocks.updatePromotionCode).toHaveBeenCalledWith(11, { is_public: false }));
    expect(mocks.updatePromotion).not.toHaveBeenCalled();
  });

  it("sends queued codes with the edit and leaves stored rows alone", async () => {
    const promotion = adminPromotion({
      codes: [codeFixture({ id: 11, code: "OPEN", is_public: false })],
    });
    renderForm(promotion);
    expect(screen.getByText(/private code/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /make public/i })).toBeInTheDocument();

    await userEvent.type(codeInput(), "SECOND");
    await userEvent.click(addCode());
    await userEvent.click(screen.getByRole("button", { name: /save changes/i }));

    await waitFor(() => expect(mocks.updatePromotion).toHaveBeenCalled());
    expect(mocks.updatePromotion.mock.calls[0][1].new_codes).toEqual([
      { code: "SECOND", max_redemptions: null, is_public: true },
    ]);
    expect(mocks.createPromotion).not.toHaveBeenCalled();
  });
});

describe("the offer page hands the code to checkout", () => {
  it("shows a published code and puts it on the order link", async () => {
    mocks.fetchPromotion.mockResolvedValue(publicPromotion({ public_codes: ["WELCOME20", "PARTNER"] }));
    renderOffer();

    expect(await screen.findByText("WELCOME20")).toBeInTheDocument();
    expect(screen.getByText(/also accepts PARTNER/i)).toBeInTheDocument();

    const link = screen.getByRole("link", { name: /claim this offer/i });
    expect(link.getAttribute("href")).toContain("promotion=welcome-back");
    expect(link.getAttribute("href")).toContain("code=WELCOME20");
  });

  it("copies the code when the clipboard is available", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
    mocks.fetchPromotion.mockResolvedValue(publicPromotion({ public_codes: ["WELCOME20"] }));
    renderOffer();

    await userEvent.click(await screen.findByRole("button", { name: /copy code/i }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("WELCOME20"));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Code copied."));
  });

  it("names no code when the admin kept every one of them private", async () => {
    mocks.fetchPromotion.mockResolvedValue(publicPromotion({ public_codes: [] }));
    renderOffer();

    expect(await screen.findByText(/needs a code\. we are not allowed to show it here/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /copy code/i })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /claim this offer/i }).getAttribute("href")).not.toContain("code=");
  });

  it("leaves an offer that needs no code without a code line", async () => {
    mocks.fetchPromotion.mockResolvedValue(publicPromotion({ requires_code: false, public_codes: [] }));
    renderOffer();

    await screen.findByRole("link", { name: /claim this offer/i });
    expect(screen.queryByText(/your promo code/i)).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /claim this offer/i }).getAttribute("href")).not.toContain("code=");
  });
});
