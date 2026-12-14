# BLACK MARKET AI

Enterprise-grade **Hybrid RAG + Game Theory + Reinforcement Learning** marketplace negotiation simulation platform.

## Architecture
See [docs/architecture.md](docs/architecture.md) for the complete system specification, Hybrid RAG workflow, Game Theory models, RL Q-learning design, database schema, and API contracts.

---

## Quick Start (Local Hackathon Demo — Windows)

Everything is pre-configured to run locally with **SQLite** (no Docker or external PostgreSQL installation required).

### Option A: One-Command Launcher
From the repository root in PowerShell:
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run_demo.ps1
```
This automatically:
1. Initializes `black_market_dev.db` and seeds the 6 products (`scripts/bootstrap_demo.py`).
2. Verifies the trained Q-learning policy (`backend/data/models/q_policy.json`).
3. Ensures Hybrid RAG knowledge documents are indexed (`27` chunks).
4. Starts the FastAPI backend on `http://127.0.0.1:8000` (with `PREWARM_RAG_MODELS=true`).
5. Starts the React + Vite frontend on `http://localhost:5173`.

Open **`http://localhost:5173`** in your browser.

### Option B: Two-Terminal Manual Launch
**Terminal 1 — Backend API:**
```powershell
.\.venv\Scripts\python.exe scripts/bootstrap_demo.py
$env:PREWARM_RAG_MODELS="true"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

**Terminal 2 — Frontend UI:**
```powershell
npm --prefix frontend run dev
```

Open **`http://localhost:5173`** (Vite proxies `/api/*` directly to `http://localhost:8000`).

---

## Optional Configuration

### Enable Live Gemini Responses
Copy `.env.example` to `.env` and add your Gemini API key:
```env
GEMINI_API_KEY=your_gemini_api_key_here
```
Without a `GEMINI_API_KEY`, the `ResponseGenerator` uses a deterministic template fallback that stays 100% locked to the engine's validated price and Hybrid RAG facts.

### Switch UI Theme (Clean Slate vs. Cyberpunk)
The UI defaults to a clean **Slate Studio** palette. To switch to the **Cyberpunk** theme, edit `frontend/index.html` line 2:
```html
<html lang="en" data-theme="cyberpunk">
```
All color tokens are centralized in `frontend/src/styles/theme.css`.

---

## Running Tests & Evaluations

```powershell
# Backend test suite (42 tests)
.\.venv\Scripts\python.exe -m pytest backend/tests -v

# Frontend test suite (4 tests) & production build
npm --prefix frontend test
npm --prefix frontend run build

# Multi-seed, multi-persona seller strategy benchmark (5 seeds x 100 episodes)
.\.venv\Scripts\python.exe backend/scripts/evaluate_agent.py --episodes-per-seed 100 --save

# Hybrid RAG retrieval benchmark (Recall@3, Precision@3, MRR)
.\.venv\Scripts\python.exe backend/scripts/evaluate_rag.py
```

---

## Optional Production Stack (PostgreSQL + pgvector + Docker)
```powershell
copy .env.example .env
docker compose up --build
```
The SQLAlchemy ORM (`backend/app/database/models.py`) and retrievers (`dense_retriever.py`, `sparse_retriever.py`) automatically use PostgreSQL `pgvector` cosine distance and `TSVECTOR` Full-Text Search when `DATABASE_URL` points to PostgreSQL.
