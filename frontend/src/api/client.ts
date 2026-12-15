import axios from "axios";
import type {
  HealthStatus,
  NegotiationAnalytics,
  NegotiationHistory,
  NegotiationSession,
  PlatformAnalytics,
  Product,
  StrategyType,
  TurnOfferResponse,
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

export async function fetchProducts(): Promise<Product[]> {
  const { data } = await apiClient.get<Product[]>("/products");
  return data;
}

export async function fetchProduct(productId: string): Promise<Product> {
  const { data } = await apiClient.get<Product>(`/products/${productId}`);
  return data;
}

export async function startNegotiation(
  productId: string,
  strategy: StrategyType = "hybrid"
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
