# ⚖️ ARTHA AI
### An Intelligent AI-Powered Strategic Negotiation Platform

**Every Offer Is a Move. Every Deal Is a Strategy.**

ARTHA AI is an AI-powered negotiation simulation platform where human buyers negotiate with intelligent AI sellers in a dynamic marketplace.

Unlike conventional chatbot-based bargaining systems, ARTHA AI combines **Hybrid Retrieval-Augmented Generation (RAG), Game Theory, and Reinforcement Learning (RL)** to create strategic, context-aware, and adaptive negotiation experiences.

The platform simulates real-world marketplace dynamics, where sellers consider buyer behaviour, product information, market conditions, inventory, profitability, and negotiation history before making decisions.

---

## 🚀 Key Features

- **Intelligent AI Seller:** Negotiates with buyers using strategic decision-making (`hybrid`, `rl`, `game_theory`, `rule_based`, and `fixed_price` modes) rather than fixed responses.
- **Hybrid RAG:** Retrieves relevant product specifications, market conditions, and warranty FAQs using dense + sparse retrieval, RRF fusion, and Cross-Encoder reranking while excluding confidential seller rules from buyer context.
- **Game Theory:** Models buyer-seller utilities, ZOPA bounds, asymmetric Nash Bargaining Solutions, sequential concession curves, and transaction failure payoffs.
- **Reinforcement Learning:** Uses an offline-trained NumPy tabular Q-learning policy across 4 simulated buyer personalities with inference strictly isolated from training.
- **Dynamic Pricing & Hard Guardrails:** Generates counteroffers while `DecisionValidator` strictly blocks any acceptance or counteroffer below `min_acceptable_price`.
- **Buyer Behaviour Analysis:** Infers willingness to pay, desperation, concession velocity, budget disclosures, and rejection streaks from turn history.
- **Negotiation Analytics & Post-Game XAI:** Displays Recharts price progression, strategy comparisons, RL benchmarks, and retrieved RAG document explanations without exposing seller secrets.
- **Interactive Marketplace:** Responsive React + TypeScript storefront with category filtering, product specification sheets, live negotiation chat, and deal result breakdowns.

---

## 🧠 How It Works

ARTHA AI uses multiple AI components working together to make negotiation decisions.

### 1. Hybrid Retrieval-Augmented Generation (RAG)

The RAG pipeline retrieves relevant knowledge from the platform's knowledge base (`.md`, `.json`, `.txt`, and `.pdf` documents).

It combines:

- **Dense Retrieval** using `sentence-transformers/all-MiniLM-L6-v2` embeddings (cosine similarity via `pgvector` on PostgreSQL or vectorized NumPy locally on SQLite).
- **Sparse Retrieval** using Okapi BM25 locally and PostgreSQL Full-Text Search (`tsvector` + `ts_rank_cd`) in PostgreSQL mode.
- **Reciprocal Rank Fusion (RRF)** to merge dense and sparse rankings (`Σ w_i / (k + rank_i(d))`).
- **Cross-Encoder Reranking** using `cross-encoder/ms-marco-MiniLM-L-6-v2` with graceful fallback to RRF ranking.

The retrieved information provides grounded product and market context wrapped in anti-prompt-injection delimiters.

### 2. Game Theory

Game Theory models the strategic interaction between the buyer and seller.

It considers:

- Time-discounted buyer and seller utility functions.
- Zone of Possible Agreement (ZOPA) and asymmetric Nash bargaining power.
- Sequential concession curves (`boulware`, `linear`, `conceder`, `adaptive_nash`).
- Logistic transaction failure probability and expected seller payoffs.

### 3. Reinforcement Learning

The Reinforcement Learning component learns negotiation policies through repeated simulated episodes across 4 buyer personas (`bargain_hunter`, `urgent_desperate`, `aggressive_anchorer`, `fair_analytical`).

The implementation uses custom NumPy tabular Q-learning over an 8-feature discretized state space and 6 masked actions (`ACCEPT`, `REJECT`, `COUNTER_HIGH`, `COUNTER_MEDIUM`, `COUNTER_LOW`, `MAKE_CONCESSION`).

