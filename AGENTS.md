# ARTHA AI working agreement

HA-003 selected authenticated accounts and developer-only analytics. Preserve the matrix in docs/codex/IMPLEMENTATION_PLAN.md. Run local sessions from backend with python -m scripts.offline. Never provision a hosted account or alter hosted credentials without authorization.

Start with docs/codex/PROGRESS.md, HUMAN_ACTIONS.md and IMPLEMENTATION_PLAN.md. Check the working tree and preserve existing edits, including untracked files. HA-001 was approved on 20 December 2026. HA-002 was verified. Use backend/scripts/offline.py for disposable startup. Never assume a client-selected role proves identity.

After approval, proceed independently on routine local implementation, fixes, tests, bounded experiments and documentation. Ask for major architecture decisions, material ambiguities, security-sensitive changes, external setup, spending or substantial credits, destructive migrations and important deletions. Continue independent work while waiting.

Keep work local. Obtain explicit permission separately for staging, commits, pushes, branch creation or switching, PRs, remotes, visibility, deployment and destructive Git operations. Before a commit show included files, changes, test results, unresolved issues and proposed message. Never include secrets, private environment files or sensitive artifacts. Commit permission does not authorize a push.

Never print credentials or request them in chat. Use ignored local configuration or a secret manager. Inspect effective settings before startup. The API initializes schema and seeds data. Use isolated SQLite, offline LLMs and a local graph for routine tests. Keep financial decisions deterministic and validator-controlled.

Time a small local smoke run first. Verify correctness before scaling. Store experiments separately from the active policy, compare Q-learning and Double Q-learning reproducibly, and never automatically activate experimental weights.

Keep this guide and all five docs/codex files current. At each phase record implementation, changed files, tests and actual outcomes, training/evaluation, preserved behavior, limitations, pending actions, next tasks and Git status. Group independent human requests using the HA-001 format in HUMAN_ACTIONS.md. Record evidence before marking Verified.

Business prototype runs only through the isolated local harness in docs/BUSINESS_LOCAL.md. Preserve AGY auth/shared route ownership and enforce company membership independently of developer role.
