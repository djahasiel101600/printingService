import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import AppShell from "@/components/AppShell";
import NotificationBell from "@/components/NotificationBell";
import {
  currentPermission,
  ensureNotificationWorker,
  requestNotificationPermission,
  showDesktopAlert,
} from "@/lib/browser-notifications";
import {
  NOTIFICATION_POLL_MS,
  fetchNotificationFeed,
  formatAlertAge,
  markAllNotificationsRead,
  markNotificationsRead,
} from "@/lib/notifications";
import type { StaffNotification } from "@/lib/notifications";
import type { CurrentUser } from "@/lib/types";

/**
 * Locks the three promises the staff bell makes:
 *
 * * only people who work the review queue get one at all;
 * * an order that lands while the dashboard is open is announced without a
 *   refresh, and announced exactly once (no re-toast on the following poll);
 * * orders that were already waiting are a badge, not a pile of toasts.
 */

const authState: { user: CurrentUser | null } = { user: null };

vi.mock("@/components/auth", () => ({
  useAuth: () => ({ user: authState.user, logout: vi.fn() }),
}));

vi.mock("sonner", () => ({
  toast: Object.assign(vi.fn(), {
    success: vi.fn(),
    error: vi.fn(),
    custom: vi.fn(),
  }),
}));

vi.mock("@/lib/notifications", async () => {
  const actual = await vi.importActual<typeof import("@/lib/notifications")>(
    "@/lib/notifications",
  );
  return {
    ...actual,
    fetchNotificationFeed: vi.fn(),
    markNotificationsRead: vi.fn(),
    markAllNotificationsRead: vi.fn(),
  };
});

vi.mock("@/lib/browser-notifications", () => ({
  currentPermission: vi.fn(() => "default"),
  ensureNotificationWorker: vi.fn(() => Promise.resolve(null)),
  requestNotificationPermission: vi.fn(() => Promise.resolve("granted")),
  showDesktopAlert: vi.fn(() => Promise.resolve(true)),
}));

import { toast } from "sonner";

function makeUser(overrides: Partial<CurrentUser>): CurrentUser {
  return {
    id: 1,
    email: "person@example.com",
    first_name: "Test",
    last_name: "Person",
    phone: "",
    role: "client",
    is_shop_admin: false,
    is_approver: false,
    can_review_orders: false,
    email_verified: true,
    marketing_opt_in: false,
    signup_source: "website",
    signup_campaign: "",
    ...overrides,
  };
}

function alert(id: number, overrides: Partial<StaffNotification> = {}): StaffNotification {
  return {
    id,
    kind: "new_order",
    title: "New order from Ana Reyes",
    body: "PSP-0007-ABCD · A4 Document Printing · 20 pages · PHP 350.00",
    payload: {
      order_id: id,
      tracking_id: "PSP-0007-ABCD",
      amount: "350.00",
      href: `/admin/orders/${id}`,
    },
    order: id,
    created_at: new Date(Date.now() - 60_000).toISOString(),
    read_at: null,
    ...overrides,
  };
}

function emptyFeed() {
  return { results: [], unread_count: 0 };
}

beforeEach(() => {
  authState.user = null;
  vi.clearAllMocks();
  // clearAllMocks drops call history but keeps implementations, so the
  // permission returned by a previous test would leak into the next one.
  vi.mocked(currentPermission).mockReturnValue("default");
  vi.mocked(ensureNotificationWorker).mockResolvedValue(null);
  vi.mocked(requestNotificationPermission).mockResolvedValue("granted");
  vi.mocked(showDesktopAlert).mockResolvedValue(true);
  vi.mocked(fetchNotificationFeed).mockResolvedValue(emptyFeed());
  vi.mocked(markNotificationsRead).mockResolvedValue(1);
  vi.mocked(markAllNotificationsRead).mockResolvedValue(1);
});