Trained policies are persisted to `backend/data/models/q_policy.json` and loaded strictly read-only during live inference.

### 4. LLM-Based Response Generation

Google Gemini (`google-genai`, defaulting to `gemini-2.5-flash`) converts the engine's validated action and locked price into natural seller replies, with a post-generation price-consistency check and deterministic template fallback when offline or unconfigured.

---

## 🏗️ System Architecture

The platform follows a modular architecture.

```text
                 HUMAN BUYER
                      |
                      v
         REACT + TYPESCRIPT FRONTEND
                      |
                      v
                 FASTAPI API
                      |
                      v
              NEGOTIATION ENGINE
                      |
          +-----------+-----------+
          |           |           |
          v           v           v
      HYBRID RAG  GAME THEORY  REINFORCEMENT
          |           |          LEARNING
          |           |           |
          +-----------+-----------+
                      |
                      v
              DECISION VALIDATOR
                      |
                      v
                PRICING ENGINE
                      |
                      v
          GEMINI RESPONSE GENERATOR
                      |
                      v
                SELLER RESPONSE
                      |
                      v
                 HUMAN BUYER
```

SQLAlchemy persists products, live inventory, confidential seller configurations, negotiation sessions, offers, messages, knowledge chunks, embeddings, and RL training metadata.

---

## 🛠️ Technology Stack

| Component | Technologies Actually Used |
|---|---|
| Frontend | React 18, TypeScript, Vite, React Router, Recharts, Axios, Lucide React |
| Styling | Tailwind CSS, PostCSS, CSS theme variables |
| Backend | Python 3.11+ (tested on 3.14), FastAPI, Uvicorn, Pydantic, Pydantic Settings |
| ORM & Database | SQLAlchemy 2.x, SQLite (local demo), PostgreSQL 16 (Docker target) |
| Vector & Full-Text Search | `pgvector` + PostgreSQL `TSVECTOR` (Postgres), NumPy cosine + Okapi BM25 (SQLite) |
| Retrieval & Reranking | `sentence-transformers` (`all-MiniLM-L6-v2`, `ms-marco-MiniLM-L-6-v2`), `pypdf`, PyTorch |
| Game Theory | Custom Python (`utility.py`, `payoff.py`, `equilibrium.py`, `bargaining.py`, `strategy.py`) |
| Reinforcement Learning | Custom NumPy tabular Q-learning (`q_learning.py`, `environment.py`, `policy.py`) |
| LLM | Google Gemini API via `google-genai` (`gemini-2.5-flash`) with template fallback |
| Testing | Pytest, Pytest-Asyncio, HTTPX, Vitest, React Testing Library, jsdom |
| Containerization | Docker, Docker Compose (`pgvector/pgvector:pg16`) |

---

## 📂 Project Structure

```text
Black Market AI/
│
├── backend/
│   ├── app/
│   │   ├── agents/                 # buyer_analyzer, market_agent, seller_agent, response_generator
│   │   ├── api/                    # FastAPI dependencies, routes (health, products, negotiations, admin), schemas
│   │   ├── core/                   # config, logging, security (X-Admin-API-Key & secret sanitization)
│   │   ├── database/               # db engine/init & 10 SQLAlchemy ORM models
│   │   ├── game_theory/            # utility, payoff, equilibrium, bargaining, strategy
│   │   ├── negotiation/            # negotiation_engine, decision_validator, pricing, session_manager, strategy
│   │   ├── rag/                    # loader, splitter, embeddings, vector_store, dense, sparse, RRF, reranker, pipeline
│   │   ├── reinforcement_learning/ # state, actions, reward, environment, q_learning, policy, rl_agent
│   │   └── services/               # seed_service
│   │
│   ├── data/
│   │   ├── knowledge_base/         # products.json, product_faq.md, market_conditions.md, seller_policies.md, negotiation_strategies.md
│   │   └── models/                 # q_policy.json, evaluation_report.json
│   ├── scripts/                    # ingest_documents.py, rebuild_vector_store.py, train_rl.py, evaluate_agent.py, evaluate_rag.py
│   ├── tests/                      # 42 Pytest unit & HTTPX integration tests
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── api/                    # Axios client
│   │   ├── components/             # Navbar
│   │   ├── pages/                  # HomePage, MarketplacePage, ProductDetailPage, NegotiationPage, ResultsPage, AnalyticsPage
│   │   ├── styles/                 # theme.css
│   │   └── types/                  # TypeScript API contracts
│   ├── Dockerfile
│   ├── package.json
│   ├── tailwind.config.js
│   └── vite.config.ts
│
├── docs/
│   └── architecture.md
│
├── scripts/
│   ├── bootstrap_demo.py
│   └── run_demo.ps1
│
├── DEVELOPMENT_LOG.md
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

---

## ⚙️ Installation and Setup

### Prerequisites

- Python 3.11+
- Node.js 18+ & npm
- Git

### 1. Clone the Repository

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd "Black Market AI"
```

