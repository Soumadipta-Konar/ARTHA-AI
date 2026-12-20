import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as apiClient from "./api/client";
import { RoleProvider } from "./context/RoleContext";
import { MarketplacePage } from "./pages/MarketplacePage";
import { NegotiationPage } from "./pages/NegotiationPage";
import { ResultsPage } from "./pages/ResultsPage";
import { formatCompactCurrency, formatCurrency } from "./components/ui";
import App, { AppContent } from "./App";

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
    fetchSessionAnalytics: vi.fn(),
    fetchPlatformAnalytics: vi.fn(),
    fetchGraphHealth: vi.fn(),
    fetchGraphSubgraph: vi.fn(),
    fetchObservatoryTopology: vi.fn(),
    runStrategyLab: vi.fn(),
  };
});

const mockHealth = {
  status: "ok",
  app_name: "ARTHA AI",
  database_connected: true,
  products_count: 6,
};

const mockDevHealth = {
  ...mockHealth,
  database_dialect: "sqlite",
  rag_chunks_count: 27,
  rl_policy_trained: true,
  gemini_configured: false,
  active_llm_providers: ["groq"],
  neo4j_connected: false,
  graph_backend: "local_snapshot",
};

const mockProducts = [
  {
    id: "11111111-1111-1111-1111-111111111111",
    sku: "CYB-NEURO-X9",
    name: "Kuroshio NeuroLink X9 Cortex Bridge",
    category: "Neuralware",
    specifications: { bandwidth_tbps: 4.8 },
    base_market_price: 4200,
    list_asking_price: 4830,
    description: "Sub-millisecond neural interface bridge.",
    stock_tier: "IN_STOCK",
    demand_index: 0.78,
    competition_index: 0.4,
  },
];

