# Proposed implementation plan

Evaluation only — freeze commercial fixtures, compare structured Nash with parser controls, then compare the same agentic strategy with local model extraction and a separate model-only proposer. [Control results and interface](NEGOTIATION_ABLATION.md) are available. Model comparison deferred by user direction.

## Account access decision

The user selected C and developer-only analytics, referring to HA-009. The matching open register item was HA-003. Apply this matrix locally.

| Access | Guest | Buyer | Developer |
|---|---|---|---|
| Public catalog, graph, topology and simulated Strategy Lab | Yes | Yes | Yes |
| Start or submit an offer | No | Own only | Own only |
| List, history, summary and buyer trace | No | Own only | All, including legacy |
| Developer trace and session/platform analytics | No | No | Yes |
| Administrative ingestion | Existing separate admin key required for everyone | Same | Same |

Use additive tables, local account credentials, buyer-only registration, operator-provisioned developers and expiring opaque sessions. No hosted DB or identity settings are changed by this local implementation.

HA-001 approved on 20 December 2026. Scope follows the supplied protocol and repository.

**20 December status** — P0 safeguards and public response regressions verified. P1–P2 implemented and evaluated. P3 local desktop, mobile menu, keyboard, fallback and history checks passed. P4 recorded in PROGRESS.md. HA-003 implemented locally. CI execution on GitHub and deployment remain outside this authorization.

| Order | Work | Acceptance evidence |
|---|---|---|
| P0 · Safe baseline | Add isolated startup and test settings, prevent accidental hosted writes and protect the active policy. Add regression tests for buyer-visible fields, trace, analytics and history. Document public-demo versus private-session assumptions. | Offline tests pass with remote integrations disabled. Policy hash unchanged. Record access decisions before changing authentication. |
| P1 · Reproducible learning | Add a separate output directory and fail on active-path collisions. Parameterize benchmark policy input. Add Double Q alongside existing Q-learning. | Unit tests cover valid actions, terminal updates, seeded table selection, cross-table targets, persistence, reload, unseen-state fallback and legacy compatibility. |
| P2 · Controlled evaluation | Time a 20-episode smoke run per trainer. Check finite values, deterministic replay, artifact reload and unchanged active file before scaling. Start with 500 episodes per seed only if timing permits. | Save experiment metadata, timings, policy hashes and comparisons under an ignored experiment directory. No automatic activation. |
| P3 · Integration and UI | Exercise offline graph fallback and retrieval fixtures, verify INR labels and amount parsing, start isolated API and UI in CI, make stable browser tests required. Check keyboard and mobile behavior. | Browser journey covers marketplace, offer, history and role displays. Simulated outages show fallback. Record actual connected checks separately. |
| P4 · Handoff | Reconcile README, reports and operational guidance. Repeat baseline checks and update all audit documents. | Publish a local comparison with limitations and outstanding human actions. Leave all Git operations for separate authorization. |

## Experiment design

Use matching training seeds 42, 43 and 44 for both algorithms, equal interaction budgets, the same environment, personas, state encoder, valid actions, reward, exploration schedule and round limit. Log actual steps. Double Q selects the next action with the updated table and evaluates it with the other. Use combined estimates at inference and record the export format.

Evaluate frozen policies on paired held-out scenarios with seeds 101, 202 and 303, initially 25 episodes per seed and strategy. Persist starting conditions to check pairing across divergent trajectories. Include the current artifact and rule baseline as references. Record reward, agreement, seller profit in documented units, rounds, learned-action coverage, fallback, violations, leakage and elapsed time. Report paired differences and uncertainty with the seed count. Treat three seeds as preliminary. Require zero observed safety violations and compatibility before considering any replacement.

Approval covers ordinary local work. A new identity architecture, sensitive configuration, paid calls, destructive actions and publication remain separate decisions. Aura availability does not block the offline phases.


## Local business prototype

Business implementation is isolated in backend/app/business and frontend/src/features/business.
See docs/BUSINESS_LOCAL.md (from repository root) for commands, policy assumptions and pending integration.
Synthetic ledger, commercial previews, authorized API factory and local stdio MCP are implemented.
Shared authentication and routing remain owned by AGY. The production business placeholder is unchanged.
No production migration, Git staging, commit, push or deployment was performed.
