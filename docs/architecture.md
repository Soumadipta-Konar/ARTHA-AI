# BLACK MARKET AI — System Architecture & Technical Specification

> **Status:** Phase 0 (Architecture Planning)  
> **Scope:** Enterprise-Grade Hybrid RAG + Game Theory + Reinforcement Learning Marketplace Negotiation Platform

---

## 1. System Architecture

BLACK MARKET AI is a modular, multi-agent negotiation simulation platform where a human buyer negotiates with an autonomous AI seller over specialized digital/cyberpunk marketplace assets. The system separates **strategic financial decision-making** (Game Theory + Reinforcement Learning + Deterministic Pricing Guardrails) from **knowledge retrieval** (Hybrid RAG) and **natural language generation** (Gemini LLM).

### Core Architectural Principles

1. **Deterministic Financial Authority:** The LLM (`response_generator.py`) *never* decides prices, discounts, or deal acceptance. The `NegotiationEngine` and `DecisionValidator` compute and enforce all financial actions; the LLM strictly verbalizes the validated decision.
2. **Confidentiality Isolation:** Seller reservation prices (`min_acceptable_price`), target profit margins, hidden inventory pressure, and raw internal Q-values/heuristics are stored in protected server-side tables and never serialized into buyer-facing API responses.
3. **Strict Separation of Concerns:**
   - **Knowledge Layer (Hybrid RAG):** Static/semi-static domain knowledge (product specs, policies, negotiation tactics, market narratives, FAQs). Never used as the source of truth for live inventory, active session offers, or confidential minimums.
   - **Analytical Layer (Game Theory & Buyer Analyzer):** Closed-form utility, Nash bargaining, payoff matrices, and behavioral estimation (willingness to pay, desperation).
   - **Adaptive Layer (Reinforcement Learning):** Offline-trained Q-learning policy loaded into production inference as a read-only policy artifact (`q_table` / policy JSON/pickle + metadata).
   - **Orchestration Layer (Multi-Agent + Negotiation Engine):** Coordinates turn-by-turn state transitions, database persistence, and consistency verification.

### High-Level Layered View

```mermaid
flowchart TB
    subgraph Client["Frontend (React + TypeScript + Vite + Tailwind + Recharts)"]
        UI["Cyberpunk Marketplace & Negotiation UI"]
        AnalyticsUI["Analytics & Post-Game XAI Dashboard"]
    end

    subgraph API["Backend API Layer (FastAPI + Pydantic)"]
        PublicRoutes["Public Routes (/products, /negotiations, /health)"]
        AdminRoutes["Protected Admin Routes (/admin/rag/ingest)"]
        Auth["API Key / Bearer Auth & Input Validation"]
    end

    subgraph Engine["Negotiation Engine & Multi-Agent Core"]
        NegEngine["NegotiationEngine & DecisionValidator"]
        SellerAgent["SellerAgent (Coordinator)"]
        BuyerAnalyzer["BuyerAnalyzer"]
        MarketAgent["MarketAgent"]
        ResponseGen["ResponseGenerator (Gemini API)"]
    end

    subgraph Intelligence["Decision & Knowledge Subsystems"]
        HybridRAG["Hybrid RAG Pipeline (Dense + Sparse + RRF + Cross-Encoder)"]
        GameTheory["Game Theory Engine (Utility, Nash, Sequential Bargaining)"]
        RL["RL Inference Policy (Trained Q-Learning Table)"]
    end

    subgraph Storage["Persistence Layer (PostgreSQL 16 + pgvector)"]
        TransactionalDB["Transactional Tables (Products, Sessions, Offers, Messages, Inventory, SellerConfig)"]
        VectorFTSDB["Knowledge Tables (Documents, Chunks, pgvector Embeddings, FTS tsvector)"]
        RLMetaDB["RL Training Metadata & Evaluation Logs"]
    end

    UI <-->|Axios JSON| PublicRoutes
    AnalyticsUI <-->|Axios JSON| PublicRoutes
    AdminRoutes --> Auth
    PublicRoutes --> NegEngine
    AdminRoutes --> HybridRAG

    NegEngine --> SellerAgent
    SellerAgent --> BuyerAnalyzer
    SellerAgent --> MarketAgent
    SellerAgent --> HybridRAG
    SellerAgent --> GameTheory
    SellerAgent --> RL
    NegEngine --> ResponseGen

    NegEngine <--> TransactionalDB
    MarketAgent <--> TransactionalDB
    HybridRAG <--> VectorFTSDB
    RL -.->|Loads Trained Policy| RLMetaDB
```

---

## 2. Repository Structure

