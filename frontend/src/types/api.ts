export type StrategyType = "agentic" | "hybrid" | "rl" | "game_theory" | "rule_based" | "fixed_price";

export type ViewerRole = "buyer" | "business" | "developer";

export type WorkspaceView = "buyer" | "developer";

export interface AccountProfile {
  id?: string;
  username: string;
  role: ViewerRole;
  auth_provider?: "google" | "password" | string;
  email?: string | null;
  email_verified?: boolean;
  display_name?: string | null;
  session_expires_at?: number | null;
}

export interface HealthStatus {
  status: string;
  app_name: string;
  database_connected: boolean;
  products_count: number;
  database_dialect?: string;
  rag_chunks_count?: number;
  rl_policy_trained?: boolean;
  gemini_configured?: boolean;
  adaption_configured?: boolean;
  groq_configured?: boolean;
  llm_offline_mode?: boolean;
  active_llm_providers?: string[];
  dataset_llm_providers?: string[];
  neo4j_configured?: boolean;
  neo4j_connected?: boolean;
  graph_backend?: string;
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
  owned?: boolean;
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

export interface GraphNodeData {
  id: string;
  label: string;
  name: string;
  provenance_type?: string;
  properties?: Record<string, any>;
}

export interface GraphEdgeData {
  id?: string;
  source: string;
  target: string;
  rel_type: string;
  doc_key?: string;
}

export interface GraphSubgraphResponse {
  nodes: GraphNodeData[];
  edges: GraphEdgeData[];
  graph_backend?: string;
  neo4j_connected?: boolean;
}

export interface GraphHealthResponse {
  neo4j_configured: boolean;
  neo4j_connected: boolean;
  graph_backend: string;
  snapshot_nodes?: number;
  snapshot_edges?: number;
}

export interface RoleFilteredTraceResponse {
  session_id: string;
  role: ViewerRole;
  status: string;
  active_strategy: string;
  guardrail_verified: boolean;
  was_overridden?: boolean;
  response_source?: string;
  fallback_used?: boolean;
  rag_chunks_count?: number;
  graph_backend?: string;
  graph_facts?: Array<Record<string, any>>;
  decision_trace?: Record<string, any>;
  strategic_memory?: Record<string, any>;
  retrieved_doc_refs: RetrievedDocRef[];
  offer_timeline: OfferHistoryItem[];
}

export interface ObservatoryTopologyResponse {
  orchestrator: string;
  nodes: Array<{
    id: string;
    label: string;
    kind: string;
    description: string;
  }>;
  edges: Array<{
    id: string;
    source: string;
    target: string;
    label: string;
    conditional?: boolean;
  }>;
  available_personas: string[];
}

export interface StrategyLabMetric {
  strategy: string;
  total_episodes: number;
  avg_seller_profit: number;
  transaction_success_rate: number;
  avg_selling_price: number;
  avg_rounds: number;
  policy_violations: number;
  rl_inference_coverage: number | null;
  avg_turn_latency_ms: number;
  total_runtime_ms: number;
  per_persona: Record<
    string,
    {
      success_rate: number;
      avg_profit: number;
      avg_rounds: number;
    }
  >;
}

export interface StrategyLabResponse {
  seeds: number[];
  episodes_per_seed: number;
  max_rounds: number;
  rl_policy_trained: boolean;
  data_origin: string;
  available_personas: string[];
  personas_evaluated: string[];
  strategies: StrategyLabMetric[];
}
