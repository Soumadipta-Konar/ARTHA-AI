# ARTHA AI — System Architecture & Engineering Specification

> **Tagline:** Every Offer Is a Move. Every Deal Is a Strategy.  
> **Scope:** Evidence-Grounded Multi-Agent Strategic Negotiation Platform (LangGraph + Hybrid GraphRAG + Game Theory + Reinforcement Learning + Guardrailed Multi-Provider LLMs)

---

## 1. System Overview & Architectural Invariants

ARTHA AI models bilateral enterprise marketplace negotiation where human buyers interact with an autonomous AI seller. The architecture enforces five non-negotiable engineering invariants:

1. **Deterministic Financial Authority:** No LLM (`ResponseGenerator`, `GeminiProvider`, `GroqProvider`, or `AdaptionLabsProvider`) can decide prices, concessions, or acceptance. `NegotiationEngine`, strategic policies (`GameTheoryStrategy`, `RLNegotiationAgent`, `AdaptiveAgenticStrategy`), and `DecisionValidator` lock `ValidatedDecision(action, final_price, session_status)` *before* natural-language verbalization. A post-generation currency/action audit rejects any LLM drift (`validation_overridden=True`).
2. **Buyer vs. Developer Confidentiality Isolation:** Seller `min_acceptable_price`, `cost_basis`, `target_price`, `max_concession_per_turn`, and `allow_bluffing` reside in server-side tables only, stripped recursively by `sanitize_seller_secrets()` and additionally filtered by `GET /api/negotiations/{session_id}/trace?role=buyer|developer`.
3. **Conditional Bounded Multi-Agent Orchestration:** `MultiAgentGraphOrchestrator` (`backend/app/agents/graph.py`) compiles a typed LangGraph supervisor that skips unnecessary retrieval on pure counteroffers, triggers Hybrid GraphRAG only for spec/warranty/alternative questions, and bounds loops via `AGENT_MAX_ITERATIONS` and `AGENT_TURN_TIMEOUT_SECONDS`.
4. **Role-Separated Multi-Provider LLM Routing:**
   - **Live query & negotiation replies (`response_composer`, `rag_synthesis`, `intent_classifier`):** Routes **Gemini -> Groq -> Deterministic Fallback** (`LLM_PROVIDER_ORDER=gemini,groq`), explicitly blocking Adaption Labs from interactive buyer/client paths.
   - **Synthetic dataset generation (`dataset_generation`):** Routes **Adaption Labs -> Gemini -> Groq -> Deterministic Fallback** (`DATASET_LLM_PROVIDER_ORDER=adaption,gemini,groq`) via `SyntheticDatasetGenerator`, protected by `CreditGuard` token ceilings and `LLM_OFFLINE_MODE`.
5. **Dual-Backend Concurrency & Storage:** Supports **PostgreSQL 16 + `pgvector` HNSW + GIN `tsvector`** in production/Docker and **SQLite** for isolated local tests, enforcing optimistic session locking (`version`) and row-level/conditional inventory decrements (`reserve_inventory_for_acceptance`).

---

## 2. End-to-End Architecture

```mermaid
flowchart TB
    subgraph Frontend["Frontend (React 18 + TypeScript + Tailwind + Cytoscape + React Flow + Recharts)"]
        UI["Overview · Marketplace · 3-Column Negotiation Arena"]
        Viz["Knowledge Graph Explorer · Agent Observatory · Strategy Lab · Debrief"]
    end

    subgraph API["FastAPI Layer (/api)"]
        Public["Catalog, Negotiations, Role-Filtered Traces, Graph, Observatory, Strategy Lab"]
        Admin["Protected Admin Ingestion (X-Admin-API-Key)"]
    end

    subgraph Orchestration["LangGraph Multi-Agent Core (MultiAgentGraphOrchestrator)"]
        Supervisor["Memory Loader -> Intent Classifier -> Supervisor Router"]
        Tools["Buyer Intelligence · Market Context · Hybrid GraphRAG"]
        Strategy["Game Theory (Nash ZOPA) · Tabular RL Adviser · Credible Refusal"]
        Validator["DecisionValidator (Hard Floor & Concession Lock)"]
    end

    subgraph LLM["LLMProviderRouter + CreditGuard"]
        QueryLLM["Runtime Queries: Gemini -> Groq -> Deterministic Fallback"]
        SynthLLM["Synthetic Datasets: Adaption Labs -> Gemini -> Groq"]
    end

    subgraph Data["Persistence & Graph"]
        PG["PostgreSQL + pgvector + GIN FTS (or SQLite test/dev fallback)"]
        Neo["Neo4j AuraDB (with Local NetworkX Snapshot Fallback)"]
    end

    UI <--> Public
    Viz <--> Public
    Admin --> HybridGraph["RAG & Graph Ingestion"]
    Public --> Supervisor
    Supervisor --> Tools
    Tools --> Strategy
    Strategy --> Validator
    Validator --> QueryLLM
    Tools <--> PG
    Tools <--> Neo
```

---

## 3. Orchestration & Design Trade-offs

| Design Choice | Alternative Considered | Rationale & Trade-Off |
|---|---|---|
| **LangGraph Supervisor + Deterministic Pricing Lock** | Unbounded ReAct LLM agent calling pricing tools | Deterministic `DecisionValidator` + regex/JSON currency audit guarantees `0` below-floor policy violations regardless of LLM hallucination or prompt injection. Trade-off: less free-form improvisation in pricing, infinitely higher financial auditability. |
| **Tabular Q-Learning + Game Theory Hybrid** | Deep RL (PPO/DQN) or LLM-only pricing | Discretized 8-feature state space (`q_policy.json`) trains deterministically in seconds across seeds, supports fast inspection of `rl_inference_coverage`, and uses Game Theory Nash equilibrium when tabular state visits are sparse (`rl_adviser_adopted=false`). |
| **Hybrid GraphRAG (Dense + BM25 + RRF + Neo4j 2-hop)** | Vector-only RAG | RRF fusion preserves exact SKU/metric tokens (`CYB-NEURO-X9`, `4.8 Tbps`) while Neo4j resolves multi-hop alternatives and warranty policies. Local NetworkX snapshot guarantees uptime when Neo4j AuraDB is unreachable. |
| **Gemini/Groq Query Isolation vs. Adaption Labs Synthetic Only** | Single provider for everything | Prevents external user traffic from consuming Adaption Labs data-generation budget while preserving fast low-latency fallback (`Groq`) for live buyers. |
| **Client Role Switch (`Buyer View` vs. `Developer View`)** | Single static inspector | Enables clear enterprise demonstration of confidential isolation without polluting buyer-facing UX with internal heuristics. In strict multi-tenant production, `role=developer` should additionally be gated behind RBAC auth middleware. |

---

## 4. Known Limitations & Interview Talking Points
- **Browser Playwright E2E:** Vitest component tests and Vite production build run in fast CI; full Chromium Playwright tests (`frontend/e2e/smoke.spec.ts`) run against a live API + dev server with `continue-on-error` fallback in CI until seeded Docker/browser runners are pinned.
- **Tabular RL Generalization:** Tabular Q-learning covers 8 discretized dimensions well for 4–8 round bilateral hardware deals, whereas continuous multi-item bundle bargaining would require function approximation (DQN/PPO) on top of the same `DecisionValidator` contract.
- **Simulated vs. Live Metrics Separation:** Strategy Lab (`POST /api/strategy-lab/run`) and Stage 7 multi-seed CI benchmarks (`simulated_multi_seed_episodes`) are explicitly tagged separately from recorded PostgreSQL/SQLite live session outcomes (`GET /api/analytics/summary`).