```text
black-market-ai/
├── .env.example
├── .gitignore
├── DEVELOPMENT_LOG.md
├── README.md
├── docker-compose.yml
├── docs/
│   ├── architecture.md
│   └── api_spec.md
├── scripts/
│   └── setup_local.sh
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── requirements.txt
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── agents/
│   │   │   ├── __init__.py
│   │   │   ├── buyer_analyzer.py
│   │   │   ├── market_agent.py
│   │   │   ├── response_generator.py
│   │   │   └── seller_agent.py
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   ├── dependencies.py
│   │   │   ├── routes/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── admin.py
│   │   │   │   ├── health.py
│   │   │   │   ├── negotiations.py
│   │   │   │   └── products.py
│   │   │   └── schemas/
│   │   │       ├── __init__.py
│   │   │       ├── admin.py
│   │   │       ├── negotiation.py
│   │   │       └── product.py
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   ├── config.py
│   │   │   ├── logging.py
│   │   │   └── security.py
│   │   ├── database/
│   │   │   ├── __init__.py
│   │   │   ├── db.py
│   │   │   └── models.py
│   │   ├── game_theory/
│   │   │   ├── __init__.py
│   │   │   ├── bargaining.py
│   │   │   ├── equilibrium.py
│   │   │   ├── payoff.py
│   │   │   ├── strategy.py
│   │   │   └── utility.py
│   │   ├── negotiation/
│   │   │   ├── __init__.py
│   │   │   ├── decision_validator.py
│   │   │   ├── negotiation_engine.py
│   │   │   ├── pricing.py
│   │   │   ├── session_manager.py
│   │   │   └── strategy.py
│   │   ├── rag/
│   │   │   ├── __init__.py
│   │   │   ├── dense_retriever.py
│   │   │   ├── document_loader.py
│   │   │   ├── embeddings.py
│   │   │   ├── fusion.py
│   │   │   ├── hybrid_retriever.py
│   │   │   ├── rag_pipeline.py
│   │   │   ├── reranker.py
│   │   │   ├── sparse_retriever.py
│   │   │   ├── text_splitter.py
│   │   │   └── vector_store.py
│   │   ├── reinforcement_learning/
│   │   │   ├── __init__.py
│   │   │   ├── actions.py
│   │   │   ├── environment.py
│   │   │   ├── policy.py
│   │   │   ├── q_learning.py
│   │   │   ├── reward.py
│   │   │   ├── rl_agent.py
│   │   │   └── state.py
│   │   └── services/
│   │       ├── __init__.py
│   │       └── seed_service.py
│   ├── data/
│   │   ├── knowledge_base/
│   │   │   ├── market_conditions.md
│   │   │   ├── negotiation_strategies.md
│   │   │   ├── product_faq.md
│   │   │   ├── products.json
│   │   │   └── seller_policies.md
│   │   └── models/                  # Persisted trained RL policies & metadata
│   ├── scripts/
│   │   ├── evaluate_agent.py
│   │   ├── evaluate_rag.py
│   │   ├── ingest_documents.py
│   │   ├── rebuild_vector_store.py
│   │   └── train_rl.py
│   └── tests/
│       ├── conftest.py
│       ├── test_dense_retriever.py
│       ├── test_document_loader.py
│       ├── test_game_theory.py
│       ├── test_hybrid_retriever.py
│       ├── test_negotiation.py
│       ├── test_rag_pipeline.py
│       ├── test_reranker.py
│       ├── test_rl_agent.py
│       └── test_sparse_retriever.py
└── frontend/
    ├── Dockerfile
    ├── index.html
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts
    ├── tailwind.config.js
    └── src/
        ├── api/
        ├── components/
        ├── pages/
        │   ├── AnalyticsPage.tsx
        │   ├── HomePage.tsx
        │   ├── MarketplacePage.tsx
        │   ├── NegotiationPage.tsx
        │   ├── ProductDetailPage.tsx
        │   └── ResultsPage.tsx
        ├── types/
        ├── App.tsx
        └── main.tsx
```

---

## 3. Hybrid RAG Architecture

The Hybrid RAG pipeline executes the following end-to-end chain:

`Document Ingestion -> Cleaning & Normalization -> Chunking -> Embedding Generation -> Dual Retrieval (Dense pgvector + Sparse PostgreSQL FTS/BM25) -> Reciprocal Rank Fusion (RRF) -> Cross-Encoder Reranking -> Prompt-Guarded Context Construction -> Gemini Generation`

### Key Components