describe("ARTHA AI Frontend Pages & Auth Separation", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(apiClient.fetchHealth).mockResolvedValue(mockHealth);
    vi.mocked(apiClient.fetchHealthDetails).mockResolvedValue(mockDevHealth);
    vi.mocked(apiClient.fetchProducts).mockResolvedValue(mockProducts);
    vi.mocked(apiClient.fetchProduct).mockResolvedValue(mockProducts[0]);
    vi.mocked(apiClient.fetchPlatformAnalytics).mockResolvedValue({
      total_sessions: 3,
      accepted_sessions: 2,
      failed_sessions: 1,
      active_sessions: 0,
      transaction_success_rate: 0.67,
      total_realized_profit: 1200,
      avg_selling_price: 4450,
      avg_rounds: 3.5,
      strategy_breakdown: [],
      rl_training_runs: [],
    });
    vi.mocked(apiClient.fetchSessions).mockResolvedValue([]);
    vi.mocked(apiClient.fetchSessionTrace).mockResolvedValue({
      session_id: "22222222-2222-2222-2222-222222222222",
      role: "buyer",
      status: "ACTIVE",
      active_strategy: "standard",
      guardrail_verified: true,
      rag_chunks_count: 1,
      retrieved_doc_refs: [],
      offer_timeline: [],
    });
  });

  it("renders buyer-safe Home overview without exposing internal architecture or developer links", async () => {
    render(<App />);
    expect(screen.getByText("ARTHA AI")).toBeInTheDocument();
    expect(
      screen.getByText("Every Offer Is a Move. Every Deal Is a Strategy.")
    ).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getAllByText("6").length).toBeGreaterThanOrEqual(1);
    });
    expect(screen.queryByText("RL Policy")).not.toBeInTheDocument();
    expect(screen.queryByText("Observatory")).not.toBeInTheDocument();
    expect(screen.queryByText("Strategy Lab")).not.toBeInTheDocument();
    expect(screen.queryByText("Analytics")).not.toBeInTheDocument();
  });

  it("renders Marketplace product cards and comparison drawer", async () => {
    render(
      <MemoryRouter initialEntries={["/marketplace"]}>
        <MarketplacePage />
      </MemoryRouter>
    );
    await waitFor(() => {
      expect(screen.getByText("Kuroshio NeuroLink X9 Cortex Bridge")).toBeInTheDocument();
      expect(screen.getByText("₹4,830")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: "Compare" }));
    expect(screen.getByText("Side-by-Side Comparison (1/3)")).toBeInTheDocument();
  });

  it("renders buyer Negotiation Arena with Public Product Evidence and no developer trace tabs", async () => {
    vi.mocked(apiClient.fetchSession).mockResolvedValue({
      session_id: "22222222-2222-2222-2222-222222222222",
      product_id: mockProducts[0].id,
      product_sku: "CYB-NEURO-X9",
      product_name: mockProducts[0].name,
      status: "ACTIVE",
      active_strategy: "standard",
      current_round: 1,
      max_rounds: 8,
      initial_asking_price: 4830,
      current_seller_price: 4690,
      current_buyer_offer: 3900,
      agreed_price: null,
      owned: true,
      created_at: "2026-12-14T10:00:00Z",
      updated_at: "2026-12-14T10:01:00Z",
    });
    vi.mocked(apiClient.fetchSessionHistory).mockResolvedValue({
      session_id: "22222222-2222-2222-2222-222222222222",
      status: "ACTIVE",
      offers: [],
      messages: [
        {
          round_number: 0,
          sender: "seller",
          content: "Asking price is ₹4,830.00.",
          retrieved_doc_refs: [],
          created_at: "2026-12-14T10:00:00Z",
        },
      ],
    });

    render(
      <RoleProvider>
        <MemoryRouter initialEntries={["/negotiate/22222222-2222-2222-2222-222222222222"]}>
          <Routes>
            <Route path="/negotiate/:sessionId" element={<NegotiationPage />} />
          </Routes>
        </MemoryRouter>
      </RoleProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Asking price is ₹4,830.00.")).toBeInTheDocument();
      expect(screen.getByText("Round 1 / 8")).toBeInTheDocument();
      expect(screen.getByText("Public Product Evidence")).toBeInTheDocument();
    });
    expect(screen.queryByText("Developer Trace Inspector")).not.toBeInTheDocument();
    expect(screen.queryByText("Agent Trace")).not.toBeInTheDocument();
  });

  it("renders buyer-safe transaction outcome without calling developer analytics", async () => {
    vi.mocked(apiClient.fetchSession).mockResolvedValue({
      session_id: "22222222-2222-2222-2222-222222222222",
      product_id: mockProducts[0].id,
      product_sku: "CYB-NEURO-X9",
      product_name: mockProducts[0].name,
      status: "ACCEPTED",
      active_strategy: "standard",
      current_round: 2,
      max_rounds: 8,
      initial_asking_price: 4830,
      current_seller_price: 4400,
      current_buyer_offer: 4400,
      agreed_price: 4400,
      owned: true,
      created_at: "2026-12-14T10:00:00Z",
      updated_at: "2026-12-14T10:02:00Z",
    });
    vi.mocked(apiClient.fetchSessionHistory).mockResolvedValue({
      session_id: "22222222-2222-2222-2222-222222222222",
      status: "ACCEPTED",
      offers: [],
      messages: [],
    });
    vi.mocked(apiClient.fetchSessionTrace).mockResolvedValue({
      session_id: "22222222-2222-2222-2222-222222222222",
      role: "buyer",
      status: "ACCEPTED",
      active_strategy: "standard",
      guardrail_verified: true,
      retrieved_doc_refs: [
        {
          title: "Product FAQ",
          section: "NeuroLink X9",
          excerpt: "Delivers 4.8 Tbps at 0.4 ms latency.",
        },
      ],
      offer_timeline: [],
    });

    render(
      <RoleProvider>
        <MemoryRouter initialEntries={["/results/22222222-2222-2222-2222-222222222222"]}>
          <Routes>
            <Route path="/results/:sessionId" element={<ResultsPage />} />
          </Routes>
        </MemoryRouter>
      </RoleProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Transaction Outcome — Deal Closed")).toBeInTheDocument();
      expect(screen.getByText(/Delivers 4.8 Tbps/)).toBeInTheDocument();
    });
    expect(apiClient.fetchSessionAnalytics).not.toHaveBeenCalled();
  });

  it("redirects unauthenticated visitors from protected developer and legacy routes to login", async () => {
    for (const path of ["/developer", "/developer/observatory", "/graph", "/observatory", "/strategy-lab", "/analytics"]) {
      const { unmount } = render(
        <MemoryRouter initialEntries={[path]}>
          <AppContent />
        </MemoryRouter>
      );
      await waitFor(() => {
        expect(screen.getByRole("heading", { name: "Sign in" })).toBeInTheDocument();
      });
      unmount();
    }
  });

  it("submits offer with idempotency key from Negotiation Arena", async () => {
    vi.mocked(apiClient.fetchSession).mockResolvedValue({
      session_id: "22222222-2222-2222-2222-222222222222",
      product_id: mockProducts[0].id,
      product_sku: "CYB-NEURO-X9",
      product_name: mockProducts[0].name,
      status: "ACTIVE",
      active_strategy: "standard",
      current_round: 0,
      max_rounds: 8,
      initial_asking_price: 4830,
      current_seller_price: 4830,
      current_buyer_offer: null,
      agreed_price: null,
      owned: true,
      created_at: "2026-12-14T10:00:00Z",
      updated_at: "2026-12-14T10:00:00Z",
    });
    vi.mocked(apiClient.fetchSessionHistory).mockResolvedValue({
      session_id: "22222222-2222-2222-2222-222222222222",
      status: "ACTIVE",
      offers: [],
      messages: [],
    });
    vi.mocked(apiClient.submitOffer).mockResolvedValue({
      session_id: "22222222-2222-2222-2222-222222222222",
      round_number: 1,
      status: "ACTIVE",
      buyer_offer: 4100,
      seller_action: "COUNTER_HIGH",
      seller_price: 4690,
      agreed_price: null,
      seller_message: "Counteroffer: ₹4,690.00.",
      rationale: "Seller responded with a counteroffer based on current listing terms.",
      retrieved_doc_refs: [],
      response_source: "assistant",
      fallback_used: false,
    });

    render(
      <RoleProvider>
        <MemoryRouter initialEntries={["/negotiate/22222222-2222-2222-2222-222222222222"]}>
          <Routes>
            <Route path="/negotiate/:sessionId" element={<NegotiationPage />} />
          </Routes>
        </MemoryRouter>
      </RoleProvider>
    );

    const msgInput = await screen.findByLabelText("Buyer message");
    const offerInput = screen.getByLabelText("Numerical offer in INR");
    fireEvent.click(screen.getByRole("button", { name: /Counter -8%/ }));
    expect(offerInput).toHaveValue(4443.6);
    expect(msgInput).toHaveValue("Could we close today at ₹4,443.60?");
    fireEvent.change(offerInput, { target: { value: "4100" } });
    fireEvent.change(msgInput, { target: { value: "Can you do ₹4100?" } });
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));

    await waitFor(() => {
      expect(apiClient.submitOffer).toHaveBeenCalledWith(
        "22222222-2222-2222-2222-222222222222",
        "Can you do ₹4100?",
        4100,
        expect.stringMatching(/^turn-1-/)
      );
    });
    expect(screen.queryByText("Offline Fallback")).not.toBeInTheDocument();
  });
});

it("formats lakhs, crores and paise in Indian rupees", () => {
  expect(formatCurrency(12345678.5)).toBe("₹1,23,45,678.50");
  expect(formatCompactCurrency(123456)).toBe("₹1,23,456");
  expect(formatCurrency(-123456)).toBe("-₹1,23,456.00");
});
