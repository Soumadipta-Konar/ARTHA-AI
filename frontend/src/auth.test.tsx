import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as apiClient from "./api/client";
import { AppContent } from "./App";

vi.mock("./api/client", () => {
  const apiClient = {
    defaults: { headers: { common: {} as Record<string, string> } },
    interceptors: {
      response: { use: vi.fn(() => 1), eject: vi.fn() },
    },
    post: vi.fn(),
    get: vi.fn(),
  };
  return {
    apiClient,
    fetchHealth: vi.fn(),
    fetchHealthDetails: vi.fn(),
    fetchCurrentAccount: vi.fn(),
    googleSignIn: vi.fn(),
    fetchProducts: vi.fn(),
    fetchProduct: vi.fn(),
    fetchSessions: vi.fn(),
    startNegotiation: vi.fn(),
    submitOffer: vi.fn(),
    fetchSession: vi.fn(),
    fetchSessionHistory: vi.fn(),
    fetchSessionTrace: vi.fn(),
    fetchPlatformAnalytics: vi.fn(() => Promise.resolve({
      total_sessions: 0,
      completed_sessions: 0,
      accepted_sessions: 0,
      failed_sessions: 0,
      active_sessions: 0,
      transaction_success_rate: 0,
      avg_discount_pct: 0,
      avg_final_price: null,
      avg_rounds: 0,
      strategy_breakdown: [],
    })),
    fetchSessionAnalytics: vi.fn(),
    fetchGraphHealth: vi.fn(),
    fetchGraphSubgraph: vi.fn(),
    fetchObservatoryTopology: vi.fn(),
    runStrategyLab: vi.fn(),
  };
});

describe("Role-Based Access Guards & Google Sign-In UI", () => {
  beforeEach(() => {
    window.localStorage.clear();
    delete apiClient.apiClient.defaults.headers.common.Authorization;
    vi.resetAllMocks();
    vi.mocked(apiClient.fetchHealth).mockResolvedValue({
      status: "ok",
      app_name: "ARTHA AI",
      database_connected: true,
      products_count: 6,
    });
    vi.mocked(apiClient.fetchHealthDetails).mockResolvedValue({
      status: "ok",
      app_name: "ARTHA AI",
      database_connected: true,
      products_count: 6,
      database_dialect: "sqlite",
      rag_chunks_count: 12,
      rl_policy_trained: true,
      active_llm_providers: [],
      graph_backend: "local_snapshot",
    });
    vi.mocked(apiClient.fetchProducts).mockResolvedValue([]);
    vi.mocked(apiClient.fetchSessions).mockResolvedValue([]);
    vi.mocked(apiClient.fetchPlatformAnalytics).mockResolvedValue({
      total_sessions: 0,
      accepted_sessions: 0,
      failed_sessions: 0,
      active_sessions: 0,
      transaction_success_rate: 0,
      total_realized_profit: 0,
      avg_selling_price: 0,
      avg_rounds: 0,
      strategy_breakdown: [],
      rl_training_runs: [],
    });
  });

  it("shows 403 Access Denied when a signed-in buyer navigates to protected developer routes", async () => {
    vi.mocked(apiClient.apiClient.post).mockResolvedValue({
      data: {
        token: "buyer-token",
        id: "u1",
        username: "alice",
        role: "buyer",
        auth_provider: "password",
      },
    } as any);

    render(
      <MemoryRouter initialEntries={["/developer/observatory"]}>
        <AppContent />
      </MemoryRouter>
    );

    // Redirected to login initially
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Username"), { target: { value: "alice" } });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "a-very-long-test-password-123" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => {
      expect(screen.getByText("403 · Access Denied")).toBeInTheDocument();
      expect(screen.getByText("Restricted Workspace")).toBeInTheDocument();
    });
    expect(screen.queryByRole("link", { name: "Analytics" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Developer" })).not.toBeInTheDocument();
  });

  it("grants developer workspace navigation and allows UI-only Buyer View toggle", async () => {
    vi.mocked(apiClient.apiClient.post).mockResolvedValue({
      data: {
        token: "dev-token",
        id: "u2",
        username: "g_1234567890abcdef",
        role: "developer",
        auth_provider: "google",
        email: "dev@example.com",
        email_verified: true,
        display_name: "Lead Dev",
      },
    } as any);

    render(
      <MemoryRouter initialEntries={["/login"]}>
        <AppContent />
      </MemoryRouter>
    );

    fireEvent.change(screen.getByLabelText("Username"), { target: { value: "leaddev" } });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "a-very-long-test-password-123" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Developer Console" })).toBeInTheDocument();
    });

    // Switch to Buyer Preview (UI-only)
    fireEvent.click(screen.getByRole("button", { name: "Buyer Preview" }));
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: "Analytics" })).not.toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Developer Console" })).toBeInTheDocument();
    });
  });

  it("renders separate Sign in and Create account buttons and opens register mode via query param", () => {
    vi.stubEnv("VITE_GOOGLE_CLIENT_ID", "");
    try {
      render(
        <MemoryRouter initialEntries={["/login?mode=register"]}>
          <AppContent />
        </MemoryRouter>
      );
      expect(screen.getByRole("link", { name: "Sign in" })).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Create account" })).toBeInTheDocument();
      expect(screen.getByRole("heading", { name: "Create buyer account" })).toBeInTheDocument();
      expect(
        screen.getByText(/Google Sign-In is not configured in this environment/i)
      ).toBeInTheDocument();
    } finally {
      vi.unstubAllEnvs();
    }
  });

  it("restores persisted session via /auth/me across reloads and clears storage on logout", async () => {
    const futureExp = Math.floor(Date.now() / 1000) + 3600;
    window.localStorage.setItem(
      "artha_auth_session_v1",
      JSON.stringify({ token: "cached-google-token", expiresAt: futureExp })
    );
    vi.mocked(apiClient.fetchCurrentAccount).mockResolvedValue({
      id: "u3",
      username: "g_cached",
      role: "developer",
      auth_provider: "google",
      email: "dev@example.com",
      email_verified: true,
      display_name: "Cached Dev",
      session_expires_at: futureExp,
    });
    vi.mocked(apiClient.apiClient.post).mockResolvedValue({ status: 204 } as any);

    render(
      <MemoryRouter initialEntries={["/developer"]}>
        <AppContent />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Developer Console" })).toBeInTheDocument();
    });
    expect(apiClient.fetchCurrentAccount).toHaveBeenCalledTimes(1);
    expect(apiClient.apiClient.defaults.headers.common.Authorization).toBe(
      "Bearer cached-google-token"
    );

    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    await waitFor(() => {
      expect(window.localStorage.getItem("artha_auth_session_v1")).toBeNull();
      expect(apiClient.apiClient.defaults.headers.common.Authorization).toBeUndefined();
    });
  });
});
