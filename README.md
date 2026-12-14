# Black Market AI

An interactive marketplace negotiation simulator where buyers haggle with an autonomous seller agent. Under the hood, the seller prices offers using game theory and a Q-learning policy, grounds product answers with hybrid RAG, and validates every counteroffer against strict floor margins before replying.

---

## Stack

- **Frontend:** React, TypeScript, Vite, Tailwind CSS, Recharts, Axios
- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy
- **Storage:** SQLite for local runs; PostgreSQL + `pgvector` + Full-Text Search via Docker Compose
- **Retrieval:** `all-MiniLM-L6-v2` (dense) + Okapi BM25 / Postgres FTS (sparse) + Reciprocal Rank Fusion + `ms-marco-MiniLM-L-6-v2` reranking + Gemini (`google-genai`)
- **Decisioning:** Custom NumPy tabular Q-learning + Nash bargaining / expected-payoff game theory

---

## Getting Started (After Cloning)

Make sure **Python 3.11+** and **Node.js 18+** are installed.

### 1. Install dependencies

**Windows (PowerShell):**
```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm --prefix frontend install
```

**macOS / Linux:**
```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
npm --prefix frontend install
```

### 2. Optional: Add a Gemini API key

Copy `.env.example` to `.env` and add your key if you want live Gemini responses:
```env
GEMINI_API_KEY=your_key_here
```
If left blank, the seller falls back to template responses while keeping the exact same pricing and RAG logic.

### 3. Run the app

**Windows (one-step launcher):**
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run_demo.ps1
```

**Or run backend and frontend separately (Windows):**
```powershell
# Terminal 1
.\.venv\Scripts\python.exe scripts/bootstrap_demo.py
$env:PREWARM_RAG_MODELS="true"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000

# Terminal 2
npm --prefix frontend run dev
```

**macOS / Linux:**
```bash
.venv/bin/python scripts/bootstrap_demo.py

# Terminal 1
PREWARM_RAG_MODELS=true .venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000

# Terminal 2
npm --prefix frontend run dev
```

Open `http://localhost:5173`. FastAPI Swagger docs are at `http://127.0.0.1:8000/docs`.

> On the very first run, `sentence-transformers` downloads `all-MiniLM-L6-v2` and `ms-marco-MiniLM-L-6-v2` (~120 MB total) into your local Hugging Face cache.

---

## Project Layout

```text
backend/
  app/
    agents/                 # Buyer behavior analyzer, market context, seller coordinator, LLM generator
    api/                    # FastAPI routes and Pydantic schemas
    core/                   # Settings, logging, admin key auth, secret stripping
    database/               # SQLAlchemy models and SQLite/Postgres engine setup
    game_theory/            # Utility, payoff, Nash bargaining, sequential curves
    negotiation/            # Engine, pricing math, floor-price validator, session manager
    rag/                    # Loaders, splitter, dense/sparse retrievers, RRF, reranker, pipeline
    reinforcement_learning/ # Env, state discretization, reward shaping, Q-learning, policy loader
  data/
    knowledge_base/         # Product catalog, FAQ, market notes, seller policies
    models/                 # Trained Q-policy JSON and evaluation output
  scripts/                  # Document ingestion, RL training, and evaluation CLIs
  tests/                    # Pytest suite (42 tests)
frontend/
  src/
    api/                    # Typed Axios client
    pages/                  # Home, Marketplace, Product Details, Negotiation, Results, Analytics
    styles/theme.css        # Central CSS theme tokens
scripts/                    # Local demo bootstrap and launcher
docs/architecture.md        # Detailed system design notes
```

---

## Tests & Benchmarks

Run the test suites:
```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -v
npm --prefix frontend test
npm --prefix frontend run build
```

Run the strategy and retrieval benchmarks:
```powershell
.\.venv\Scripts\python.exe backend/scripts/evaluate_agent.py --episodes-per-seed 100
.\.venv\Scripts\python.exe backend/scripts/evaluate_rag.py
```

Latest recorded runs (5 seeds x 100 episodes per strategy, 4 buyer personas):

| Strategy | Success Rate | Avg Profit ($) | Avg Price ($) | Avg Rounds |
|---|---:|---:|---:|---:|
| `fixed_price` | 3.80% | 41.64 | 4,460.21 | 6.68 |
| `rule_based` | 95.40% | 430.17 | 3,902.89 | 4.56 |
| `game_theory` | 90.40% | 487.76 | 4,045.83 | 5.33 |
| `rl` | 93.80% | 397.90 | 3,850.79 | 4.44 |

---

## Theme Toggle

The UI defaults to a slate dark palette. All theme colors live in `frontend/src/styles/theme.css`. To switch to the cyberpunk palette, add `data-theme="cyberpunk"` to the `<html>` tag in `frontend/index.html`.

---

## Docker (PostgreSQL + pgvector)

If you want to run with PostgreSQL and `pgvector` instead of SQLite:
```powershell
copy .env.example .env
docker compose up --build
```
