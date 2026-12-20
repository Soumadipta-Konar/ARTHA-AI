## Negotiation ablation · local evaluation

Added backend/scripts/{ablation_cases,ablation_model,negotiation_ablation}.py, NEGOTIATION_ABLATION.md and ablation-results.csv. Updated the Codex handoff documents. The 0.084 s smoke preceded two final 14-case runs with 42 matching non-timing rows. See [results and limits](NEGOTIATION_ABLATION.md). Model arms await an existing checkpoint. No training, production code changes, spending or publication. Working on animations/page-backgrounds at ddb0717 with pre-existing snapshot, frontend deletions and untracked archives/lockfile preserved. Nothing staged.

# Phase 0 · Initial audit · 19–20 December 2026 IST

## Publication preparation - 20 December 2026

User approved staging the 70 changes, committing locally and publishing the project snapshot to Soumadipta-Konar/ARTHA-AI on main. Preserve the destination LICENSE and initial commit f765a7d. Keep develop/artha_agentic and its NegotiatingAI origin unchanged in configuration. The local checks below are the latest recorded results. No additional training or hosted setup. Verify the published tree against the local commit and destination license after push.

## Latest handoff · 20 December · HA-003 complete locally

The user referenced HA-009 and chose C with developer-only analytics. The only matching decision was HA-003. The implementation plan records the matrix. No open local actions.

- Added backend/app/api/routes/auth.py, scripts/create_developer.py, tests/accounts.py and tests/test_access.py. Updated requirements, main, DB engine and models, negotiation routes, schemas, engine, session manager, offline startup and API tests. Argon2 credentials and expiring login tokens use additive tables. Ownership is written alongside a new session. No ownership is inferred for prior records.
- Added frontend/src/pages/LoginPage.tsx and updated RoleContext, App, Navbar, API types, marketplace, product detail, arena, observatory, home, App tests, Playwright config and smoke spec. Guests can browse. The developer role comes from the API. Buyers retain their own offers and history. Developers can read other sessions without submitting offers for them. Both analytics endpoints are developer-only.
- Pytest passed 82 tests in 33.10 s. Vitest passed six in 3.60 s. TypeScript passed. Vite built in 8.33 s. The first browser run found an ambiguous Analytics link. After selecting the exact navigation link both Chrome tests passed, including a final run in 27.0 s. Verified authorization, role injection rejection, separate accounts, expired and revoked tokens, rate limiting and read-only legacy access locally.
- No new RL training or evaluation. Active policy and graph hashes stayed unchanged. The public catalog, simulated Strategy Lab and separate admin key remain available. No hosted provisioning, migration, deploy or external publication. No real developer account was created. Recovery and multi-worker login throttling remain outside the local implementation.
- Branch develop/artha_agentic has 53 modified and 17 untracked files including prior changes. Nothing staged. Review hosted identity provisioning and operational limits before a separately authorized release.

## Historical phase 0 record

**State** — Awaiting HA-001. Local documentation only. Added AGENTS.md and docs/codex/{CODEBASE_MAP,TECHNICAL_AUDIT,IMPLEMENTATION_PLAN,HUMAN_ACTIONS,PROGRESS}.md. No application edits, model training, policy activation, database migration, staging, commits, pushes or deployments.

**Git baseline** — develop/artha_agentic at 35f7bb1 tracking origin/develop/artha_agentic. Initially 27 unstaged tracked modifications across README, backend, tests, graph snapshot and frontend, plus untracked backend/app/core/currency.py and backend/tests/test_currency.py. Preserve these. Six new documentation files bring the expected untracked total to eight. Scratch outputs are ignored under .venv.

| Fresh local check | Result |
|---|---|
| Isolated backend copy with offline settings and SQLite | 74 passed in 33.72 s |
| Vitest | 6 passed in one file, 3.50 s |
| TypeScript --noEmit | Exit 0 |
| Vite production build to scratch output | Passed in 9.90 s |
| Stage 7, 8 episodes per seed, seeds 101/202/303 | 15/15 canonical scenarios, zero flagged violations or leaks, zero reported violations across six strategies |

The sandbox initially blocked Python and esbuild. The permitted local retries passed. The scratch copy excluded live DB files and private configuration. The inaccessible pytest cache was unnecessary.

| Strategy | Agreement | Mean seller profit in simulator units |
|---|---:|---:|
| Fixed | 0% | 0.00 |
| Rules | 95.83% | 452.97 |
| Game theory | 87.50% | 454.01 |
| Q-learning route | 87.50% | 328.01 |
| Hybrid | 87.50% | 328.01 |
| Agentic | 91.67% | 473.79 |

