# Initial technical audit · 19–20 December 2026 IST

The [ablation](NEGOTIATION_ABLATION.md) found that a total misread as unit price can survive seller validation. The offline graph uses a deterministic intent classifier. AGY_CONTEXT.md was absent locally and from upstream main 11ed185, animations 21d62b2 and the authorize gitlink. No teammate implementation was assumed.

**Follow-up, 20 December.** The findings below describe the baseline. Aura DNS and authenticated RETURN 1 succeeded. Render returned HTTP 200 with neo4j_connected true and neo4j_auradb. Double Q-learning, output protection, disposable startup, paired experiments and browser coverage are now implemented. CI browser failures are blocking in the local workflow definition. See PROGRESS.md for results.

**Account changes, local only.** The API resolves roles from stored accounts, hashes passwords with Argon2id and stores digests of random eight-hour bearer tokens. Registration accepts buyers only. Login and registration share a per-process, per-client limit of 20 attempts per minute. Parallel workers do not share counters. The browser keeps credentials in memory for the tab and clears protected views on sign-out or a rejected token. Reloading drops the client token without revoking it on the server. No account recovery, hosted developer enrollment, distributed rate limiting or live deployment has been implemented. Use synthetic data for local verification. The hosted version has not received these changes.

Scope covers the working tree at 35f7bb1, including local changes. The historical .ai-workspace checklist and Git history describe earlier work. Individual authorship by Antigravity cannot be established from the files alone.

## What exists

The earlier stages have working code for deterministic pricing, optimistic concurrency, idempotency, LangGraph supervision, adaptive memory, hybrid GraphRAG, provider routing, React screens and multi-seed simulation. The local INR formatting and parsing work extends both application layers and tests. See CODEBASE_MAP.md for entry points and PROGRESS.md for measured results.

## Service evidence

Root .env is ignored and has provider keys, remote PostgreSQL, Aura settings and online LLM mode. These checks are point-in-time observations. Local and deployed settings may differ. No generated completions, training jobs or deployments were requested. Account plans, remaining quotas and bills are unknown. Treat all hosted use as potentially metered.

| Service and purpose | Requirement and fallback | Configuration and observed connection | Cost exposure and action |
|---|---|---|---|
| PostgreSQL persistence | A database is required. SQLite works locally. | DATABASE_URL set. Read-only SELECT returned 1. | Hosted compute/storage possible. No setup needed. |
| pgvector dense search | Required for Postgres vector path. SQLite uses NumPy. | pg_extension confirmed vector installed. Index and query quality untested. | Uses DB resources. No separate action. |
| Neo4j Aura graph traversal | Optional. NetworkX snapshot available. | NEO4J_URI and credentials present. Driver ServiceUnavailable. Local DNS error 11001. Render also reported disconnected. Authentication untested. | Plan-dependent. HA-002. |
| Gemini runtime and dataset | Optional. Groq and deterministic fallback. | GEMINI_API_KEY present. Model list HTTP 200. | Generation may be metered. No setup requested. |
| Groq runtime and dataset | Optional. Deterministic fallback. | GROQ_API_KEY present. Model list HTTP 200. | Generation may be metered. No setup requested. |
| Adaption Labs dataset generation | Optional. Gemini, Groq or deterministic fallback. | ADAPTION_API_KEY present. Model list HTTP 200. | Generation may be metered. No setup requested. |
| GitHub origin and Actions | Optional for local work. Local Git and tests suffice. | origin configured. Public web request redirected with 301. Repository access, CI and write permissions unverified. | CI minutes may be metered. No publishing requested. |
| Vercel UI | Optional. Vite locally. | README deployment returned HTTP 200. frontend/vercel.json exists. VITE_API_BASE_URL binding unverified. | Hosting and bandwidth possible. No action. |
| Render API | Optional. FastAPI locally. | README /api/health returned 200, DB connected, 27 chunks, trained policy flag true, Neo4j false. | Hosting possible. No action. |

Model listings do not verify model-specific generation, output schemas or quota. The health handler bases overall status on DB connectivity and provider flags on configuration. It cannot certify end-to-end readiness.

## Prioritized findings

1. **Access boundaries.** In api/routes/negotiations.py the trace role is a query choice. RoleContext is local state. Session listing, history and analytics lack a caller ownership check at the route layer. Sanitization and admin key checks exist, but a shared deployment needs an explicit visibility model. No external session data was inspected.
2. **Writes during startup and training.** main.py initializes schema and seeds the configured DB. database/db.py can create extensions and indexes. train_rl.py defaults to settings.RL_POLICY_PATH. benchmark_suite.py uses a fixed artifact path for canonical cases. Protect both DB and policy before experiments.
3. **Evaluation validity.** q_learning.py uses a single table and max bootstrap. No Double Q trainer found. rl_agent.py falls back for unseen states. Track coverage to distinguish learned behavior from rules. The stored policy reports 6,000 episodes. Stage 7 still prints dollar signs alongside ongoing INR changes. Currency units require explicit provenance.
4. **Integration coverage.** CI runs Playwright with continue-on-error and no server startup in the frontend job. The spec expects a running UI. Real browser flows, accessibility, mobile layout, live generation, graph traversal and full PostgreSQL retrieval remain unverified. Cached RAG reports are historical.
5. **Operational limits.** CreditGuard tracks process-local usage. Multiple workers or restarts need separate accounting before relying on it as a spending cap. Keep offline mode for routine verification.


## Local business prototype

Business implementation is isolated in backend/app/business and frontend/src/features/business.
See docs/BUSINESS_LOCAL.md (from repository root) for commands, policy assumptions and pending integration.
Synthetic ledger, commercial previews, authorized API factory and local stdio MCP are implemented.
Shared authentication and routing remain owned by AGY. The production business placeholder is unchanged.
No production migration, Git staging, commit, push or deployment was performed.
