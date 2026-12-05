import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import AdminOrderDetailPage from "@/pages/AdminOrderDetailPage";
import type { CurrentUser, Order } from "@/lib/types";
import { adminUser, catalogueOrder } from "@/test/catalogue-fixtures";

/**
 * Deleting an order is guarded server-side: the API stores a reason on the order
 * and refuses the call without one. These tests lock the dialog to that contract,
 * because a bodyless DELETE made the feature unusable (400 every time) while the
 * UI still advertised it.
 */

const authState: { user: CurrentUser | null } = { user: adminUser };
const { getMock, deleteMock } = vi.hoisted(() => ({
  getMock: vi.fn(),
  deleteMock: vi.fn(),
}));

vi.mock("@/components/auth", () => ({ useAuth: () => authState }));
vi.mock("@/lib/api", () => ({
  api: {
    get: getMock,
    post: vi.fn(),
    put: vi.fn(),
    patch: vi.fn(),
    delete: deleteMock,
  },
  apiErrorMessage: (error: unknown) => {
    const detail = (error as { response?: { data?: { detail?: string } } })
      .response?.data?.detail;
    return detail ?? (error instanceof Error ? error.message : "Request failed");
  },
  loadGuestOrders: () => [],
  saveGuestOrder: vi.fn(),
}));
vi.mock("sonner", () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}));
vi.mock("@/components/FilePreviewDialog", () => ({ default: () => null }));
vi.mock("@/components/OrderReceiptDialog", () => ({ default: () => null }));

import { toast } from "sonner";

function blocked(detail: string, code: string) {
  return { response: { data: { detail, code } } };
}

function renderDetail(): void {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/admin/orders/17"]}>
        <Routes>
          <Route path="/admin/orders/:id" element={<AdminOrderDetailPage />} />
          <Route path="*" element={<p>Navigation destination</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

async function openDeleteDialog() {
  renderDetail();
  await userEvent.click(await screen.findByRole("button", { name: /delete order/i }));
  return screen.findByRole("dialog");
}

beforeEach(() => {
  vi.clearAllMocks();
  authState.user = adminUser;
  const order: Order = { ...catalogueOrder, order_mode: "custom" };
  getMock.mockResolvedValue({ data: order });
  deleteMock.mockResolvedValue({ status: 204 });
});

afterEach(() => {
  vi.useRealTimers();
});

describe("the delete dialog collects the reason the API demands", () => {
  it("will not fire a delete while the reason is empty", async () => {
    const dialog = await openDeleteDialog();
    const confirm = within(dialog).getByRole("button", { name: /delete forever/i });
    expect(within(dialog).getByLabelText(/reason/i)).toBeInTheDocument();
    expect(confirm).toBeDisabled();
    await userEvent.click(confirm);
    expect(deleteMock).not.toHaveBeenCalled();
  });

  it("sends the typed reason in the DELETE body and leaves on success", async () => {
    const dialog = await openDeleteDialog();
    await userEvent.type(
      within(dialog).getByLabelText(/^reason/i),
      "Duplicate of PSP-1234-ABCD",
    );
    const confirm = within(dialog).getByRole("button", { name: /delete forever/i });
    expect(confirm).toBeEnabled();
    await userEvent.click(confirm);

    await waitFor(() =>
      expect(deleteMock).toHaveBeenCalledWith("/admin/orders/17/", {
        data: { reason: "Duplicate of PSP-1234-ABCD" },
      }),
    );
    await waitFor(() => expect(toast.success).toHaveBeenCalled());
    expect(await screen.findByText("Navigation destination")).toBeInTheDocument();
  });

  it("drops the typed reason when the admin backs out", async () => {
    const dialog = await openDeleteDialog();
    await userEvent.type(within(dialog).getByLabelText(/^reason/i), "Wrong order");
    await userEvent.click(within(dialog).getByRole("button", { name: /go back/i }));

    await userEvent.click(
      await screen.findByRole("button", { name: /delete order/i }),
    );
    const reopened = await screen.findByRole("dialog");
    expect(within(reopened).getByLabelText(/^reason/i)).toHaveValue("");
    expect(deleteMock).not.toHaveBeenCalled();
  });
});

describe("a refused delete stays in the dialog", () => {
  it("offers an override for an unresolved refund and resends with it", async () => {
    deleteMock
      .mockRejectedValueOnce(
        blocked(
          "Refunds for this order are still pending or failed. Wait for reconciliation or provide an explicit override reason.",
          "refund_unresolved",
        ),
      )
      .mockResolvedValueOnce({ status: 204 });
    const dialog = await openDeleteDialog();
    await userEvent.type(within(dialog).getByLabelText(/^reason/i), "Cancelled by customer");
    await userEvent.click(
      within(dialog).getByRole("button", { name: /delete forever/i }),
    );

    expect(
      await within(dialog).findByText(/still pending or failed/i),
    ).toBeInTheDocument();
    const override = await within(dialog).findByLabelText(/override reason/i);

    await userEvent.type(override, "Cash refund handed back at the counter");
    await userEvent.click(
      within(dialog).getByRole("button", { name: /delete forever/i }),
    );

    await waitFor(() => expect(deleteMock).toHaveBeenCalledTimes(2));
    expect(deleteMock.mock.calls[1][1]).toEqual({
      data: {
        reason: "Cancelled by customer",
        override_reason: "Cash refund handed back at the counter",
      },
    });
    expect(toast.error).not.toHaveBeenCalled();
  });

  it("does not offer an override for a job still in the printer queue", async () => {
    deleteMock.mockRejectedValueOnce(
      blocked(
        "This order still has jobs in the printer queue. Wait for them to finish before deleting it.",
        "print_job_in_flight",
      ),
    );
    const dialog = await openDeleteDialog();
    await userEvent.type(within(dialog).getByLabelText(/^reason/i), "No longer needed");
    await userEvent.click(
      within(dialog).getByRole("button", { name: /delete forever/i }),
    );

    expect(
      await within(dialog).findByText(/still has jobs in the printer queue/i),
    ).toBeInTheDocument();
    expect(
      within(dialog).queryByLabelText(/override reason/i),
    ).not.toBeInTheDocument();
    // The dialog stays open with the reason intact so it can be retried later.
    expect(within(dialog).getByLabelText(/^reason/i)).toHaveValue("No longer needed");
  });

  it("keeps any other failure as a toast", async () => {
    deleteMock.mockRejectedValueOnce(new Error("Server error"));
    const dialog = await openDeleteDialog();
    await userEvent.type(within(dialog).getByLabelText(/^reason/i), "Test");
    await userEvent.click(
      within(dialog).getByRole("button", { name: /delete forever/i }),
    );
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Server error"));
  });
});

describe("who may delete", () => {
  it("hides the control from an approver, matching the API", async () => {
    authState.user = {
      ...adminUser,
      role: "approver",
      is_shop_admin: false,
      is_approver: true,
      can_review_orders: true,
    };
    renderDetail();
    await screen.findByText(/PSP-CAT-001/i);
    expect(
      screen.queryByRole("button", { name: /delete order/i }),
    ).not.toBeInTheDocument();
  });
});
