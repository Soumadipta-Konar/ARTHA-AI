export type StrategyType = "agentic" | "hybrid" | "rl" | "game_theory" | "rule_based" | "fixed_price";

export interface HealthStatus {
  status: string;
  app_name: string;
  database_dialect: string;
  database_connected: boolean;
  products_count: number;
  rag_chunks_count: number;
  rl_policy_trained: boolean;
  gemini_configured: boolean;
  note?: string | null;
}

export interface Product {
  id: string;
  sku: string;
  name: string;
  category: string;
  specifications: Record<string, string | number | boolean>;
  base_market_price: number;
  list_asking_price: number;
  description: string;
  stock_tier: "IN_STOCK" | "LOW_STOCK" | "OUT_OF_STOCK" | string;
  demand_index: number;
  competition_index: number;
}

export interface NegotiationSession {
  session_id: string;
  product_id: string;
  product_sku: string;
  product_name: string;
  status: "ACTIVE" | "ACCEPTED" | "FAILED" | string;
  active_strategy: StrategyType | string;
  current_round: number;
  max_rounds: number;
  initial_asking_price: number;
  current_seller_price: number;
  current_buyer_offer: number | null;
  agreed_price: number | null;
  est_buyer_wtp: number | null;
  est_buyer_desperation: number;
  created_at: string;
  updated_at: string;
}

export interface RetrievedDocRef {
  chunk_id?: string;
  doc_key?: string;
  title?: string;
  section?: string;
  excerpt?: string;
  dense_rank?: number | null;
  dense_score?: number | null;
  sparse_rank?: number | null;
  sparse_score?: number | null;
  rrf_score?: number | null;
  rerank_score?: number | null;
}

export interface TurnOfferResponse {
  session_id: string;
  round_number: number;
  status: string;
  buyer_offer: number | null;
  seller_action: string;
  seller_price: number;
  agreed_price: number | null;
  seller_message: string;
  rationale: string;
  retrieved_doc_refs: RetrievedDocRef[];
  trace_id?: string;
  response_source?: string;
  fallback_used?: boolean;
}

export interface OfferHistoryItem {
  round_number: number;
  actor: string;
  amount: number | null;
  action_taken: string;
  created_at: string;
}

export interface MessageHistoryItem {
  round_number: number;
  sender: string;
  content: string;
  retrieved_doc_refs: RetrievedDocRef[];
  created_at: string;
}

export interface NegotiationHistory {
  session_id: string;
  status: string;
  offers: OfferHistoryItem[];
  messages: MessageHistoryItem[];
}

export interface PriceProgressionPoint {
  round_number: number;
  buyer_offer: number | null;
  seller_price: number | null;
  seller_action: string | null;
  nash_price: number | null;
}

export interface NegotiationAnalytics {
  session_id: string;
  product_name: string;
  product_sku: string;
  status: string;
  active_strategy: string;
  current_round: number;
  max_rounds: number;
  initial_asking_price: number;
  final_or_current_price: number;
  agreed_price: number | null;
  est_buyer_wtp: number | null;
  est_buyer_desperation: number;
  price_progression: PriceProgressionPoint[];
  last_decision_trace: Record<string, any>;
  strategic_memory?: Record<string, any>;
  retrieved_documents: RetrievedDocRef[];
}

export interface StrategyComparisonMetric {
  strategy: string;
  sessions_count: number;
  accepted_count: number;
  success_rate: number;
  avg_selling_price: number;
  avg_rounds: number;
  total_realized_profit: number;
}

export interface PlatformAnalytics {
  total_sessions: number;
  accepted_sessions: number;
  failed_sessions: number;
  active_sessions: number;
  transaction_success_rate: number;
  total_realized_profit: number;
  avg_selling_price: number;
  avg_rounds: number;
  strategy_breakdown: StrategyComparisonMetric[];
  rl_training_runs: Array<Record<string, any>>;
}
