# Black Market AI

A marketplace negotiation simulator where buyers haggle with an AI seller. Pricing decisions combine game theory and a Q-learning policy, product Q&A is grounded with hybrid RAG, and a deterministic validator enforces floor margins on every turn.

## Stack

- **Frontend:** React, TypeScript, Vite, Tailwind CSS, Recharts, Axios
- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy
- **Database:** SQLite (local), PostgreSQL + `pgvector` + Full-Text Search (Docker)
- **RAG & RL:** `sentence-transformers` (`all-MiniLM-L6-v2`, `ms-marco-MiniLM-L-6-v2`), Okapi BM25, Reciprocal Rank Fusion, Gemini (`google-genai`), NumPy Q-learning

## Setup & Run

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm --prefix frontend install
```

Start on Windows:
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run_demo.ps1
```

Or run backend and frontend separately:
```powershell
# Backend
.\.venv\Scripts\python.exe scripts/bootstrap_demo.py
$env:PREWARM_RAG_MODELS="true"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000

# Frontend
npm --prefix frontend run dev
```

Frontend runs at `http://localhost:5173` and API docs at `http://127.0.0.1:8000/docs`.

*(Optional)* Copy `.env.example` to `.env` and set `GEMINI_API_KEY` for live LLM responses.

## Structure

```text
backend/
  app/
    agents/
    api/
    core/
    database/
    game_theory/
    negotiation/
    rag/
    reinforcement_learning/
  data/
    knowledge_base/
    models/
  scripts/
  tests/
frontend/
  src/
    api/
    components/
    pages/
    styles/theme.css
scripts/
docs/architecture.md
```

## Tests & Benchmarks

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -v
npm --prefix frontend test
npm --prefix frontend run build
```

Strategy benchmark (`evaluate_agent.py`, 5 seeds x 100 episodes per strategy):

| Strategy | Success Rate | Avg Profit ($) | Avg Price ($) | Avg Rounds |
|---|---:|---:|---:|---:|
| `fixed_price` | 3.80% | 41.64 | 4,460.21 | 6.68 |
| `rule_based` | 95.40% | 430.17 | 3,902.89 | 4.56 |
| `game_theory` | 90.40% | 487.76 | 4,045.83 | 5.33 |
| `rl` | 93.80% | 397.90 | 3,850.79 | 4.44 |

## Docker (PostgreSQL + pgvector)

```powershell
copy .env.example .env
docker compose up --build
```
