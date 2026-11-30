import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { StrictMode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  refresh: vi.fn(),
  verifyEmail: vi.fn(),
  resendVerificationEmail: vi.fn(),
  loadGuestOrders: vi.fn(),
  removeGuestOrder: vi.fn(),
}));

vi.mock("@/components/auth", () => ({
  useAuth: () => ({
    user: {
      id: 1,
      email: "ada@example.com",
      email_verified: false,
    },
    refresh: mocks.refresh,
  }),
}));

vi.mock("@/lib/promotions", () => ({
  verifyEmail: mocks.verifyEmail,
  resendVerificationEmail: mocks.resendVerificationEmail,
}));

vi.mock("@/lib/api", () => ({
  apiErrorMessage: (error: unknown) => (error as Error).message,
  loadGuestOrders: mocks.loadGuestOrders,
  removeGuestOrder: mocks.removeGuestOrder,
}));

vi.mock("sonner", () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

import VerifyEmailPage from "@/pages/VerifyEmailPage";

function renderVerification() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <StrictMode>
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={["/verify-email?token=single-use-token"]}>
          <Routes>
            <Route path="/verify-email" element={<VerifyEmailPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    </StrictMode>,
  );
}

beforeEach(() => {
  mocks.refresh.mockReset().mockResolvedValue(undefined);
  mocks.verifyEmail.mockReset().mockResolvedValue({
    detail: "Email verified.",
    claimed_orders: ["PSP-CLAIMED"],
  });
  mocks.resendVerificationEmail.mockReset();
  mocks.loadGuestOrders.mockReset().mockReturnValue([
    { id: 10, tracking_id: "PSP-CLAIMED", created_at: "2026-11-30T10:00:00Z" },
    { id: 11, tracking_id: "PSP-OTHER", created_at: "2026-11-30T10:05:00Z" },
  ]);
  mocks.removeGuestOrder.mockReset();
});

describe("VerifyEmailPage", () => {
  it("verifies once under StrictMode and clears only claimed guest references", async () => {
    renderVerification();

    expect(await screen.findByText("Email verified.")).toBeInTheDocument();
    expect(screen.getByText("PSP-CLAIMED")).toBeInTheDocument();

    await waitFor(() => expect(mocks.refresh).toHaveBeenCalledTimes(1));
    expect(mocks.verifyEmail).toHaveBeenCalledTimes(1);
    expect(mocks.verifyEmail).toHaveBeenCalledWith("single-use-token");
    expect(mocks.removeGuestOrder).toHaveBeenCalledTimes(1);
    expect(mocks.removeGuestOrder).toHaveBeenCalledWith(10);
  });
});