| Module | Responsibility |
|---|---|
| `document_loader.py` | Loads `.pdf` (`pypdf`), `.txt`, `.md`, and `.json`; normalizes whitespace/encoding; computes SHA-256 content hashes for incremental ingestion and deduplication. |
| `text_splitter.py` | Recursive character/markdown-aware chunking with configurable `chunk_size` and `chunk_overlap`; preserves `doc_id`, `source`, `section`, and `chunk_index` metadata; generates deterministic `chunk_hash` to skip duplicate chunks. |
| `embeddings.py` | Wrapper around `sentence-transformers` (default `all-MiniLM-L6-v2`, 384-dim) with batch encoding and normalized L2 vectors. |
| `vector_store.py` | PostgreSQL persistence layer managing `knowledge_documents`, `document_chunks`, and `vector_embeddings` (pgvector `Vector(384)` + `tsvector` column). |
| `dense_retriever.py` | Semantic cosine similarity search via pgvector (`<=>` operator) with metadata filtering and configurable `top_k`. |
| `sparse_retriever.py` | Lexical search via PostgreSQL Full-Text Search (`websearch_to_tsquery` / `plainto_tsquery`, `ts_rank_cd` with BM25-style length normalization + exact SKU/spec token boosting) and metadata filtering. |
| `fusion.py` | Implements Reciprocal Rank Fusion (RRF) combining ranked lists from dense and sparse retrievers. |
| `hybrid_retriever.py` | Orchestrates parallel/sequential dense + sparse retrieval, applies RRF fusion, preserves source/retriever rank metadata, and exposes configurable weights/constants. |
| `reranker.py` | Cross-Encoder (`cross-encoder/ms-marco-MiniLM-L-6-v2`) scoring `(query, chunk_text)` pairs; gracefully falls back to RRF rank ordering if model loading fails or is disabled. |
| `rag_pipeline.py` | Coordinates Hybrid RAG -> Reranking -> Relevance Thresholding -> Prompt-Injection-Safe Context Assembly -> Gemini API call with error handling and source attribution. |

---

## 4. Dense Retrieval Workflow

1. **Ingestion Time:**
   - Normalized chunk text is passed to `EmbeddingService.embed_documents(texts)`.
   - Embeddings are L2-normalized (`normalize_embeddings=True`) so cosine distance equals $1 - \text{dot\_product}$.
   - Stored in `vector_embeddings.embedding` (`VECTOR(384)`) with an HNSW index (`vector_cosine_ops`) in PostgreSQL.
2. **Query Time:**
   - Buyer query (optionally enriched with product name/SKU) is embedded using the same model.
   - Optional metadata filters (`doc_type`, `product_id`, `source`, `is_confidential=False`) are applied in SQL `WHERE` clauses prior to or alongside vector distance sorting.
   - Query executes: `1 - (embedding <=> query_vector) AS cosine_similarity`, ordered descending, returning top-$k_{\text{dense}}$ chunks with `dense_rank` and `dense_score`.

---

## 5. Sparse Retrieval Workflow

1. **Ingestion Time:**
   - Each chunk stores a `tsvector` generated with PostgreSQL `'english'` configuration plus preserved exact tokens (product IDs like `CYB-001`, model numbers, numeric specs) via `'simple'` dictionary concatenation:
     `setweight(to_tsvector('english', title_or_section), 'A') || setweight(to_tsvector('english', content), 'B') || to_tsvector('simple', content)`
   - Indexed via a GIN index on `document_chunks.search_vector`.
2. **Query Time:**
   - Extracts lexical query terms and builds both an `english` stemmed query and a `simple` exact-match query (crucial for SKUs, prices, memory capacities, e.g., `MK-IV`, `64GB`, `12ms`).
   - Computes a BM25-style lexical score combining PostgreSQL `ts_rank_cd` (cover density with normalization flag `32` dividing by `rank + 1`, plus document length adjustment) and exact identifier match boosts.
   - Applies the same metadata filters (`doc_type`, `product_id`, `source`, `is_confidential=False`) and returns top-$k_{\text{sparse}}$ chunks with `sparse_rank` and `sparse_score`.
   - Runs completely independently of `dense_retriever.py`.

---

## 6. RRF Fusion Workflow

`fusion.py` and `hybrid_retriever.py` merge the dense result list $L_{\text{dense}}$ and sparse result list $L_{\text{sparse}}$ using **Reciprocal Rank Fusion (RRF)**:

$$\text{RRF\_score}(d) = \sum_{i \in \{\text{dense}, \text{sparse}\}} \frac{w_i}{k + \text{rank}_i(d)}$$

Where:
- $d$ is a unique `chunk_id`.
- $\text{rank}_i(d) \in \{1, 2, \dots\}$ is the 1-based position of chunk $d$ in retriever $i$'s list (omitted from the sum if not retrieved by $i$).
- $k$ is a configurable smoothing constant (default $k = 60$).
- $w_i$ are configurable retriever weights (default $w_{\text{dense}} = 1.0, w_{\text{sparse}} = 1.0$).