These are small smoke samples with potential fallback. No new training duration or Double Q comparison exists. Browser E2E and live model generation were not run. See TECHNICAL_AUDIT.md for service probes. HA-002 is optional for Aura recovery. Next after HA-001, establish P0 safeguards and review the intended access model before any security changes.
2026-12-20 — User approved HA-001 and reported HA-002 ready. P0 authorized.

## P0–P4 local handoff · 20 December 2026

**P0.** Verified HA-002 by DNS, read-only RETURN 1 and Render HTTP 200 with neo4j_connected true. Added backend/scripts/offline.py, updated tests/conftest.py and tests/test_stage6_api.py. Covered history, analytics, trace and invalid roles. The first in-place admin ingestion test regenerated the tracked graph snapshot. The audit copy agreed after normalizing knowledge-base source directories. No pre-test digest was captured for that snapshot. Subsequent tests used a disposable copy and the workspace digest stayed stable.

**P1.** Updated reinforcement_learning/{q_learning,policy,benchmark,benchmark_suite}.py, backend/scripts/{train_rl,run_stage7_benchmark}.py, scripts/bootstrap_demo.py and .gitignore. Added tests/test_experiments.py. Double Q uses independent table selection and cross-table targets, with mean values for legacy inference. CLI training uses exclusive output and no DB writes. Missing active policies retain rule fallback. Stage 7 checks grouped INR and fails on reported violations.

**P2.** Added backend/scripts/compare_rl.py. Seed 42 smoke training took 0.0213 s for Q and 0.0070 s for Double Q over 20 episodes each. Both took 77 steps, reproduced on replay, reloaded and passed all scenarios. Full runs used 500 episodes per training seed and 75 identical held-out starts per candidate. Timings exclude evaluation.

| Route | Training seconds for 42, 43, 44 | Steps | Reward | Agreement | Profit per episode | Rounds | Mean policy coverage |
|---|---|---|---:|---:|---:|---:|---:|
| Q | 0.2130, 0.2522, 0.2238 | 1906, 1897, 1935 | 0.7293 | 90.67% | 305.17 | 4.12 | 91.59% |
| Double Q | 0.2080, 0.2954, 0.3176 | 1881, 1896, 1936 | 0.7029 | 92.00% | 277.81 | 4.01 | 91.42% |
| Existing policy | Reference | — | 0.9798 | 92.00% | 423.98 | 4.53 | 99.71% |
| Rules | Reference | — | 1.0243 | 94.67% | 438.16 | 4.56 | — |

Profit measures surplus above the simulated floor, zero on failure. Double Q minus Q mean profit was −27.36 units (sample SD 27.49), reward −0.0264 (SD 0.0540), agreement +1.33 points (SD 1.33). Three training seeds and one held-out set are preliminary. Episode budgets matched, step counts varied. The older policy had 6,000 training episodes. Q used 78 fallback turns in aggregate, Double Q used 77. All six candidates passed 15/15 canonical checks each, with no flagged leaks or violations. Two full runs had identical artifact hashes and paired differences. No activation. Active SHA-256 remained e3a9f800653258fd24a172059bf061a2601501fb9bdcdb30b0e0813d082ec0d9.

Local reports under backend/experiments are 6bd30c87138e4258bba083f1b7e78425/report.json (smoke) and 161c690762ad45b88d4c74c8369ca148/report.json (final).

**P3.** Updated frontend/package.json, package-lock.json, e2e/smoke.spec.ts and .github/workflows/ci.yml. Added frontend/playwright.config.ts. Disposable servers cover desktop negotiation, role display, history chart and mobile keyboard navigation. Existing fallback tests cover graph outages. Final local runs passed 80 pytest checks in 29.80 s, 6 Vitest checks in 4.06 s, TypeScript, Vite in 9.84 s, 2 Chrome tests in 27.5 s and Stage 7 at 8 episodes per seed with 15/15 and zero flagged violations or leaks. Hosted CI, full accessibility review and live LLM generation remain unverified.

**P4.** Updated README, AGENTS and all five codex documents. Branch develop/artha_agentic, 39 modified and 12 untracked files including pre-existing work, nothing staged. No publication. Next decision is HA-003. Keep the existing policy pending broader evaluation.


## Local business prototype

Business implementation is isolated in backend/app/business and frontend/src/features/business.
See docs/BUSINESS_LOCAL.md (from repository root) for commands, policy assumptions and pending integration.
Synthetic ledger, commercial previews, authorized API factory and local stdio MCP are implemented.
Shared authentication and routing remain owned by AGY. The production business placeholder is unchanged.
No production migration, Git staging, commit, push or deployment was performed.
