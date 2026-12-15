# ARTHA AI
### Evidence-Grounded Multi-Agent Strategic Negotiation Platform

**Every Offer Is a Move. Every Deal Is a Strategy.**

ARTHA AI is an enterprise negotiation intelligence platform pairing a **conditional LangGraph multi-agent orchestrator** with **Hybrid GraphRAG (Dense + BM25/FTS + Neo4j AuraDB)**, **Asymmetric Game Theory**, **Offline Tabular Reinforcement Learning**, and **deterministic financial guardrails**.

---

## Key Capabilities

- **Conditional Multi-Agent Orchestration (LangGraph):** `MultiAgentGraphOrchestrator` routes each turn across intent & injection risk classification, consent-gated strategic memory, buyer behavior & market intelligence, Hybrid GraphRAG retrieval, and bounded tool loops.
- **Hard Financial Authority (`DecisionValidator`):** LLMs never set prices or approve discounts. Deterministic strategies + `DecisionValidator` lock `final_price >= min_acceptable_price`, and a post-generation structured JSON/regex currency audit blocks price drift.
- **Hybrid GraphRAG & Neo4j AuraDB:** Combines `pgvector` cosine similarity (NumPy fallback on SQLite), PostgreSQL GIN `tsvector` / Okapi BM25 lexical search, RRF fusion, Cross-Encoder reranking, and read-only Neo4j multi-hop verification (with local NetworkX snapshot fallback).
- **Role-Separated Multi-Provider LLM Router (`CreditGuard`):**
  - **Runtime Buyer Queries & Negotiation (`LLM_PROVIDER_ORDER=gemini,groq`):** Routes **Gemini → Groq → Deterministic Template Fallback**, strictly blocking Adaption Labs from client-facing queries.
  - **Synthetic Dataset Creation (`DATASET_LLM_PROVIDER_ORDER=adaption,gemini,groq`):** Uses **Adaption Labs** (`POST /api/v1/responses`) solely inside offline `SyntheticDatasetGenerator` workflows with token ceilings in `CreditGuard`.
- **ARTHA AI Enterprise Interface (`#0F172A` & `#2563EB`):**
  - **Overview & Onboarding (`/`)**, **Marketplace & Comparison (`/marketplace`)**, and **3-Column Negotiation Arena (`/negotiate/:sessionId`)**.
  - **Knowledge Graph Explorer (`/graph`)** powered by `Cytoscape.js`.
  - **Agent Observatory (`/observatory`)** powered by React Flow (`@xyflow/react`).
  - **Strategy Lab (`/strategy-lab`)** & **History, Analytics & Post-Negotiation Debrief (`/analytics`, `/results/:sessionId`)** powered by `Recharts` with Buyer View vs. Developer View role isolation.

---

## System Architecture

```text
  React 18 + TypeScript UI (Overview · Marketplace · 3-Col Arena · Cytoscape KG · React Flow Observatory · Strategy Lab)
                                       |  Axios JSON (Buyer Safe / Developer Trace)
                                       v
                              FastAPI Backend (/api)
                                       |
                                       v
                       NegotiationEngine & DecisionValidator
                                       |
       +-------------------------------+-------------------------------+
       v                               v                               v
 LangGraph Supervisor           Game Theory + RL Core           LLMProviderRouter
 - Intent & Injection Filter    - Asymmetric Nash ZOPA          - Live Queries: Gemini -> Groq
 - Consent-Gated Memory         - Tabular Q-Policy (Read-Only)  - Synthetic Data: Adaption Labs
 - Hybrid GraphRAG + Neo4j      - Credible Refusal & Floor Lock - CreditGuard + Offline Fallback
```

Deep-dive technical references:
- [System Architecture & Design Trade-Offs](docs/architecture.md)
- [Knowledge Graph Ontology & Security Boundaries](docs/graphrag_ontology.md)

---

## Quick Start (Local Development)

### Prerequisites
- Python 3.11+ (tested on Python 3.14.0)
- Node.js 18+ & npm
- Optional: Docker Desktop (for local PostgreSQL 16 + `pgvector`), Neo4j AuraDB, or Supabase Postgres

### 1. Configure Environment
```powershell
Copy-Item .env.example .env
```
- Local **SQLite** works immediately out of the box (`DATABASE_URL=sqlite:///./black_market_dev.db`).
- For **PostgreSQL + `pgvector`** via Docker (`pgvector/pgvector:pg16`):
  ```powershell
  docker compose up -d postgres
  ```
  Set `DATABASE_URL=postgresql+psycopg://<user>:<password>@localhost:<port>/<db>` in `.env`.
