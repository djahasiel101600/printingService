import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AppShell from "@/components/AppShell";
import type { CurrentUser } from "@/lib/types";

/**
 * Locks in WHICH links each role sees. The navigation is restructured during
 * the app-shell work (data-driven + mobile drawer); these assertions must keep
 * passing so the refactor cannot leak admin-only pages to customers.
 */

const authState: { user: CurrentUser | null } = { user: null };

vi.mock("@/components/auth", () => ({
  useAuth: () => ({ user: authState.user, logout: vi.fn() }),
}));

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

function renderShell() {
  return render(
    <MemoryRouter>
      <AppShell />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  authState.user = null;
});

describe("AppShell navigation by role", () => {
  it("shows only customer links to a signed-out visitor", () => {
    renderShell();

    expect(screen.getByRole("link", { name: /new order/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /track order/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /catalogue/i })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /my orders/i })).not.toBeInTheDocument();

    expect(screen.queryByRole("link", { name: /^admin$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /pricing/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /staff/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /customers/i })).not.toBeInTheDocument();
  });

  it("hides staff links from a plain customer account", () => {
    authState.user = makeUser({});
    renderShell();

    expect(screen.getByRole("link", { name: /new order/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /catalogue/i })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^admin$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /pricing/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /staff/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /customers/i })).not.toBeInTheDocument();
  });

  it("gives an approver the review queue but not pricing or staff management", () => {
    authState.user = makeUser({
      role: "approver",
      is_approver: true,
      can_review_orders: true,
    });
    renderShell();

    expect(screen.getByRole("link", { name: /review queue/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /catalogue/i })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /pricing/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^staff$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /customers/i })).not.toBeInTheDocument();
  });

  it("gives a shop admin every staff destination", async () => {
    const user = userEvent.setup();
    authState.user = makeUser({
      role: "admin",
      is_shop_admin: true,
      is_approver: true,
      can_review_orders: true,
    });
    renderShell();

    await user.click(screen.getByRole("button", { name: /staff tools/i }));

    expect(screen.getByRole("menuitem", { name: /review queue/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /pricing/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /catalogue/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /promotions/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /^staff$/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /customers/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /api settings/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /create order for customer/i })).toBeInTheDocument();
  });

  it("offers sign-in when logged out", () => {
    renderShell();
    expect(screen.getByRole("link", { name: /log in/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /sign up/i })).toBeInTheDocument();
  });

  it("shows the signed-in account in a user menu instead of a bare logout button", () => {
    authState.user = makeUser({ first_name: "Ada" });
    renderShell();

    // The header no longer renders a lonely "Log out" button; the account and
    // its actions live behind one trigger so the bar stays readable on mobile.
    expect(screen.getByRole("button", { name: /ada/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^log out$/i })).not.toBeInTheDocument();
  });

  it("labels the main navigation landmark for screen readers", () => {
    renderShell();
    expect(screen.getByRole("navigation", { name: /main/i })).toBeInTheDocument();
  });
});

/**
 * The mobile drawer is the whole point of the shell work: before it existed,
 * every staff link was unreachable below the md breakpoint.
 */
describe("AppShell mobile navigation", () => {
  beforeEach(() => {
    authState.user = makeUser({ is_shop_admin: true, is_approver: true, can_review_orders: true });
  });

  it("keeps the drawer closed until the menu button is pressed", () => {
    renderShell();

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /open navigation menu/i })).toBeInTheDocument();
  });

  it("opens the drawer and exposes the same links on small screens", async () => {
    const user = userEvent.setup();
    renderShell();

    await user.click(screen.getByRole("button", { name: /open navigation menu/i }));

    const drawer = await screen.findByRole("dialog");
    expect(drawer).toBeInTheDocument();
    // Shop admins use the staff creation flow rather than the customer-only
    // New order destination.
    expect(within(drawer).getByRole("link", { name: /create order for customer/i })).toBeInTheDocument();
    expect(within(drawer).getByRole("link", { name: /review queue/i })).toBeInTheDocument();
    expect(within(drawer).getByRole("link", { name: /pricing/i })).toBeInTheDocument();
    expect(within(drawer).getAllByRole("link", { name: /catalogue/i })).toHaveLength(2);
    expect(within(drawer).getByRole("link", { name: /promotions/i })).toBeInTheDocument();
    expect(within(drawer).getByRole("link", { name: /customers/i })).toBeInTheDocument();
  });

  it("closes the drawer on Escape", async () => {
    const user = userEvent.setup();
    renderShell();

    await user.click(screen.getByRole("button", { name: /open navigation menu/i }));
    await screen.findByRole("dialog");

    await user.keyboard("{Escape}");

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });
});

/**
 * The header band is the one surface visitors see on every page, and the shop's
 * artwork is navy ink on a transparent ground: unsurfaced, it vanishes into the
 * blue. The logo must reach that band on a plate.
 */
describe("AppShell branding", () => {
  it("shows the shop's logo in the header, plated against the blue band", () => {
    renderShell();

    // The written wordmark is split across two spans, so the name it computes
    // is "Print Easy" rather than the single word a reader sees.
    const brand = screen.getByRole("link", { name: /print\s*easy/i });
    const logo = brand.querySelector("img");
    expect(logo).toHaveAttribute("src", "/brand/logo-mark.png");
    expect(logo?.parentElement).toHaveClass("bg-white");
    // The written wordmark carries the name, so the artwork stays decorative.
    expect(logo).toHaveAttribute("alt", "");
  });
});