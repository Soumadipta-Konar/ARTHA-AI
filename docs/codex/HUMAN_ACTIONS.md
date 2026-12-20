# Human action register

HA-004 · Optional local instruction checkpoint for [ablation](NEGOTIATION_ABLATION.md). Dependency B/C only. Deferred by user decision to use existing resources and leave model results pending. No downloads or paid calls authorized. Verification requires measured model rows with usage and checkpoint hashes.

Updated 20 December 2026 IST. No new accounts or keys are requested.

| ID | Required human action | Priority | Dependency | Status | Verification |
|---|---|---|---|---|---|
| HA-001 | Approve or revise the initial plan | Blocking | Implementation | Verified | User approval recorded in PROGRESS.md |
| HA-002 | Check existing Aura instance | Optional | Live Neo4j validation | Verified | 20 Dec DNS resolved, RETURN 1 succeeded, Render HTTP 200 reported neo4j_connected true and neo4j_auradb |
| HA-003 | Choose session visibility | Required | Account access | Verified | User selected C and developer-only analytics. Two buyers and a developer tested with separate clients. |

The response cited HA-009. No HA-009 was registered, and C plus developer-only analytics uniquely matches HA-003. See the matrix in IMPLEMENTATION_PLAN.md. No open human actions for local verification. No hosted provisioning or publication was authorized.


## Local business prototype

Business implementation is isolated in backend/app/business and frontend/src/features/business.
See docs/BUSINESS_LOCAL.md (from repository root) for commands, policy assumptions and pending integration.
Synthetic ledger, commercial previews, authorized API factory and local stdio MCP are implemented.
Shared authentication and routing remain owned by AGY. The production business placeholder is unchanged.
No production migration, Git staging, commit, push or deployment was performed.