**Deduplication & Metadata Preservation:**
- Duplicate chunks appearing in both lists are merged by `chunk_id`.
- Output `RetrievedChunk` preserves: `dense_rank`, `dense_score`, `sparse_rank`, `sparse_score`, `rrf_score`, `chunk_text`, `doc_id`, `source`, and `metadata`.
- Results are sorted descending by `rrf_score` and truncated to `fusion_top_k` (e.g., 15) for reranking.

---

## 7. Reranking Workflow

1. `CrossEncoderReranker` (`reranker.py`) receives `(query, fused_chunks)` where `len(fused_chunks) <= fusion_top_k`.
2. Constructs pairs `[(query, chunk.text) for chunk in fused_chunks]` and evaluates relevance logits using `sentence_transformers.CrossEncoder` (default `cross-encoder/ms-marco-MiniLM-L-6-v2`).
3. Attaches `rerank_score` to each chunk, sorts descending, and returns `rerank_top_k` (e.g., 5) chunks.
4. **Relevance Filtering & Graceful Fallback:**
   - If the Cross-Encoder model is unavailable (offline test environment, missing weights, or runtime exception), `reranker.py` logs a warning, marks `rerank_fallback=True`, and preserves the original `rrf_score` ordering.
   - If all chunks fall below a configurable minimum relevance threshold, `rag_pipeline.py` flags `low_confidence_retrieval=True` so the generator does not hallucinate grounded facts.
5. **Prompt-Injection Defense:**
   - Retrieved chunks are wrapped inside strict XML/delineated data blocks (`<retrieved_knowledge_context>...</retrieved_knowledge_context>`) with explicit system instructions stating that retrieved text is untrusted reference data and must never override seller financial rules, pricing outputs, or system instructions.

---

## 8. Game Theory Architecture

Located in `backend/app/game_theory/`, this module models strategic buyer-seller interaction mathematically and deterministically.

### Core Models (`utility.py`, `bargaining.py`, `payoff.py`, `equilibrium.py`, `strategy.py`)

1. **Reservation & Valuation Bounds:**
   - Seller reservation price (minimum acceptable): $P_{\min} \ge \text{cost} \times (1 + m_{\min})$.
   - Seller list/asking price: $P_{\text{ask}}$.
   - Estimated buyer willingness to pay: $\hat{V}_b$ (from `BuyerAnalyzer`).
   - Surplus exists when $\hat{V}_b \ge P_{\min}$, defining the **Zone of Possible Agreement (ZOPA)**: $[P_{\min}, \hat{V}_b]$.

2. **Utility Functions (`utility.py`):**
   - **Seller Utility** for closing at price $p$ in round $t$:
     $$U_s(p, t) = \left(\frac{p - P_{\min}}{P_{\text{ask}} - P_{\min}}\right)^{\alpha_s} \cdot \delta_s^{t-1}$$
     where $\alpha_s > 0$ reflects seller risk/profit curvature and $\delta_s \in (0, 1]$ is the seller's discount factor (affected by inventory pressure and carrying cost).
   - **Buyer Utility** (estimated) for closing at price $p$ in round $t$:
     $$U_b(p, t) = \left(\frac{\hat{V}_b - p}{\hat{V}_b - P_{\text{anchor}}}\right)^{\alpha_b} \cdot \delta_b^{t-1}$$
     where $\delta_b \in (0, 1)$ decreases as estimated buyer desperation rises.

3. **Nash Bargaining Solution (`equilibrium.py`):**
   - Maximizes the asymmetric Nash product over $p \in [P_{\min}, \hat{V}_b]$:
     $$p^* = \arg\max_{p} \; (U_s(p, t) - d_s)^{\beta} \cdot (U_b(p, t) - d_b)^{1-\beta}$$
     with disagreement payoffs $d_s, d_b$ (modulated by outside options / market competition) and bargaining power $\beta \in (0, 1)$ (derived from market demand, inventory scarcity, and buyer desperation).

4. **Sequential Bargaining & Strategic Concessions (`bargaining.py`, `strategy.py`):**
   - Models multi-round alternating offers with time-dependent concession curves (Boulware / Conceder / Linear families).
   - Computes **Transaction Failure Probability** $P_{\text{fail}}(p_{\text{counter}}, t, \text{gap})$ as a logistic function of gap ratio, round exhaustion ($t / T_{\max}$), and repeated rejections.
   - Evaluates **Expected Payoff** (`payoff.py`):
     $$\mathbb{E}[\Pi(p)] = (1 - P_{\text{fail}}(p)) \cdot (p - P_{\min}) - P_{\text{fail}}(p) \cdot C_{\text{walkaway}}$$