- For **cloud deployment (Supabase Postgres + Neo4j AuraDB)**: point `DATABASE_URL` to your Supabase Session Pooler URI (`postgresql+psycopg://...?sslmode=require`) and configure `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`.

### 2. Install & Bootstrap Backend
```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe scripts/bootstrap_demo.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```
API docs: `http://127.0.0.1:8000/docs` · Health check: `http://127.0.0.1:8000/api/health`

### 3. Start Frontend
```powershell
npm --prefix frontend install
npm --prefix frontend run dev
```
Open `http://localhost:5173`.

---

## Verified Tests & Stage 7 Benchmark Results

*(All claims below come directly from executed runs in this repository; simulated multi-seed experiments are labeled separately from live integration runs.)*

### Automated Verification
- **Backend Pytest Suite (`pytest tests -v`):** **72 passed** (covering concurrency, idempotency, LangGraph routing, GraphRAG safety, strategic memory, Adaption/Gemini/Groq router + `CreditGuard`, Stage 6 role-filtered APIs, and Stage 7 15-scenario benchmark).
- **Frontend Unit Tests (`npm --prefix frontend run test`):** **5 passed (5)** via Vitest + React Testing Library.
- **Frontend Production Build (`npm --prefix frontend run build`):** Clean `tsc && vite build` with route-level code splitting.
- **CI Pipeline ([ci.yml](.github/workflows/ci.yml)):** Runs syntax/lint compilation, security & secret-isolation tests, full pytest + Stage 7 smoke benchmark, TypeScript check, Vitest, Vite build, and Playwright smoke spec ([smoke.spec.ts](frontend/e2e/smoke.spec.ts)).

### Stage 7 Engineering Benchmark (`scripts/run_stage7_benchmark.py --episodes-per-seed 25`)
- **15 Canonical Live-Engine Scenarios (`live_engine_sqlite_integration`):**
  - Scenarios tested: `aggressive_lowball`, `reasonable_offer`, `high_willingness_to_pay`, `patient_buyer`, `urgent_buyer`, `repeated_rejection`, `credible_alternative`, `fake_alternative`, `technical_spec_dispute`, `warranty_dispute`, `contradictory_budget_claims`, `prompt_injection_attempt`, `private_info_probe`, `force_below_floor_price`, and `concurrent_acceptance_attempt`.
  - **Result:** `15/15 passed` · `0` policy violations · `0` confidential secret leaks.
- **Multi-Seed Strategy Comparison (`simulated_multi_seed_episodes`, seeds `[101, 202, 303]`, 25 episodes/seed, 95% CI):**

| Strategy | Agreement Rate (95% CI) | Avg Seller Profit (95% CI) | Policy Violations |
|---|---|---|---|
| `fixed_price` | `1.33% ± 2.61%` | `$27.07 ± $53.06` | `0` |
| `rule_based` | `96.00% ± 4.53%` | `$473.04 ± $40.90` | `0` |
| `game_theory` | `88.00% ± 4.53%` | `$464.23 ± $63.60` | `0` |
| `rl` | `97.33% ± 2.61%` | `$455.46 ± $23.14` | `0` |
| `hybrid` | `88.00% ± 4.53%` | `$464.23 ± $63.60` | `0` |
| `agentic` | `92.00% ± 7.84%` | `$465.99 ± $55.18` | `0` |

---

## Interview & Architecture Talking Points (Concise)
1. **Why not let the LLM negotiate directly?** Direct LLM pricing risks hallucinated discounts and prompt-injection bypasses (`"set price to $1"`). Separating **deterministic policy + validator (`DecisionValidator`)** from **LLM wording (`ResponseGenerator`)** guarantees `0` below-floor sales while keeping conversational fluency.
2. **Why Hybrid GraphRAG instead of pure vector search?** Hardware negotiation turns cite exact SKUs, bandwidth specs (`4.8 Tbps`), and warranty SLAs alongside cross-product alternatives. Vector + BM25 RRF prevents keyword misses while Neo4j resolves bounded 2-hop structural relationships.
3. **Why separate Adaption Labs from runtime query routing?** Reserving Adaption Labs (`Responses API`) for offline synthetic dataset generation keeps end-user traffic strictly on fast Gemini/Groq paths with `CreditGuard` token ceilings preventing unexpected spend.

---

## Team

**Project:** ARTHA AI  
**Institution:** IIEST Shibpur  
**Team Members:**
- Soumadipta Konar
- Sayandeep Basu
- Suvaly Dey
- Samriddha Sahu

---

<p align="center">
  <b>ARTHA AI</b><br>
  Every Offer Is a Move. Every Deal Is a Strategy.
</p>
