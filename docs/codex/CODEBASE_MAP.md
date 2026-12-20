# ARTHA AI codebase map

The [commercial ablation](NEGOTIATION_ABLATION.md) uses backend/scripts/negotiation_ablation.py, ablation_cases.py and ablation_model.py. Fixture and adapter ownership stays within evaluation.

Paths below are relative to the repository root. Start with README.md for the demo, docs/architecture.md and docs/graphrag_ontology.md for design, and the local .ai-workspace checklist for historical intent. Use TECHNICAL_AUDIT.md for current evidence.

## Follow an offer

1. frontend/src/App.tsx routes the marketplace and product detail pages to the arena. NegotiationPage.tsx calls api/client.ts using types/api.ts. LoginPage.tsx and RoleContext.tsx manage sign-in, expiry and sign-out. Results and Analytics are developer routes. GraphExplorer, Observatory and StrategyLab provide separate inspection views.
2. backend/app/main.py mounts /api, handles trace IDs and errors, initializes the database, seeds products and optionally warms models. core/config.py reads root .env. api/dependencies.py wires shared models, graph, provider router and policy.
3. api/routes/negotiations.py handles starts, offers, history, traces and analytics. negotiation/negotiation_engine.py checks idempotency and validates decisions. session_manager.py commits turn data with an active-state and version check. database/models.py defines persistence.
4. agents/graph.py builds the LangGraph workflow from memory, intent/risk, supervision, planned tools, evidence checks, strategy and finalization. agents/adaptive_strategy.py combines signals. game_theory/ and negotiation/ provide bargaining and pricing logic. decision_validator.py guards the outcome. agents/response_generator.py handles text.
5. rag/ combines dense and sparse retrieval, reciprocal rank fusion and reranking. graph/ holds ontology, ingestion, Cypher and the local snapshot index. llm/router.py separates negotiation from synthetic data and llm/guard.py tracks budgets.

## Other entry points

backend/app/api/routes/auth.py handles registration, login, logout, developer checks and session access. database/models.py adds Account, LoginSession and SessionOwner tables. The session manager writes ownership in the session transaction. tests/test_access.py exercises independent clients. scripts/create_developer.py prompts for an operator-created developer on initialized SQLite only. scripts/offline.py --developer offers the same prompt inside a disposable database. Do not place passwords in command arguments.

| Area | Start here |
|---|---|
| API inspection | backend/app/api/routes/{products,health,graph,observatory,admin}.py and api/schemas/ |
| Data | backend/data/knowledge_base, services/seed_service.py, backend/scripts/ingest_documents.py, ingest_graph.py and rebuild_vector_store.py |
| Learning | backend/app/reinforcement_learning/{environment,state,actions,reward,q_learning,policy,rl_agent}.py and backend/scripts/train_rl.py |
| Evaluation | benchmark.py simulates strategies. benchmark_suite.py adds canonical scenarios. backend/scripts/evaluate_agent.py, evaluate_rag.py and run_stage7_benchmark.py produce reports. backend/data/models contains tracked artifacts. |
| Tests | backend/tests including stage-specific suites, frontend/src/App.test.tsx and frontend/e2e/smoke.spec.ts |
| Operations | scripts/bootstrap_demo.py, scripts/run_dev.py, docker-compose.yml, both Dockerfiles, frontend/vercel.json and .github/workflows/ci.yml |

## Reproduce the offline checks

From backend with the virtual environment active, use `python -m scripts.offline` for a disposable API on 127.0.0.1 port 8017. Pytest configures its own scratch database and snapshot. For a cold environment cache the configured public embedding weights before offline retrieval tests. From frontend run `npx playwright test` with Python on PATH and Chromium installed. The suite starts both servers itself. Use ARTHA_BROWSER_CHANNEL=chrome for installed Chrome.

From backend run `python -m scripts.compare_rl` first and inspect the smoke results. Then use `python -m scripts.compare_rl --full` for the 500-episode runs. Each command prints its own directory under backend/experiments. report.json records start conditions, timings, policy digests, paired differences and checks. Use `python scripts/run_stage7_benchmark.py --policy PATH` for an individual candidate. Training via scripts/train_rl.py now defaults to a fresh experiment, with optional --algorithm double_q and --output. Bootstrap still writes its configured database and graph. It no longer trains missing policies.

### Original audit method

Use a fresh scratch root with a copy of backend/app, scripts, tests, data and pyproject.toml under backend. Omit private configuration and existing databases. Use an installed backend interpreter, a clean process environment, DATABASE_URL=sqlite:///audit.db, LLM_OFFLINE_MODE=true, PREWARM_RAG_MODELS=false, HF_HUB_OFFLINE=1 and no Neo4j credentials. From that backend run `python -m pytest tests -q` and `python scripts/run_stage7_benchmark.py --episodes-per-seed 8` without --save. From frontend with dependencies installed run `npm run test`, `npx --no-install tsc --noEmit` and `npx --no-install vite build --outDir ../.venv/audit-dist` using a fresh output directory.


## Local business prototype

Business implementation is isolated in backend/app/business and frontend/src/features/business.
See docs/BUSINESS_LOCAL.md (from repository root) for commands, policy assumptions and pending integration.
Synthetic ledger, commercial previews, authorized API factory and local stdio MCP are implemented.
Shared authentication and routing remain owned by AGY. The production business placeholder is unchanged.
No production migration, Git staging, commit, push or deployment was performed.