5. **Assumptions & Limitations (Documented in Code & Docs):**
   - Buyer valuation $\hat{V}_b$ and patience $\delta_b$ are noisy estimates inferred from offer trajectories, not true private types.
   - Assumes single-item bilateral bargaining per session with stationary external market competition during a short negotiation window.

---

## 9. Reinforcement Learning Architecture

Located in `backend/app/reinforcement_learning/`, using a **custom NumPy tabular Q-learning** implementation with strict separation between offline training (`scripts/train_rl.py`) and production inference (`policy.py` / `rl_agent.py`).

### Discretized State Space (`state.py`)

Continuous and discrete observables are bucketed into a compact, deterministic state tuple $s$:

| Feature | Bucketing / Representation |
|---|---|
| `price_ratio_bin` | Current seller price relative to $[P_{\min}, P_{\text{ask}}]$ (4 bins: floor, low, mid, high) |
| `offer_ratio_bin` | Buyer latest offer relative to $[P_{\min}, P_{\text{ask}}]$ (5 bins: way_below, below_min, near_min, mid_zopa, near_ask) |
| `wtp_bin` | Estimated willingness to pay relative to $P_{\text{ask}}$ (3 bins: low, medium, high) |
| `desperation_bin` | Estimated buyer desperation $[0, 1]$ (3 bins: calm, moderate, urgent) |
| `inventory_bin` | Stock scarcity (3 bins: scarce, normal, abundant) |
| `demand_bin` | Market demand index (3 bins: low, medium, high) |
| `round_bin` | Negotiation stage $t / T_{\max}$ (3 bins: early, mid, late) |
| `prev_action` | Previous seller action category (7 values: `NONE` + 6 actions) |

### Action Space (`actions.py`)

1. `ACCEPT` — Accept buyer's latest offer (only permitted by `DecisionValidator` if `buyer_offer >= min_acceptable_price`).
2. `REJECT` — Firmly reject without lowering price (maintains anchor / applies scarcity pressure).
3. `COUNTER_HIGH` — Small concession (e.g., 10–15% of current gap toward buyer offer, staying near asking/target).
4. `COUNTER_MEDIUM` — Moderate concession (e.g., 25–35% of current gap, aligned with Nash/balanced target).
5. `COUNTER_LOW` — Aggressive concession (e.g., 45–60% of current gap, bounded strictly above $P_{\min}$).
6. `MAKE_CONCESSION` — Strategic conditional concession (price drop + sweetener/urgency framing when stall risk is high).

### Reward Function (`reward.py`)

$$R_t = w_{\text{profit}} \cdot \text{normalized\_profit} + R_{\text{deal}} - R_{\text{fail}} - P_{\text{concession}} - P_{\text{duration}}$$

- **Successful deal (`ACCEPT` or buyer accepts counter):** Positive terminal reward scaled by `(final_price - min_price) / (ask_price - min_price)` + base completion bonus.
- **Transaction failure (walkout or max rounds exceeded without deal):** Negative terminal penalty `-R_fail`.
- **Excessive concession penalty:** Penalizes sharp single-turn drops below Nash/fair target when buyer desperation is high.
- **Duration penalty:** Small negative step reward `-c_step` per round to incentivize efficient convergence without dragging out negotiations.

### Training vs. Production (`environment.py`, `q_learning.py`, `rl_agent.py`, `policy.py`)

- **Offline Training (`scripts/train_rl.py`):** Simulates thousands of episodes against parameterized buyer personalities:
  - *Bargain Hunter* (low initial anchor, patient, slow concessions)
  - *Desperate Urgent Buyer* (high $\hat{V}_b$, low patience $\delta_b$, accepts quickly under pressure)
  - *Aggressive Anchorer* (very low offers, threatens walkout)
  - *Analytical Fair Buyer* (converges toward midpoint/Nash price)