### 2. Backend Setup

**Windows (PowerShell):**

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe scripts/bootstrap_demo.py
```

Start the backend:

```powershell
$env:PREWARM_RAG_MODELS="true"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

**macOS / Linux:**

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
.venv/bin/python scripts/bootstrap_demo.py
PREWARM_RAG_MODELS=true .venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Backend API: `http://127.0.0.1:8000`  
API documentation: `http://127.0.0.1:8000/docs`

### 3. Frontend Setup

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

*(Or on Windows, launch both backend and frontend together with `powershell -ExecutionPolicy Bypass -File .\scripts\run_demo.ps1`.)*

Open `http://localhost:5173` in your browser.

---

## 🔐 Environment Variables

Copy `.env.example` to `.env` in the repository root.

Example:

```env
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-2.5-flash

DATABASE_URL=sqlite:///./black_market_dev.db
ADMIN_API_KEY=change-me-admin-secret-key
```

Never commit actual API keys, credentials, or secrets to GitHub.

---

## 📊 Evaluation & Results

| Component | Evaluation Metrics |
|---|---|
| Hybrid RAG | Recall@K, Precision@K, MRR |
| Reinforcement Learning | Average reward, convergence, success rate |
| Negotiation | Transaction success rate, seller profit |
| Pricing | Average selling price, profit margin |
| Overall System | Negotiation rounds, post-game XAI trace |

### Recorded Benchmark Results

- **Backend Tests (`pytest`):** 42 passed
- **Frontend Tests (`vitest`):** 4 passed
- **Hybrid RAG (`evaluate_rag.py`, 10 labelled queries, k=3):** `hybrid_rrf` reached `Recall@3 = 1.0`, `Precision@3 = 0.4667`, `MRR = 0.95`
- **Seller Strategy Comparison (`evaluate_agent.py`, 5 seeds x 100 episodes per strategy):**
  - `fixed_price`: 3.80% success, $41.64 avg profit, 6.68 avg rounds
  - `rule_based`: 95.40% success, $430.17 avg profit, 4.56 avg rounds
  - `game_theory`: 90.40% success, $487.76 avg profit, 5.33 avg rounds
  - `rl`: 93.80% success, $397.90 avg profit, 4.44 avg rounds

---

## 🔮 Future Enhancements

- Multi-agent marketplace simulations (multiple competing sellers).
- Deep RL policy approximation (DQN / PPO) beyond tabular Q-learning.
- Multi-product bundle negotiations.
- Persistent cloud deployment with managed PostgreSQL + `pgvector`.

---

## 👥 Team

**Project:** ARTHA AI

**Institution:** [Your College / Institution]

**Department:** [Your Department]

**Team Members:**
- Soumadipta Konar
- Sayandeep Basu
- Suvaly Dey
- Samriddha Sahu

---

## 📜 License

This project is developed for educational, research, and hackathon purposes.

---

<p align="center">
  <b>ARTHA AI</b><br>
  Every Offer Is a Move. Every Deal Is a Strategy.
</p>