describe("who gets the bell", () => {
  function renderShell() {
    return render(
      <MemoryRouter>
        <AppShell />
      </MemoryRouter>,
    );
  }

  it("gives admins and approvers an alerts button", () => {
    for (const user of [
      makeUser({ role: "admin", is_shop_admin: true, is_approver: true, can_review_orders: true }),
      makeUser({ role: "approver", is_approver: true, can_review_orders: true }),
    ]) {
      authState.user = user;
      const { unmount } = renderShell();
      expect(
        screen.getByRole("button", { name: /order alerts/i }),
      ).toBeInTheDocument();
      // Each iteration needs its own shell, otherwise the second render finds
      // the first bell still mounted and the query is no longer unique.
      unmount();
    }
  });

  it("stays out of the way for customers and signed-out visitors", () => {
    authState.user = makeUser({});
    const { unmount } = render(
      <MemoryRouter>
        <AppShell />
      </MemoryRouter>,
    );
    expect(screen.queryByRole("button", { name: /order alerts/i })).not.toBeInTheDocument();
    unmount();

    authState.user = null;
    render(
      <MemoryRouter>
        <AppShell />
      </MemoryRouter>,
    );
    expect(screen.queryByRole("button", { name: /order alerts/i })).not.toBeInTheDocument();
  });
});

describe("the bell badge", () => {
  it("counts what is waiting without announcing it", async () => {
    vi.mocked(fetchNotificationFeed).mockResolvedValue({
      results: [alert(1), alert(2)],
      unread_count: 2,
    });
    render(
      <MemoryRouter>
        <NotificationBell />
      </MemoryRouter>,
    );

    const trigger = await screen.findByRole("button", { name: "Order alerts, 2 unread" });
    expect(within(trigger).getByText("2")).toBeInTheDocument();
    // Orders found on first sight are history: the badge carries them, not toasts.
    expect(toast).not.toHaveBeenCalled();
  });

  it("says there is nothing unread when the queue is quiet", async () => {
    render(
      <MemoryRouter>
        <NotificationBell />
      </MemoryRouter>,
    );
    expect(
      await screen.findByRole("button", { name: "Order alerts, none unread" }),
    ).toBeInTheDocument();
  });
});

describe("announcing a new order", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  async function settle() {
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
  }

  it("toasts an order that arrives after the feed was first read", async () => {
    const polls = [
      emptyFeed(),
      { results: [alert(9)], unread_count: 1 },
      { results: [alert(9)], unread_count: 1 },
    ];
    vi.mocked(fetchNotificationFeed).mockImplementation(async () => polls.shift() ?? {
      results: [alert(9)],
      unread_count: 1,
    });

    render(
      <MemoryRouter>
        <NotificationBell />
      </MemoryRouter>,
    );
    await settle();
    expect(toast).not.toHaveBeenCalled();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(NOTIFICATION_POLL_MS);
    });
    expect(toast).toHaveBeenCalledTimes(1);
    expect(vi.mocked(toast).mock.calls[0][0]).toBe("New order from Ana Reyes");
    expect(vi.mocked(toast).mock.calls[0][1]).toMatchObject({
      description: expect.stringContaining("PSP-0007-ABCD"),
    });

    // The same alert is still unread on the next poll: it must not repeat.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(NOTIFICATION_POLL_MS);
    });
    expect(toast).toHaveBeenCalledTimes(1);
  });

  it("raises a desktop notification once permission was granted", async () => {
    vi.mocked(currentPermission).mockReturnValue("granted");
    const polls = [emptyFeed(), { results: [alert(9)], unread_count: 1 }];
    vi.mocked(fetchNotificationFeed).mockImplementation(
      async () => polls.shift() ?? emptyFeed(),
    );

    render(
      <MemoryRouter>
        <NotificationBell />
      </MemoryRouter>,
    );
    await settle();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(NOTIFICATION_POLL_MS);
    });

    expect(showDesktopAlert).toHaveBeenCalledWith(
      "New order from Ana Reyes",
      expect.objectContaining({ tag: "printservice-order-9" }),
    );
  });

  it("stays quiet when the browser has not been permitted", async () => {
    const polls = [emptyFeed(), { results: [alert(9)], unread_count: 1 }];
    vi.mocked(fetchNotificationFeed).mockImplementation(
      async () => polls.shift() ?? emptyFeed(),
    );

    render(
      <MemoryRouter>
        <NotificationBell />
      </MemoryRouter>,
    );
    await settle();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(NOTIFICATION_POLL_MS);
    });

    expect(toast).toHaveBeenCalledTimes(1);
    expect(showDesktopAlert).not.toHaveBeenCalled();
  });
});

