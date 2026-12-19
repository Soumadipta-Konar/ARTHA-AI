# AGENTS.md — ARTHA AI Agent Guide & Engineering Context

## 1. Project Overview
**ARTHA-AI** is an evidence-grounded multi-agent strategic negotiation platform combining:
- Conditional LangGraph supervisor orchestration (`backend/app/agents/graph.py`).
- Hybrid GraphRAG (`pgvector` dense search + PostgreSQL GIN FTS sparse search + RRF + Neo4j AuraDB 2-hop AuraDB graph traversal).
- Asymmetric Nash Game Theory & tabular Q-learning (`backend/app/reinforcement_learning/`).
- Hard deterministic financial guardrails (`DecisionValidator` / "Zero LLM Math").
- Role-separated multi-provider LLM routing (Gemini / Groq for interactive chat; Adaption Labs isolated for offline synthetic generation).

## 2. Core Architectural Invariants
1. **Deterministic Financial Authority ("Zero LLM Math"):** No LLM decides prices or concessions. `DecisionValidator` and strategic policies lock `ValidatedDecision` *before* natural-language generation. Post-generation audits reject any price drift (`validation_overridden=True`).
2. **Confidentiality Isolation:** Seller secrets (`min_acceptable_price`, `cost_basis`, `target_price`, `max_concession_per_turn`, `allow_bluffing`) reside strictly server-side and are stripped by `sanitize_seller_secrets()` and role-filtered traces (`?role=buyer`).
3. **Conditional Bounded Multi-Agent Routing:** LangGraph supervisor skips retrieval on pure counteroffers, triggers Hybrid GraphRAG only for spec/warranty/alternative queries, and bounds execution via iteration and timeout caps.
4. **Role-Separated LLM Routing:** Live queries route **Gemini → Groq → Deterministic Fallback**; synthetic dataset generation routes **Adaption Labs → Gemini → Groq**.

## 3. Tech Stack
- **Backend:** FastAPI, Python 3.11+, SQLAlchemy, PostgreSQL / Supabase (`pgvector`), Neo4j AuraDB (with local NetworkX snapshot fallback), LangGraph.
- **Frontend:** React 18, TypeScript, Tailwind CSS, Vite, Cytoscape.js (Knowledge Graph Explorer), React Flow (`@xyflow/react` - Agent Observatory), Recharts (Strategy Lab & Analytics).
- **Testing & CI:** Pytest (72 tests passing), Vitest (5 tests passing), TypeScript typecheck, Vite build, Stage 7 multi-seed benchmark suite (15/15 canonical scenarios).

## 4. Operational Protocols & Safety
- **Strict Change Control:** All modifications to the codebase or documentation must be presented as a proposed **diff** for developer review. No edit, file creation, or system change shall be made permanent without explicit developer agreement after viewing the proposed diff.
- **Context Continuity:** Before performing any task, agents must read `AGENTS.md` and `HANDOFF.md` to ensure design consistency and update `HANDOFF.md` upon task completion.
- **Financial Integrity:** Any change affecting `DecisionValidator`, pricing strategies, or reward functions must be verified against the Stage 7 benchmark suite (15 canonical scenarios).
