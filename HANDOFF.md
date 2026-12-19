# HANDOFF.md — ARTHA AI Handoff & Continuity Guide

> **Purpose:** This document ensures seamless context transfer between coding agents, maintaining full awareness of project requirements, architectural design decisions, code patterns, and pending work items.

---

## 1. Project Context & Lineage
- **Project Name:** ARTHA-AI (Strategic Negotiation Intelligence Platform)
- **Institution:** IIEST Shibpur
- **Team Members:** Soumadipta Konar, Sayandeep Basu, Suvaly Dey, Samriddha Sahu
- **Hackathon Status:** Conceived and registered specifically for the hackathon. Core LangGraph prototype was part of the screening round, while the productionization, Hybrid GraphRAG, Strategy Lab UI, Neo4j integration, and benchmark suites were built during the hackathon sprint.

---

## 2. Key Architectural Design Decisions & Code Patters

### A. The Separation of Concerns (Strategy vs. Verbalization)
- **Financial & Strategic Core:** Pure Python / SQLAlchemy / Game Theory / RL (`backend/app/negotiation/`, `backend/app/agents/adaptive_strategy.py`, `backend/app/reinforcement_learning/`).
- **Verbalization Layer:** Constrained LLM (`backend/app/agents/response_generator.py` using Gemini/Groq via `LLMProviderRouter`) that takes the locked `ValidatedDecision` and verbalizes it.

### B. Conditional Graph Routing (`backend/app/agents/graph.py`)
- The `MultiAgentGraphOrchestrator` inspects incoming buyer messages via `IntentClassifier`.
- **Fast Path:** Pure price offers bypass RAG retrieval entirely and go straight to strategy evaluation.
- **Evidence Path:** Spec or warranty inquiries trigger Hybrid GraphRAG retrieval (`pgvector` + GIN FTS + Neo4j AuraDB).
- **Defense Path:** Prompt injection attempts or lowball/stalling triggers tactical postures (`CREDIBLE_REFUSAL`, `WALKAWAY_WARNING`, `ANCHOR_FIRM`).

### C. Financial Hard Floors (`backend/app/negotiation/decision_validator.py`)
- Every turn passes through `DecisionValidator.validate()`. If any LLM output attempts to go below `min_acceptable_price`, the system overrides it (`was_overridden=True`) and clamps the price to the floor.

---

## 3. Current Project State & Verified Test Status
- **Backend Bytecode Lint:** Passed (`python -m compileall -q app scripts tests`)
- **Backend Test Suite:** 72 passed in `backend/tests/` (`pytest tests -v`)
- **Frontend Quality:** Clean TypeScript compilation (`npx tsc --noEmit`), Vitest unit tests passed (`npm run test`), Vite production build successful (`npm run build`).
- **Stage 7 Benchmark Suite:** 15 / 15 canonical scenarios passed (`0` policy violations, `0` secret leaks).

---

## 4. Pending Tasks & Future Roadmap

### Priority 1: Public Baseline Benchmarking (NegotiationArena / PACT Integration)
- **Objective:** Add an unconstrained LLM baseline agent (`UnconstrainedLLMAgent`) to `backend/app/reinforcement_learning/benchmark_suite.py` to run comparative rollouts against ARTHA-AI across the 15 canonical scenarios.
- **Metrics to Track:** Floor Breach Rate (%), Confidential Secret Leakage Rate (%), Factual Grounding / Bluff Defense success, and Seller Surplus retained.
- **Goal:** Produce a definitive head-to-head comparison chart for pitch decks demonstrating ARTHA-AI's zero-floor-breach guarantee versus traditional unconstrained LLM negotiators.

### Priority 2: Frontend Role Isolation (Buyer View vs. Developer View)
- **Objective:** Fix the UI / state handling so that **Buyer View** and **Developer View** are cleanly distinguishable and strictly isolated in the 3-column negotiation arena (`/negotiate/:sessionId`).
- **Requirements:** 
  - The buyer view must **not** expose knowledge graph facts, RAG document references, internal agent trace telemetry, tactical postures, or opportunity cost metrics.
  - The buyer interface should only display:
    1. Product specifications & marketplace catalog info.
    2. The live chat dialogue / prompt & response window.
    3. The offer timeline/history.
  - Internal reasoning, RAG evidence, and graph facts must remain strictly gated behind **Developer View**.

### Priority 3: UI & Strategy Lab Polish
- Ensure Recharts visualizations in `/strategy-lab` and `/analytics` seamlessly render comparative simulation outputs including the new baseline metrics once implemented.

### Priority 4: Deployment & E2E Testing
- Verify Render backend health (`/api/health`) and Vercel frontend frontend connectivity (`https://artha-ai-neon.vercel.app/`).
- Expand Playwright smoke test coverage (`frontend/e2e/smoke.spec.ts`).

### Priority 5: Infrastructure Evolution (Local LLM Inference)
- **Objective:** Transition the verbalization layer (Gemini/Groq) to local, fine-tuned, small LLMs (e.g., Llama-3-8B or Qwen-2.5-7B via vLLM).
- **Rationale:** Eliminate third-party API costs, reduce latency for real-time negotiations, and ensure enterprise data privacy by keeping all negotiation dialogue and policy data air-gapped within the corporate VPC.
- **Implementation Strategy:** Implement `LocalLLMProvider` in the `LLMProviderRouter` to interface with a local vLLM or Ollama instance, leveraging SFT (Supervised Fine-Tuning) on internal corporate negotiation corpora for specialized tone and domain expertise.