describe("the alert panel", () => {
  it("lists the alerts and clears the badge on mark all read", async () => {
    vi.mocked(fetchNotificationFeed).mockResolvedValue({
      results: [alert(11)],
      unread_count: 1,
    });
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <NotificationBell />
      </MemoryRouter>,
    );

    const trigger = await screen.findByRole("button", {
      name: "Order alerts, 1 unread",
    });
    await user.click(trigger);
    expect(
      await screen.findByText("New order from Ana Reyes"),
    ).toBeInTheDocument();
    expect(screen.getByText(/PSP-0007-ABCD/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /mark all read/i }));
    await waitFor(() => expect(markAllNotificationsRead).toHaveBeenCalledTimes(1));
    // An open menu hides its own trigger from the accessibility tree, so the
    // badge is read off the element we already have rather than re-queried.
    await waitFor(() =>
      expect(trigger).toHaveAttribute("aria-label", "Order alerts, none unread"),
    );
    expect(within(trigger).queryByText("1")).not.toBeInTheDocument();
  });

  it("acknowledges the order it opens", async () => {
    vi.mocked(fetchNotificationFeed).mockResolvedValue({
      results: [alert(11)],
      unread_count: 1,
    });
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <NotificationBell />
      </MemoryRouter>,
    );

    const trigger = await screen.findByRole("button", {
      name: "Order alerts, 1 unread",
    });
    await user.click(trigger);
    await user.click(await screen.findByText("New order from Ana Reyes"));
    await waitFor(() => expect(markNotificationsRead).toHaveBeenCalledWith([11]));
  });

  it("explains that desktop alerts are blocked instead of failing silently", async () => {
    vi.mocked(currentPermission).mockReturnValue("denied");
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <NotificationBell />
      </MemoryRouter>,
    );

    await user.click(
      await screen.findByRole("button", { name: "Order alerts, none unread" }),
    );
    expect(
      await screen.findByText(/blocked in your browser settings/i),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /enable desktop alerts/i }),
    ).not.toBeInTheDocument();
  });

  it("asks for permission from the panel", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <NotificationBell />
      </MemoryRouter>,
    );

    const trigger = await screen.findByRole("button", {
      name: "Order alerts, none unread",
    });
    await user.click(trigger);
    await user.click(
      await screen.findByRole("button", { name: /enable desktop alerts/i }),
    );
    // The worker must be registered inside the click, which is what Safari
    // requires before showNotification() will do anything in a hidden tab.
    await waitFor(() => expect(ensureNotificationWorker).toHaveBeenCalledTimes(1));
    expect(requestNotificationPermission).toHaveBeenCalledTimes(1);
    expect(
      await screen.findByText(/desktop alerts are on for this browser/i),
    ).toBeInTheDocument();
  });
});

describe("alert ages", () => {
  const now = new Date("2026-12-05T10:00:00Z").getTime();

  it("keeps recent alerts human-sized and older ones dated", () => {
    expect(formatAlertAge(new Date(now - 5_000).toISOString(), now)).toBe("just now");
    expect(formatAlertAge(new Date(now - 4 * 60_000).toISOString(), now)).toBe("4m ago");
    expect(formatAlertAge(new Date(now - 3 * 3_600_000).toISOString(), now)).toBe("3h ago");
    expect(formatAlertAge("not-a-date", now)).toBe("");
  });
});
