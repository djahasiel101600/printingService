import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import FilePreviewDialog, {
  buildFilePath,
  buildFileUrl,
} from "@/components/FilePreviewDialog";
import TrackOrderPage from "@/pages/TrackOrderPage";
import { saveGuestOrder } from "@/lib/api";
import type { OrderFile, TrackResult } from "@/lib/types";

const { getMock, postMock } = vi.hoisted(() => ({
  getMock: vi.fn(),
  postMock: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  API_URL: "https://print.example/api",
  api: { get: getMock, post: postMock },
  apiErrorMessage: (error: unknown) =>
    (error as { response?: { data?: { detail?: string } } }).response?.data?.detail
    ?? "Request failed",
  saveGuestOrder: vi.fn(),
}));

vi.mock("sonner", () => ({
  toast: { error: vi.fn(), success: vi.fn(), info: vi.fn() },
}));

const trackedOrder: TrackResult = {
  id: 42,
  tracking_id: "PSP-SECU-RE42",
  status: "awaiting_payment",
  status_display: "Awaiting Payment",
  client_name: "Security Guest",
  subtotal_peso: 18,
  amount_paid_peso: 0,
  balance_due_peso: 18,
  reprint_count: 0,
  files: [{
    id: 9,
    file_name: "report.pdf",
    page_count: 1,
    file_type: "pdf",
    current_version: 1,
  }],
  history: [],
  created_at: "2026-01-01T08:00:00Z",
  updated_at: "2026-01-01T08:00:00Z",
};

function LocationProbe() {
  const location = useLocation();
  return <p data-testid="location">{location.pathname}{location.search}</p>;
}

beforeEach(() => {
  getMock.mockReset();
  postMock.mockReset();
  vi.mocked(saveGuestOrder).mockClear();
});

describe("guest tracking security contract", () => {
  it("posts tracking credentials and navigates without putting them in the URL", async () => {
    postMock.mockResolvedValue({ data: trackedOrder });
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/track"]}>
        <Routes>
          <Route path="/track" element={<TrackOrderPage />} />
          <Route path="/orders/:id" element={<LocationProbe />} />
        </Routes>
      </MemoryRouter>,
    );

    await user.type(screen.getByLabelText("Tracking ID"), trackedOrder.tracking_id);
    await user.type(screen.getByLabelText(/Email, phone or Facebook name/i), "private@example.com");
    await user.click(screen.getByRole("button", { name: "Track order" }));

    expect((await screen.findAllByText(trackedOrder.tracking_id)).length).toBeGreaterThan(0);
    expect(postMock).toHaveBeenCalledWith("/orders/track/", {
      tracking_id: trackedOrder.tracking_id,
      contact: "private@example.com",
    });
    expect(getMock).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: /Open order details/i }));
    expect(saveGuestOrder).toHaveBeenCalledWith({
      id: 42,
      tracking_id: trackedOrder.tracking_id,
      created_at: trackedOrder.created_at,
    });
    expect(screen.getByTestId("location")).toHaveTextContent("/orders/42");
    expect(screen.getByTestId("location")).not.toHaveTextContent("PSP-SECU-RE42");
    expect(screen.getByTestId("location")).not.toHaveTextContent("private@example.com");
  });
});

describe("private preview and download URL contract", () => {
  it("builds authenticated API paths without tracking or contact query parameters", () => {
    const path = buildFilePath(42, 9, { variant: "edited", download: true });
    expect(path).toBe("/orders/42/files/9/preview/?variant=edited&download=1");
    expect(buildFileUrl(42, 9, { variant: "original" })).toBe(
      "https://print.example/api/orders/42/files/9/preview/?variant=original",
    );
    expect(path).not.toContain("tracking");
    expect(path).not.toContain("contact");
    expect(path).not.toContain("PSP-");
  });

  it("fetches previews as Axios blobs through the guarded endpoint", async () => {
    getMock.mockResolvedValue({
      data: new Blob(["%PDF-1.4"], { type: "application/pdf" }),
    });
    Object.defineProperty(URL, "createObjectURL", {
      configurable: true,
      value: vi.fn(() => "blob:printservice-preview"),
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      configurable: true,
      value: vi.fn(),
    });
    const file = {
      id: 9,
      file_name: "report.pdf",
      file_type: "pdf",
      content_type: "application/pdf",
      size: 8,
      page_count: 1,
      has_edits: false,
      has_final_file: false,
      page_selection_active: false,
      selected_pages: [],
      current_version: 1,
      replaced_by_admin: false,
    } as unknown as OrderFile;
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <FilePreviewDialog file={file} orderId={42} onClose={vi.fn()} />
      </QueryClientProvider>,
    );

    await waitFor(() => expect(getMock).toHaveBeenCalledWith(
      "/orders/42/files/9/preview/?variant=original",
      { responseType: "blob" },
    ));
    expect(getMock.mock.calls[0][0]).not.toContain("tracking");
    expect(getMock.mock.calls[0][0]).not.toContain("contact");
    expect(await screen.findByTitle("Preview of report.pdf")).toHaveAttribute(
      "src",
      "blob:printservice-preview#page=1&zoom=100&toolbar=1",
    );
  });
});
