import axios from "axios";
import type {
  AccountProfile,
  GraphHealthResponse,
  GraphSubgraphResponse,
  HealthStatus,
  NegotiationAnalytics,
  NegotiationHistory,
  NegotiationSession,
  ObservatoryTopologyResponse,
  PlatformAnalytics,
  Product,
  RoleFilteredTraceResponse,
  StrategyLabResponse,
  StrategyType,
  TurnOfferResponse,
  ViewerRole,
} from "../types/api";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "/api";

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
  timeout: 90000,
});

export async function fetchHealth(): Promise<HealthStatus> {
  const { data } = await apiClient.get<HealthStatus>("/health");
  return data;
}

export async function fetchHealthDetails(): Promise<HealthStatus> {
  const { data } = await apiClient.get<HealthStatus>("/health/details");
  return data;
}

export async function fetchCurrentAccount(): Promise<AccountProfile> {
  const { data } = await apiClient.get<AccountProfile>("/auth/me");
  return data;
}

export async function googleSignIn(
  credential: string
): Promise<AccountProfile & { token: string }> {
  const { data } = await apiClient.post<AccountProfile & { token: string }>(
    "/auth/google",
    { credential }
  );
  return data;
}

export async function fetchProducts(): Promise<Product[]> {
  const { data } = await apiClient.get<Product[]>("/products");
  return data;
}

export async function fetchProduct(productId: string): Promise<Product> {
  const { data } = await apiClient.get<Product>(`/products/${productId}`);
  return data;
}

export async function fetchSessions(limit = 25): Promise<NegotiationSession[]> {
  const { data } = await apiClient.get<NegotiationSession[]>(`/negotiations?limit=${limit}`);
  return data;
}

export async function startNegotiation(
  productId: string,
  strategy: StrategyType = "agentic"
): Promise<NegotiationSession> {
  const { data } = await apiClient.post<NegotiationSession>("/negotiations/start", {
    product_id: productId,
    strategy,
  });
  return data;
}

export async function submitOffer(
  sessionId: string,
  message: string,
  offerAmount?: number | null,
  idempotencyKey?: string
): Promise<TurnOfferResponse> {
  const payload: { message: string; offer_amount?: number; idempotency_key?: string } = {
    message,
  };
  if (offerAmount !== undefined && offerAmount !== null && offerAmount > 0) {
    payload.offer_amount = offerAmount;
  }
  if (idempotencyKey) {
    payload.idempotency_key = idempotencyKey;
  }
  const { data } = await apiClient.post<TurnOfferResponse>(
    `/negotiations/${sessionId}/offer`,
    payload,
    idempotencyKey ? { headers: { "Idempotency-Key": idempotencyKey } } : undefined
  );
  return data;
}

export async function fetchSession(sessionId: string): Promise<NegotiationSession> {
  const { data } = await apiClient.get<NegotiationSession>(`/negotiations/${sessionId}`);
  return data;
}

export async function fetchSessionHistory(sessionId: string): Promise<NegotiationHistory> {
  const { data } = await apiClient.get<NegotiationHistory>(`/negotiations/${sessionId}/history`);
  return data;
}

export async function fetchSessionTrace(
  sessionId: string,
  role: ViewerRole = "buyer"
): Promise<RoleFilteredTraceResponse> {
  const { data } = await apiClient.get<RoleFilteredTraceResponse>(
    `/negotiations/${sessionId}/trace?role=${role}`
  );
  return data;
}

export async function fetchSessionAnalytics(sessionId: string): Promise<NegotiationAnalytics> {
  const { data } = await apiClient.get<NegotiationAnalytics>(
    `/negotiations/${sessionId}/analytics`
  );
  return data;
}

export async function fetchPlatformAnalytics(): Promise<PlatformAnalytics> {
  const { data } = await apiClient.get<PlatformAnalytics>("/analytics/summary");
  return data;
}

export async function fetchGraphHealth(): Promise<GraphHealthResponse> {
  const { data } = await apiClient.get<GraphHealthResponse>("/graph/health");
  return data;
}

export async function fetchGraphSubgraph(limit = 100): Promise<GraphSubgraphResponse> {
  const { data } = await apiClient.get<GraphSubgraphResponse>(`/graph/subgraph?limit=${limit}`);
  return data;
}

export async function fetchObservatoryTopology(): Promise<ObservatoryTopologyResponse> {
  const { data } = await apiClient.get<ObservatoryTopologyResponse>("/observatory/topology");
  return data;
}

export async function runStrategyLab(params: {
  strategies: StrategyType[];
  personas: string[];
  episodes_per_seed: number;
  seeds: number[];
  max_rounds: number;
}): Promise<StrategyLabResponse> {
  const { data } = await apiClient.post<StrategyLabResponse>("/strategy-lab/run", params);
  return data;
}
