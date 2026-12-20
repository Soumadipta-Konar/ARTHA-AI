# ARTHA AI | Authentication and workspace handover

**20 December 2026 · Read-only audit.** Start from [ARTHA-AI main at d133782](https://github.com/Soumadipta-Konar/ARTHA-AI/tree/d13378244e05bee1b0c43d93cf719db7b82016bc). Local `develop/artha_agentic` at `72c6185` has the same committed application files. GitHub also has LICENSE. The local checkout tracks a different remote, so use the linked repository.

**Current scope.** Password login, buyer ownership and developer inspection already work in source. Google sign-in, email allowlisting, business accounts, organizations and three independent workspaces are proposed work. Preserve the approved HA-003 access rules below until the owner approves changes. Local development needs no production access.

## Deployment evidence

| Layer | Verified observations |
|---|---|
| Browser | [Primary Vercel app](https://artha-ai-incognito.vercel.app/) serves a React SPA. Its public bundle calls `https://artha-ai-3h7m.onrender.com/api` directly. The marketplace previously rendered six products in Chrome. |
| API | [Render service](https://artha-ai-3h7m.onrender.com) · [Swagger](https://artha-ai-3h7m.onrender.com/docs) · [OpenAPI](https://artha-ai-3h7m.onrender.com/openapi.json). Public schema lists the 20 paths below. [Health](https://artha-ai-3h7m.onrender.com/api/health) reported connected PostgreSQL, six products and connected Neo4j AuraDB. |
| CORS | Render accepted an OPTIONS preflight for GET /api/products with authorization and content-type from `https://artha-ai-incognito.vercel.app` (200, matching origin). The same check from `https://frontend-one-theta-24.vercel.app` returned 400. The older bundle also used the wrong API base. Use the primary URL. |

**Repository configuration.** Vercel root `frontend`, Vite build `npm run build`, output `dist`. Committed `frontend/vercel.json` rewrites SPA navigation to `/index.html`. An **uncommitted local experiment** forces a relative API base and proxies /api through Vercel. It is absent from main. Keep the direct Render base for the current deployment. Render's expected Docker context is `backend`, Dockerfile `backend/Dockerfile`, Python 3.12, Uvicorn on `0.0.0.0`, port from `PORT` or 8000. README deployment URLs are stale.

**Unknown.** No dashboard settings, private environment values, actual deployed commit IDs or live database schema were inspected. README identifies Supabase PostgreSQL 17 with pgvector and a session pooler. Health confirms the dialect only. No Google web client ID appeared in tracked code or the primary public entry bundle. Whether an owner has created one elsewhere is unknown.

## Code map

Paths in the first four rows are under `backend/app/`. The next three are under `frontend/src/`.

| Files | Responsibility |
|---|---|
| `main.py`, `core/config.py`, `core/security.py` | FastAPI >=0.115 (ARTHA API version 0.2.0), Pydantic settings, lifespan, CORS, error handling, trace IDs and independent admin-key check. |
| `api/routes/auth.py`, `database/models.py`, `database/db.py` | Credential validation, login issuance, authorization dependencies, SQLAlchemy 2 models, SQLite/PostgreSQL engines and schema initialization. |
| `api/routes/negotiations.py`, `api/schemas/negotiation.py`, `negotiation/negotiation_engine.py`, `negotiation/session_manager.py` | Authorize reads/writes, sanitize responses, pass authenticated owner into transaction, persist turns and enforce concurrency. Other routers are `health.py`, `products.py`, `graph.py`, `observatory.py` and `admin.py`. |
| `agents/`, `llm/`, `rag/`, `graph/`, `game_theory/`, `reinforcement_learning/`, `services/` | LangGraph negotiation, provider routing, hybrid retrieval, graph fallback, pricing strategies, policies and catalog seeding. Fixtures and models live in `backend/data/`. |
| `api/client.ts`, `types/api.ts`, `context/RoleContext.tsx` | Axios singleton with 90s timeout, ViewerRole and response contracts, in-memory identity and bearer lifecycle. |
| `App.tsx`, `components/Navbar.tsx`, `pages/LoginPage.tsx` | React 18, TypeScript, React Router 6, Tailwind and Vite 6. Login/register form, navigation and route gates. Add workspace entry points here. |
| `pages/` | Home, Marketplace, ProductDetail and Observatory adapt to identity. NegotiationPage handles arena and ownership. AnalyticsPage and ResultsPage expose developer views. Keep GraphExplorerPage and StrategyLabPage public. |

Other entry points include `backend/scripts/`, `backend/tests/`, `frontend/e2e/`, `frontend/playwright.config.ts`, `.github/workflows/ci.yml`, `docker-compose.yml` and root `scripts/`. See `AGENTS.md` and `docs/codex/IMPLEMENTATION_PLAN.md` for project constraints.

## Existing identity and ownership

1. Registration accepts only username and password. Usernames match `[A-Za-z0-9_.-]{3,48}` and are lowercased. Password length is 15–128. Argon2 hashes are checked server-side. Extra fields including role are rejected. Public signup creates buyers. `backend/scripts/create_developer.py` provisions a separate developer locally without promoting an existing buyer.
2. Registration and login return username, role and an opaque bearer credential. The server generates 32 random bytes, stores only a SHA-256 digest and sets an absolute eight-hour expiry. Issuance removes expired rows. Multiple logins can coexist. Logout deletes the presented digest. There is no refresh, cookie, JWT or current-user endpoint.
3. RoleContext sets Axios Authorization in memory. A page reload loses local login. A matching 401 clears state. Logout clears locally even if revocation fails. Guests have `account === null` despite a fallback role of buyer. Check account presence first. The provider remounts children on username change.
4. `current_account` joins a valid login to the current database account each request. `developer` requires the stored role. `readable` permits developer inspection or calls `require_owner`. Missing ownership and foreign ownership yield 404 for owner checks. Missing/expired authentication yields 401 and insufficient developer privilege yields 403.

| SQLAlchemy model / table | Invariants |
|---|---|
| Account / artha_accounts | UUID id, unique username (48), required password_hash (255), role string (16) default buyer. No email, provider subject, tenant or role enum. |
| LoginSession / artha_logins | Digest primary key, indexed account FK with delete cascade, indexed Unix expiry. Separate from a negotiation. |
| SessionOwner / negotiation_owners | Negotiation UUID primary key with delete cascade and indexed account FK. One owner per mapped negotiation. New API sessions write this row atomically. Unmapped legacy sessions remain developer-readable only. |
| NegotiationSession, Offer, NegotiationMessage, TurnIdempotency | Durable negotiation state, transcript and replay protection. Keep versioning, memory consent and buyer identity flags separate from login. |

Products, inventory, seller configurations, knowledge documents, chunks, embeddings and RL metadata have no business workspace boundary. Do not treat the global catalog or seller configuration as tenant-owned by default.

## API and workspace boundaries

All paths below are relative to `/api`. Braces denote UUID parameters. Protected requests use HTTP Bearer authentication unless stated otherwise.

| Access | Methods and paths |
|---|---|
| Public | GET `/health`, `/products`, `/products/{product_id}`, `/graph/health`, `/graph/subgraph`, `/observatory/topology`. POST `/strategy-lab/run` for simulations. |
| Public credentials | POST `/auth/register` (201), `/auth/login` (200). Duplicate username 409, invalid credentials 401, invalid input 422, throttled 429. |
| Presented bearer | POST `/auth/logout` (204). Revocation does not require a still-valid account lookup. |
| Signed-in buyer or developer | POST `/negotiations/start` with product_id and optional strategy (default hybrid). POST `/negotiations/{session_id}/offer` only as owner, including developers. Message required, offer_amount optional. Preserve Idempotency-Key header precedence over body idempotency_key. |
| Buyer own only, developer all | GET `/negotiations` (limit 1–100, default 25), `/negotiations/{session_id}`, `/negotiations/{session_id}/history`, `/negotiations/{session_id}/trace?role=buyer`. Lists filter before limiting. |
| Developer only | GET `/negotiations/{session_id}/trace?role=developer`, `/negotiations/{session_id}/analytics`, `/analytics/summary`. Trace role selects detail level and never grants rights. |
| Separate admin credential | POST `/admin/rag/ingest`, `/admin/graph/ingest`. Both require X-Admin-API-Key, compared server-side. Developer login grants neither. |

UI gates protect `/arena` and `/negotiate/:sessionId`. Analytics routes require developer access. Non-developers visiting `/results/:sessionId` get the arena/login flow. Preserve the server's `owned` field and read-only foreign/closed sessions. Never authorize from navigation, client role, email input or a requested workspace.

## Run locally without infrastructure

Use a fresh clone with Python 3.12 and npm (CI uses Node 20). No hosted configuration is required. The following PowerShell commands start at the repository root in each terminal.

**Terminal A · disposable API**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
Set-Location backend
python -m pip install -r requirements.txt
python -m scripts.offline --developer
```

Choose disposable credentials privately at the prompts. Omit `--developer` for buyer-only startup. Check http://127.0.0.1:8017/docs. The launcher configures temporary SQLite, copied graph data, offline LLMs, disabled prewarming and a temporary admin key before app imports. Startup initializes tables and seeds data. Stopping discards the DB. Avoid raw Uvicorn against inherited settings.

**Terminal B · UI**

```powershell
Set-Location frontend
npm ci
$env:VITE_API_PROXY_TARGET = 'http://127.0.0.1:8017'
$env:VITE_API_BASE_URL = '/api'
npm run dev
```

Open http://localhost:5173. Use separate browser contexts for two buyers and the prompted developer. Start a negotiation as one buyer and verify list, detail, trace, offer and analytics isolation from the other two.

**Checks · stop both servers first.** Playwright starts its own servers and needs the virtual environment active. First dependency and browser downloads need internet.

```powershell
.\.venv\Scripts\Activate.ps1
Set-Location backend
python -m pytest -q tests/test_access.py
python -m pytest -q
Set-Location ../frontend
npm test -- --run
npx tsc --noEmit
npm run build
npx playwright install chromium
npm run test:e2e
```

With installed Chrome, set `$env:ARTHA_BROWSER_CHANNEL = 'chrome'` instead of downloading Chromium. Inspect `backend/tests/conftest.py`, `accounts.py`, `test_access.py`, `frontend/src/App.test.tsx` and `frontend/e2e/smoke.spec.ts`. Previous handoff recorded 82 backend, six frontend and two Chrome checks passing. This audit did not rerun them.

## Configuration reference

Backend settings read environment and a repository-root .env locally. Keep private files ignored. Browser VITE_ values are public and embedded at build time. Rebuild after changing them.

| Existing names | Purpose |
|---|---|
| VITE_API_BASE_URL, VITE_API_PROXY_TARGET | Browser API base including /api, and local Vite server proxy target respectively. |
| CORS_ORIGINS | Comma-separated exact origins. Whitespace and trailing slashes trimmed. Defaults to http://localhost:5173 and http://127.0.0.1:5173. Credentials enabled, all methods and headers allowed for accepted origins. CORS does not authorize users. |
| APP_NAME, APP_ENV, DEBUG, LOG_LEVEL, PORT | App metadata, mode, diagnostics and container port. Production requires a non-default ADMIN_API_KEY for ingestion. |
| DATABASE_URL, NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD, NEO4J_DATABASE | SQL connection and graph connection settings. Keep server-only. |
| GRAPH_QUERY_TIMEOUT_SECONDS, GRAPH_SNAPSHOT_PATH, RL_POLICY_PATH | Graph timeout, local fallback and active policy location. |
| LLM_OFFLINE_MODE, LLM_PROVIDER_ORDER, DATASET_LLM_PROVIDER_ORDER, LLM_TIMEOUT_SECONDS, LLM_MAX_RETRIES | Provider routing, offline behavior and retry bounds. |
| ADAPTION_API_KEY, GEMINI_API_KEY, GROQ_API_KEY, ADAPTION_BASE_URL, GROQ_BASE_URL | Model-provider credentials and endpoints. Gemini access is unrelated to Google login. |
| ADAPTION_MODEL, GEMINI_MODEL, GROQ_MODEL, ADAPTION_FAST_MODEL, GEMINI_FAST_MODEL, GROQ_FAST_MODEL, BUDGET_ADAPTION, BUDGET_GEMINI, BUDGET_GROQ | Normal/fast model selection and provider budgets. |
| AGENT_MAX_ITERATIONS, AGENT_TURN_TIMEOUT_SECONDS, AGENT_MAX_RETRIEVAL_ATTEMPTS | Agent loop limits. |
| EMBEDDING_MODEL, EMBEDDING_DIMENSION, RERANKER_MODEL, RAG_RRF_K, RAG_TOP_K_DENSE, RAG_TOP_K_SPARSE, RAG_TOP_K_RERANK, PREWARM_RAG_MODELS | Embedding, ranking, retrieval and startup tuning. |
| HF_HUB_OFFLINE, ARTHA_E2E_PASSWORD, ARTHA_BROWSER_CHANNEL | Offline model loading, automatically generated disposable browser-test credential and optional browser selection. |

## Proposed Google and RBAC implementation

**No Google endpoint or settings exist yet.** Suggested names and flow below require owner approval before release.

1. Use [Google Identity Services web setup](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid) with a Web application client and popup callback. Configure branding, audience, test users and minimal identity scopes. Register exact JavaScript origins `http://localhost`, `http://localhost:5173` for development and `https://artha-ai-incognito.vercel.app` for production, preferably with separate clients. No path or wildcard. A JS popup callback needs no backend redirect URI. A redirect/code flow would require separate design and exact registered callback.
2. Proposed public `VITE_GOOGLE_CLIENT_ID` and server `GOOGLE_CLIENT_ID` must match per environment. No client secret is needed for this ID-token flow. POST the credential over HTTPS to proposed `/api/auth/google`. Bind sign-in to a short-lived, single-use server challenge with nonce and CSRF protection. Never log credentials or place them in URLs.
3. Use a maintained verifier such as Python google-auth as an explicit dependency. [Verify Google ID tokens](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token) server-side including signature, issuer, audience, expiry and nonce. Require a verified email for enrollment. Use canonical issuer plus stable subject for identity. Never auto-link by username or email. Require proof of both accounts before linking.
4. Proposed server-only `DEVELOPER_EMAIL_ALLOWLIST` should default empty. Match exact normalized verified addresses without alias guessing. For privileged enrollment require authoritative Google email ownership (Gmail or verified Workspace with appropriate hd claim), otherwise require independent verification. Bind approval to subject, recheck eligibility and revoke stale access on removal. Prevent password login from bypassing a Google-only developer policy. Reuse existing issuance/logout and add a current-account endpoint if needed.
5. Centralize permissions in FastAPI dependencies and scoped SQL queries. Keep buyer access personal. Require explicit business membership before any organization data access. Deny cross-organization reads, writes and aggregates. Keep global analytics developer-only. Separate workspace navigation from permission checks. Clear cached views on identity/workspace changes. Unknown roles must fail closed.

**Migration proposal.** No versioned migration framework was found. Startup uses create_all, selected legacy column patches and PostgreSQL vector/index setup. It cannot safely evolve all existing columns. Introduce reviewed versioned migrations, e.g. Alembic, for both existing and empty databases. Add an external identity table with account FK, unique (issuer, subject), email and verification metadata. Resolve required unique usernames and non-null password hashes for Google-only accounts using generated unique handles and optional password credentials with guarded login. Add organization and membership tables with unique organization/account pairs and explicit tenant ownership for approved resources. Backfill only proven relationships. Preserve account IDs, login FKs, legacy history and ownership. Test upgrade, rollback and duplicate/concurrent enrollment on disposable SQLite and local PostgreSQL with pgvector. Owner must approve backups, migration order and rollout before touching hosted data.

**Security and regression checklist.** Current registration/login share a process-local 20-attempt/minute client-host limit and two password work slots. Review trusted proxy handling and shared throttling before scaling. No account recovery, MFA, global revocation UI or durable browser restoration was found. Preserve no-store responses for auth and bearer requests, redacted auth validation errors and trace IDs. Review public health metadata and simulation cost. Keep deterministic validator-controlled pricing, private seller floors, buyer trace filtering, idempotency, six strategies, public graph fallback and explicit memory consent. Never activate experimental RL weights.

For offline tests inject a verifier dependency with synthetic claims under test overrides only. Exercise invalid issuer/audience, expired or replayed credentials, unverified email, allowlist removal, linking collisions, role injection, stale login, account switching and two organizations. Verify direct API denials as well as hidden controls. Keep real Google sign-in as a separate owner-assisted smoke test.

## Owner decisions and release tasks

- Confirm password coexistence, developer bootstrap/recovery, approved addresses and Workspace restrictions. Configure the real allowlist privately on Render.
- Define business onboarding, invitations, membership roles, permitted resources and metrics, multi-role switching and whether developers may inspect tenant data. No such permission is implied by HA-003.
- Create Google clients, configure consent and authorized origins, provide the public local client ID and authorize test users. Confirm which frontend domains remain supported.
- Confirm deployment branches, database privileges, backups and production migration plan. Set Vercel public build values and Render server settings, including CORS. Rebuild and verify login, logout, demotion, tenant isolation and legacy access. The teammate needs no hosted credentials or production records.
