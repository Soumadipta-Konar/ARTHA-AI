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
import App from "./App";

vi.mock("./api/client");

const mockHealth = {
  status: "ok",
  app_name: "ARTHA AI",
  database_dialect: "postgresql",
  database_connected: true,
  products_count: 6,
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

describe("ARTHA AI Frontend Pages", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(apiClient.fetchHealth).mockResolvedValue(mockHealth);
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
      active_strategy: "agentic",
      guardrail_verified: true,
      was_overridden: false,
      response_source: "llm",
      fallback_used: false,
      rag_chunks_count: 1,
      graph_backend: "local_snapshot",
      graph_facts: [],
      retrieved_doc_refs: [],
      offer_timeline: [],
    });
  });

  it("renders ARTHA AI Home overview with live system readiness", async () => {
    render(<App />);
    expect(screen.getByText("ARTHA AI")).toBeInTheDocument();
    expect(
      screen.getByText("Every Offer Is a Move. Every Deal Is a Strategy.")
    ).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("27")).toBeInTheDocument();
      expect(screen.getByText("Trained")).toBeInTheDocument();
    });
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

  it("renders 3-column Negotiation Arena with chat, offer timeline, and inspector", async () => {
    vi.mocked(apiClient.fetchSession).mockResolvedValue({
      session_id: "22222222-2222-2222-2222-222222222222",
      product_id: mockProducts[0].id,
      product_sku: "CYB-NEURO-X9",
      product_name: mockProducts[0].name,
      status: "ACTIVE",
      active_strategy: "hybrid",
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
      expect(screen.getByText("Public Verification Inspector")).toBeInTheDocument();
    });
  });

  it("renders Post-Negotiation Debrief with RAG evidence", async () => {
    vi.mocked(apiClient.fetchSessionAnalytics).mockResolvedValue({
      session_id: "22222222-2222-2222-2222-222222222222",
      product_name: mockProducts[0].name,
      product_sku: "CYB-NEURO-X9",
      status: "ACCEPTED",
      active_strategy: "agentic",
      current_round: 2,
      max_rounds: 8,
      initial_asking_price: 4830,
      final_or_current_price: 4400,
      agreed_price: 4400,
      est_buyer_wtp: 4550,
      est_buyer_desperation: 0.55,
      price_progression: [],
      last_decision_trace: {
        validated_action: "ACCEPT",
        rationale: "Accepted above Nash bargaining price.",
        game_theory: { nash_price: 4250, bargaining_power: 0.62, failure_probability: 0.12 },
        rl_inference: { policy_trained: true, rl_used: true, state_key: "2|2|1|1|1|1|0|1" },
      },
      retrieved_documents: [
        {
          doc_key: "product_faq.md",
          title: "Product FAQ",
          section: "NeuroLink X9",
          excerpt: "Delivers 4.8 Tbps at 0.4 ms latency.",
          rrf_score: 0.0328,
        },
      ],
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
      expect(screen.getByText("Negotiation Completed — Deal Closed")).toBeInTheDocument();
      expect(screen.getByText("Accepted above Nash bargaining price.")).toBeInTheDocument();
      expect(screen.getByText(/Delivers 4.8 Tbps/)).toBeInTheDocument();
    });
  });

  it("submits offer with idempotency key and renders explicit offline fallback badge", async () => {
    vi.mocked(apiClient.fetchSession).mockResolvedValue({
      session_id: "22222222-2222-2222-2222-222222222222",
      product_id: mockProducts[0].id,
      product_sku: "CYB-NEURO-X9",
      product_name: mockProducts[0].name,
      status: "ACTIVE",
      active_strategy: "hybrid",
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
      rationale: "Measured concession.",
      retrieved_doc_refs: [],
      response_source: "deterministic_fallback",
      fallback_used: true,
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
      expect(screen.getByText("Offline Fallback")).toBeInTheDocument();
    });
  });
});

it("formats lakhs, crores and paise in Indian rupees", () => {
  expect(formatCurrency(12345678.5)).toBe("₹1,23,45,678.50");
  expect(formatCompactCurrency(123456)).toBe("₹1,23,456");
  expect(formatCurrency(-123456)).toBe("-₹1,23,456.00");
});