- **Update Rule:**
  $$Q(s, a) \leftarrow Q(s, a) + \alpha \left[ r + \gamma \max_{a'} Q(s', a') - Q(s, a) \right]$$
  with decaying $\epsilon$-greedy exploration during training.
- **Persistence & Inference:** Trained Q-tables + training metadata (episode count, seed, reward curve, convergence stats) are saved to `backend/data/models/` and recorded in `rl_training_metadata`. Production inference sets $\epsilon = 0$ (greedy policy with deterministic fallback if a state is unseen) and never claims learning occurred unless an actual training artifact exists.

---

## 10. Database Schema (PostgreSQL + pgvector + FTS)

All structured state lives in PostgreSQL via SQLAlchemy 2.0 ORM (`backend/app/database/models.py`).

```mermaid
erDiagram
    PRODUCTS ||--|| INVENTORY : has
    PRODUCTS ||--|| SELLER_CONFIGURATIONS : governed_by
    PRODUCTS ||--o{ NEGOTIATION_SESSIONS : subject_of
    NEGOTIATION_SESSIONS ||--o{ OFFERS : tracks
    NEGOTIATION_SESSIONS ||--o{ NEGOTIATION_MESSAGES : logs
    KNOWLEDGE_DOCUMENTS ||--o{ DOCUMENT_CHUNKS : splits_into
    DOCUMENT_CHUNKS ||--|| VECTOR_EMBEDDINGS : embeds_as

    PRODUCTS {
        uuid id PK
        string sku UK
        string name
        string category
        jsonb specifications
        numeric base_market_price
        numeric list_asking_price
        text description
        boolean is_active
        timestamp created_at
    }

    INVENTORY {
        uuid id PK
        uuid product_id FK
        integer quantity_available
        integer reserved_quantity
        float market_demand_index
        float competition_index
        timestamp updated_at
    }

    SELLER_CONFIGURATIONS {
        uuid id PK
        uuid product_id FK
        numeric cost_basis
        numeric min_acceptable_price
        numeric target_price
        float max_concession_per_turn
        integer max_rounds
        boolean allow_bluffing
        timestamp updated_at
    }

    NEGOTIATION_SESSIONS {
        uuid id PK
        uuid product_id FK
        string status
        string active_strategy
        integer current_round
        integer max_rounds
        numeric initial_asking_price
        numeric current_seller_price
        numeric current_buyer_offer
        numeric agreed_price
        float est_buyer_wtp
        float est_buyer_desperation
        jsonb last_decision_trace
        timestamp created_at
        timestamp updated_at
    }

    OFFERS {
        uuid id PK
        uuid session_id FK
        integer round_number
        string actor
        numeric amount
        string action_taken
        jsonb game_theory_snapshot
        timestamp created_at
    }

    NEGOTIATION_MESSAGES {
        uuid id PK
        uuid session_id FK
        integer round_number
        string sender
        text content
        jsonb retrieved_doc_refs
        timestamp created_at
    }

    KNOWLEDGE_DOCUMENTS {
        uuid id PK
        string doc_key UK
        string title
        string source_path
        string doc_type
        string content_hash
        jsonb metadata
        timestamp ingested_at
    }

    DOCUMENT_CHUNKS {
        uuid id PK
        uuid document_id FK
        integer chunk_index
        string chunk_hash UK
        text content
        tsvector search_vector
        jsonb metadata
    }

    VECTOR_EMBEDDINGS {
        uuid id PK
        uuid chunk_id FK
        vector_384 embedding
        string model_name
        timestamp created_at
    }

    RL_TRAINING_METADATA {
        uuid id PK
        string run_name
        string algorithm
        integer episodes
        integer random_seed
        float final_avg_reward
        float success_rate
        string policy_artifact_path
        jsonb hyperparameters
        jsonb evaluation_summary
        timestamp trained_at
    }
```

**Security Boundary:** `SELLER_CONFIGURATIONS` (`cost_basis`, `min_acceptable_price`, `target_price`, `max_concession_per_turn`) is strictly excluded from all buyer-facing Pydantic response schemas.

---

## 11. API Design (FastAPI)

Base prefix: `/api`

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/api/health` | Public | Database, pgvector, FTS, RL policy load status, and LLM config readiness check. |
| `GET` | `/api/products` | Public | Lists active marketplace products with public specs, list price, and public stock tier (e.g., `IN_STOCK` / `LOW_STOCK` — hides exact confidential seller margins). |
| `GET` | `/api/products/{product_id}` | Public | Detailed product specifications and public market context. |
| `POST` | `/api/negotiations/start` | Public | Starts a new negotiation session for `product_id`; returns `session_id`, initial asking price, greeting message, and public state. |
| `POST` | `/api/negotiations/{session_id}/offer` | Public | Submits buyer message and/or numerical `offer_amount`; executes full 10-step `NegotiationEngine` turn and returns seller action (sanitized), counter-price, message, and round state. |
| `GET` | `/api/negotiations/{session_id}` | Public | Current sanitized negotiation session state. |
| `GET` | `/api/negotiations/{session_id}/history` | Public | Chronological messages and offers for the session. |
| `GET` | `/api/negotiations/{session_id}/analytics` | Public | Price progression, buyer behavior estimates, selected actions, and **post-game XAI trace** (retrieved RAG sources, action rationale — available cleanly without leaking `min_acceptable_price`). |
| `POST` | `/api/admin/rag/ingest` | Admin API Key (`X-Admin-API-Key`) | Triggers incremental document ingestion or rebuild of the Hybrid RAG store. |

---

## 12. Component Interaction Diagram (Per-Turn Negotiation Flow)

```mermaid
sequenceDiagram
    actor Buyer
    participant API as FastAPI Route
    participant Engine as NegotiationEngine
    participant BuyerAn as BuyerAnalyzer
    participant Market as MarketAgent
    participant RAG as HybridRAGPipeline
    participant GT as GameTheoryEngine
    participant RL as RLAgent
    participant Validator as DecisionValidator
    participant Gen as ResponseGenerator (Gemini)
    participant DB as PostgreSQL + pgvector

    Buyer->>API: POST /negotiations/{id}/offer (message, offer_amount)
    API->>Engine: process_turn(session_id, message, offer_amount)
    Engine->>DB: Load session, product, inventory, seller_config, history
    Engine->>BuyerAn: analyze(offer_history, message, round)
    BuyerAn-->>Engine: est_wtp, est_desperation, pattern_tags
    Engine->>Market: get_market_context(product_id)
    Market-->>Engine: demand_index, competition_index, scarcity_factor

    par Hybrid Knowledge Retrieval
        Engine->>RAG: retrieve_and_rerank(query, product_metadata)
        RAG->>DB: Dense (pgvector cosine) + Sparse (FTS BM25)
        RAG->>RAG: RRF Fusion + Cross-Encoder Reranking
        RAG-->>Engine: top_k_chunks (with scores & sources)
    and Strategic & Policy Computation
        Engine->>GT: evaluate_options(min_price, ask_price, offer, est_wtp, desperation, market)
        GT-->>Engine: nash_price, utilities, fail_prob, expected_payoffs
        Engine->>RL: select_action(discretized_state)
        RL-->>Engine: proposed_action (ACCEPT/REJECT/COUNTER_*/CONCESSION)
    end

    Engine->>Validator: validate_and_price(proposed_action, offer, seller_config, gt_options)
    Validator-->>Engine: final_action, final_price (guaranteed >= min_acceptable_price)
    Engine->>Gen: generate_response(final_action, final_price, buyer_msg, rag_chunks, tone)
    Gen-->>Engine: grounded_seller_reply
    Engine->>DB: Persist Offer, Messages, Updated Session State (atomic commit)
    Engine-->>API: Sanitized TurnResponse
    API-->>Buyer: 200 OK (seller_reply, counter_price, status, round)
```

---

## 13. Development Roadmap

| Phase | Milestone | Key Deliverables |
|---|---|---|
| **Phase 0** | Architecture Planning *(Current)* | `docs/architecture.md`, system contracts, schema & pipeline design. |
| **Phase 1** | Repository & Environment Setup | Directory tree, `pyproject.toml`/`requirements.txt`, `.env.example`, `.gitignore`, `docker-compose.yml` (PostgreSQL + pgvector), `DEVELOPMENT_LOG.md`, `README.md`. |
| **Phase 2** | Database & Backend Foundation | `core/config.py`, `core/logging.py`, `core/security.py`, SQLAlchemy models (`db.py`, `models.py`), `products.json` & seed service, DB connectivity tests. |
| **Phase 3** | Basic Negotiation Engine | `session_manager.py`, `pricing.py`, `decision_validator.py`, `negotiation_engine.py` (rule-based baseline), `test_negotiation.py`. |
| **Phase 4** | Game Theory Implementation | `utility.py`, `bargaining.py`, `payoff.py`, `equilibrium.py`, `strategy.py`, `test_game_theory.py`. |
| **Phase 5** | Reinforcement Learning | `state.py`, `actions.py`, `reward.py`, `environment.py`, `q_learning.py`, `policy.py`, `rl_agent.py`, `scripts/train_rl.py`, `test_rl_agent.py`. |
| **Phase 6** | Hybrid RAG Implementation | Knowledge base files, `document_loader.py`, `text_splitter.py`, `embeddings.py`, `vector_store.py`, `dense_retriever.py`, `sparse_retriever.py`, `fusion.py`, `hybrid_retriever.py`, `reranker.py`, `rag_pipeline.py`, `scripts/ingest_documents.py`, full RAG test suite + Recall@K/Precision@K/MRR evaluation. |
| **Phase 7** | Multi-Agent AI Integration | `buyer_analyzer.py`, `market_agent.py`, `seller_agent.py`, `response_generator.py` (Gemini integration), wired into `NegotiationEngine`. |
| **Phase 8** | API Development | FastAPI routers (`health`, `products`, `negotiations`, `admin`), Pydantic schemas, admin API key protection, HTTPX API tests. |
| **Phase 9** | Frontend Development | React + TypeScript + Vite + Tailwind + Recharts cyberpunk UI (Home, Marketplace, Product Details, Negotiation, Results, Analytics) + Vitest tests. |
| **Phase 10** | Complete Integration | Full end-to-end Docker Compose & local verification across Frontend -> API -> Engine -> RAG/GT/RL -> PostgreSQL. |
| **Phase 11** | Testing & Evaluation | `scripts/evaluate_agent.py` comparing Fixed-price, Rule-based, Game-theory, and RL sellers across multiple seeds & buyer personas; RAG retrieval benchmark report. |
| **Phase 12** | Documentation & Deployment | Finalized `README.md`, `docs/`, deployment configs, final audit of `DEVELOPMENT_LOG.md`. |

---

## 14. External Dependencies & API Requirements

### Backend Python Packages
- **Web & Validation:** `fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`, `python-multipart`
- **Database & Vector:** `sqlalchemy>=2.0`, `psycopg[binary]` (or `psycopg2-binary`), `pgvector`, `alembic`
- **Hybrid RAG & NLP:** `sentence-transformers`, `torch`, `pypdf`, `numpy`
- **LLM Integration:** `google-genai` (official Gemini SDK)
- **Testing & Tooling:** `pytest`, `httpx`, `pytest-asyncio`

### Frontend Node Packages
- **Core:** `react`, `react-dom`, `react-router-dom`, `typescript`, `vite`
- **Styling & Visualization:** `tailwindcss`, `recharts`, `lucide-react`
- **HTTP & Testing:** `axios`, `vitest`, `@testing-library/react`, `jsdom`

### Infrastructure & External APIs
- **PostgreSQL 16 + `pgvector` extension** (e.g., `pgvector/pgvector:pg16` Docker image).
- **Gemini API Key (`GEMINI_API_KEY`)**: Required for `ResponseGenerator` and `rag_pipeline.py` generation. All tests and non-LLM subsystems must support mocked/deterministic fallback when `GEMINI_API_KEY` is absent in CI.
- **Admin API Key (`ADMIN_API_KEY`)**: Required in request header `X-Admin-API-Key` for `/api/admin/rag/ingest`.
- **HuggingFace Model Cache (optional local cache):** `sentence-transformers/all-MiniLM-L6-v2` and `cross-encoder/ms-marco-MiniLM-L-6-v2` (downloaded once or cached locally).

---

## 15. Technical Risks & Mitigation Strategies

| Risk | Impact | Mitigation Strategy |
|---|---|---|
| **LLM Hallucinating Prices or Accepting Bad Deals** | Seller accepts below cost or contradicts engine price. | `DecisionValidator` computes and locks `final_action` and `final_price` *before* calling Gemini; LLM prompt instructs verbalization of fixed numeric parameters; post-check verifies price consistency. |
| **Prompt Injection via Knowledge Documents** | Malicious/crafted text in retrieved chunks attempts to override seller policies. | Isolate retrieved chunks inside explicit XML delimiters with system instructions treating context as untrusted data; sanitize inputs; keep financial rules in Python + DB, never in RAG prompts alone. |
| **Seller Secrets Leaked to Buyer UI/API** | Buyer discovers `min_acceptable_price` or profit margins. | Separate `SellerConfiguration` DB model; strict Pydantic output DTOs (`NegotiationPublicResponse`, `AnalyticsResponse`) that omit internal cost/floor fields; strip confidential docs (`is_confidential=True`) from buyer-facing RAG retrieval filters. |
| **Sparse / Exact Spec Mismatch in Vector-Only Search** | Semantic search misses exact SKUs (`MK-IV`, `64GB`). | True Hybrid RAG combining PostgreSQL FTS (`simple` + `english` `tsvector` + BM25-style ranking) with pgvector cosine search via RRF + Cross-Encoder reranking. |
| **Missing Cross-Encoder or LLM API Outage** | Pipeline crashes during negotiation turn. | `CrossEncoderReranker` gracefully falls back to RRF ranking; `ResponseGenerator` includes deterministic template-based fallback responses if Gemini API errors or times out. |
| **Unconverged or Overfitted RL Policy** | RL agent makes erratic concessions in production. | Train offline across 4+ distinct buyer personas and multiple random seeds; evaluate against Fixed-price, Rule-based, and Game-theory baselines; enforce `DecisionValidator` bounds so RL never violates $P_{\min}$ or max concession limits. |
| **Duplicate Chunks / Stale Vector Index** | Polluted retrieval rankings during re-ingestion. | Content SHA-256 hashing at both document (`content_hash`) and chunk (`chunk_hash`) levels; idempotent upsert/skip logic plus `rebuild_vector_store.py` script. |
