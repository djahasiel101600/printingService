import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { CurrentUser } from "@/lib/types";

const mocks = vi.hoisted(() => ({
  token: null as string | null,
  get: vi.fn(),
  post: vi.fn(),
  ensureCsrfToken: vi.fn(),
  refreshAccessToken: vi.fn(),
  exchangeLegacySession: vi.fn(),
  takeLegacyToken: vi.fn(),
  setToken: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  SESSION_EXPIRED_EVENT: "printservice:session-expired",
  api: { get: mocks.get, post: mocks.post },
  getToken: () => mocks.token,
  setToken: (token: string | null) => {
    mocks.token = token;
    mocks.setToken(token);
  },
  ensureCsrfToken: mocks.ensureCsrfToken,
  refreshAccessToken: mocks.refreshAccessToken,
  exchangeLegacySession: mocks.exchangeLegacySession,
  takeLegacyToken: mocks.takeLegacyToken,
}));

import { AuthProvider, useAuth } from "@/components/auth";

const user: CurrentUser = {
  id: 1,
  email: "ada@example.com",
  first_name: "Ada",
  last_name: "Lovelace",
  phone: "",
  role: "client",
  is_shop_admin: false,
  is_approver: false,
  can_review_orders: false,
  email_verified: true,
  marketing_opt_in: false,
  signup_source: "website",
  signup_campaign: "",
};

function Probe() {
  const { user: current, login, logout, setupAdmin } = useAuth();
  return (
    <div>
      <span data-testid="current-user">{current?.email ?? "signed-out"}</span>
      <button onClick={() => void login("ada@example.com", "strongpass123")}>Login</button>
      <button onClick={() => void logout()}>Logout</button>
      <button onClick={() => void setupAdmin({
        email: "owner@example.com",
        password: "strongpass123",
        first_name: "Owner",
        last_name: "Test",
      }, "one-time-token")}>Setup</button>
    </div>
  );
}

function renderAuth(children: ReactNode) {
  return render(<AuthProvider>{children}</AuthProvider>);
}

beforeEach(() => {
  mocks.token = null;
  mocks.get.mockReset().mockResolvedValue({ data: user });
  mocks.post.mockReset();
  mocks.ensureCsrfToken.mockReset().mockResolvedValue("csrf-token");
  mocks.refreshAccessToken.mockReset().mockImplementation(async () => {
    mocks.token = "restored-access";
    return "restored-access";
  });
  mocks.exchangeLegacySession.mockReset();
  mocks.takeLegacyToken.mockReset().mockReturnValue(null);
  mocks.setToken.mockClear();
});

describe("AuthProvider cookie sessions", () => {
  it("restores a cookie session before deciding the user is signed out", async () => {
    renderAuth(<Probe />);

    expect(await screen.findByTestId("current-user")).toHaveTextContent(user.email);
    expect(mocks.refreshAccessToken).toHaveBeenCalledTimes(1);
    expect(mocks.get).toHaveBeenCalledWith("/auth/me/");
  });

  it("logs in through the cookie endpoint and keeps only an in-memory token", async () => {
    mocks.post.mockResolvedValue({ data: { access: "browser-access", user } });
    renderAuth(<Probe />);
    await screen.findByTestId("current-user");

    fireEvent.click(screen.getByText("Login"));

    await waitFor(() => expect(mocks.post).toHaveBeenCalledWith(
      "/auth/cookie/", { email: "ada@example.com", password: "strongpass123" },
    ));
    expect(mocks.ensureCsrfToken).toHaveBeenCalled();
    expect(mocks.token).toBe("browser-access");
  });

  it("revokes the cookie server-side before clearing local session state", async () => {
    mocks.post.mockResolvedValue({ data: { detail: "Logged out." } });
    renderAuth(<Probe />);
    await screen.findByTestId("current-user");

    fireEvent.click(screen.getByText("Logout"));

    await waitFor(() => expect(screen.getByTestId("current-user")).toHaveTextContent("signed-out"));
    expect(mocks.post).toHaveBeenCalledWith(
      "/auth/cookie/logout/", {}, { skipAuthRefresh: true },
    );
    expect(mocks.token).toBeNull();
  });

  it("sends the setup token as a header instead of account data", async () => {
    mocks.post.mockResolvedValue({ data: { access: "setup-access", user } });
    renderAuth(<Probe />);
    await screen.findByTestId("current-user");

    fireEvent.click(screen.getByText("Setup"));

    await waitFor(() => expect(mocks.post).toHaveBeenCalledWith(
      "/auth/setup/",
      {
        email: "owner@example.com",
        password: "strongpass123",
        first_name: "Owner",
        last_name: "Test",
      },
      { headers: { "X-Setup-Token": "one-time-token" } },
    ));
    expect(mocks.token).toBe("setup-access");
  });
});
