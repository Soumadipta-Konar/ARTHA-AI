# ARTHA AI — Authentication & Role-Based Workspaces Deployment Handover

> **Status:** Local implementation prepared; no production changes, migrations, commits, pushes, or deployments have been executed.
> **Scope:** Google Identity Services authentication, dynamic verified-email developer whitelist, role-based frontend workspaces, backend authorization lockdown, buyer response sanitization, and security tests.
> **Excluded:** 3D visualization, reinforcement learning, game theory, GraphRAG algorithms, LangGraph orchestration, and P1 merchant/business ownership schema (deferred; see Known Limitations).

---

## 1. Summary of Implemented Changes

1. **Google Identity Services Authentication**
   - Added `POST /api/auth/google` accepting a Google ID token (`credential`) and verifying signature, issuer (`accounts.google.com` / `https://accounts.google.com`), audience (`GOOGLE_CLIENT_ID`), expiry, `sub`, and strict `email_verified === true` via `google-auth`.
   - Added `artha_external_identities` table binding accounts strictly by canonical `(issuer, subject)` with normalized email, verification metadata, hosted domain, and display name.
   - Blocked insecure automatic linking: if a new Google `sub` arrives with an email already belonging to another external identity or matching an existing password account username, the API returns `HTTP 409 Conflict`.
   - Google-only accounts receive an unusable `!google:<random>` password sentinel so password login (`POST /api/auth/login`) always rejects them with constant-time dummy Argon2 verification.
   - Reused existing opaque 32-byte SHA-256 database-backed sessions (`artha_logins`, 8-hour absolute expiry, `Cache-Control: no-store`, logout revocation).
   - Added `GET /api/auth/me` returning safe account metadata and the live server-computed effective role (never exposes whitelist or password hashes).
   - Added `GoogleSignInButton` and Google sign-in flow to `LoginPage` handling loading, authentication errors, cancelled sign-ins, and missing `VITE_GOOGLE_CLIENT_ID`.

2. **Dynamic Developer Email Whitelist**
   - Added server-only `DEVELOPER_EMAIL_WHITELIST` (comma-separated, trimmed, lowercased exact match; default empty).
   - `compute_effective_role()` runs on **every protected request**:
     - Google-linked accounts receive `developer` **only** when `email_verified === true`, canonical issuer matches, whitelist is non-empty, and exact normalized email is listed.
     - Empty whitelist denies developer access to all Google accounts.
     - Removing an email from `DEVELOPER_EMAIL_WHITELIST` revokes developer privileges on the **very next request**, even with an active session token.
     - Stored `Account.role` for Google accounts is always `"buyer"`.
     - When `APP_ENV=production`, password-based `role="developer"` accounts are downgraded to `"buyer"` and cannot bypass the Google whitelist requirement.
     - `DEVELOPER_EMAIL_WHITELIST` is never exposed by any API endpoint.

3. **Backend Authorization Lockdown**
   - Protected with `Depends(developer)` (`401` unauthenticated, `403` non-developer):
     - `GET /api/graph/health`
     - `GET /api/graph/subgraph`
     - `GET /api/observatory/topology`
     - `POST /api/strategy-lab/run`
     - `GET /api/health/details` *(new developer-only detailed diagnostics)*
     - `GET /api/analytics/summary` *(preserved)*
     - `GET /api/negotiations/{session_id}/analytics` *(preserved)*
     - `GET /api/negotiations/{session_id}/trace?role=developer` *(now uses dynamic whitelist check)*
   - Trimmed unauthenticated `GET /api/health` to minimal liveness (`status`, `app_name`, `database_connected`, `products_count`) without leaking DB dialect, RAG counts, RL training status, LLM providers, or Neo4j configuration.
   - Preserved `X-Admin-API-Key` protection on `POST /api/admin/rag/ingest` and `POST /api/admin/graph/ingest` (verified developer login does **not** grant admin-key access).
   - Preserved `HTTP 404` ownership isolation for cross-account negotiation access.

4. **Confidential Response Filtering (Buyer Safety)**
   - Expanded `CONFIDENTIAL_SELLER_FIELDS` in `backend/app/core/security.py` with `nash_price`, `opportunity_cost`, `est_buyer_wtp`, `est_buyer_desperation`, `q_values`, `q_value`, `rl_inference`, `decision_trace`, `strategic_memory`, `agent_events`, `selected_tools`, `skipped_tools`, `override_reason`, `tactical_posture`, `posture_reason`, `fallback_reason`.
   - Added allowlist `sanitize_public_doc_ref()` (`doc_key`, `title`, `section`, `excerpt` only) stripping internal retrieval scores (`rrf_score`, `rerank_score`, `dense_score`, `sparse_score`, ranks, `chunk_id`) for buyer responses.
   - Added `buyer_safe_rationale()` replacing internal strategy/Nash/opportunity-cost rationales in `POST /api/negotiations/{id}/offer` for buyers.
   - Masked `active_strategy` as `"standard"` for buyers in session and trace responses; non-developer `POST /api/negotiations/start` forces server-side default `"agentic"` rather than honoring client-chosen strategy algorithms.
   - Removed `was_overridden`, `response_source`, `fallback_used`, `graph_backend`, and `graph_facts` from `GET /api/negotiations/{id}/trace?role=buyer`.

5. **Role-Separated Frontend Routing & UI**
   - Added `RequireAuth` and `RequireDeveloper` guards plus `AccessDeniedPage` (`403`), `AccountSettingsPage` (`/account`), `BuyerHistoryPage` (`/history`), and `DeveloperHubPage` (`/developer`).
   - Organized developer routes under `/developer`, `/developer/observatory`, `/developer/graph`, `/developer/strategy-lab`, `/developer/analytics`, `/developer/analytics/:sessionId`, `/developer/results/:sessionId`.
   - Protected legacy technical URLs (`/graph`, `/observatory`, `/strategy-lab`, `/analytics`, `/analytics/:sessionId`) with the same developer guard.
   - Added UI-only `Buyer Preview` toggle for verified developers (never changes backend permissions or sends role headers).
   - Cleaned buyer-facing `HomePage`, `ProductDetailPage`, `NegotiationPage`, and `ResultsPage` so buyers see only marketplace listings, negotiation thread, personal history, transaction outcomes, and public product evidence — never internal architecture, `AgentTopologyMap`, strategy selectors, or developer trace tabs.
   - Buyer `ResultsPage` no longer calls developer-only `/api/negotiations/{id}/analytics`.
   - Reserved `/business/*` placeholder behind `AccessDeniedPage` (no fake global business dashboard).

---

## 2. Modified & Created Files

### Backend
- `backend/requirements.txt` — added `google-auth>=2.35.0`, `requests>=2.32.0`
- `backend/app/core/config.py` — added `GOOGLE_CLIENT_ID`, `DEVELOPER_EMAIL_WHITELIST`, `is_production`, `developer_email_whitelist_set`
- `backend/app/core/google_auth.py` *(new)* — Google ID token verifier & claim validator
- `backend/app/core/security.py` — expanded confidential field list, `sanitize_public_doc_ref`, `buyer_safe_rationale`
- `backend/app/database/models.py` — added `ExternalIdentity` (`artha_external_identities`) and `Account.external_identities`
- `backend/app/api/routes/auth.py` — added `POST /api/auth/google`, `GET /api/auth/me`, `compute_effective_role`, `is_effective_developer`, Google-only password block
- `backend/app/api/routes/health.py` — minimal public `/api/health`, developer-only `/api/health/details`
- `backend/app/api/routes/graph.py` — protected with `Depends(developer)`
- `backend/app/api/routes/observatory.py` — protected with `Depends(developer)`
- `backend/app/api/routes/negotiations.py` — dynamic role checks, buyer response sanitization, server-enforced buyer strategy default
- `backend/app/api/schemas/product.py` — added `PublicHealthResponse`
- `backend/scripts/migrate_auth_schema.py` *(new)* — idempotent helper creating `artha_external_identities`
- `backend/tests/test_google_auth_security.py` *(new)* — comprehensive backend auth & leakage security suite
- `backend/tests/test_stage1_concurrency_and_api.py` — updated buyer offer assertion to verify masked `response_source`/`fallback_used`

### Frontend
- `frontend/src/vite-env.d.ts` — typed `VITE_GOOGLE_CLIENT_ID` and `VITE_API_BASE_URL`
- `frontend/src/types/api.ts` — added `"business"` role, `WorkspaceView`, `AccountProfile`, optional health detail fields
- `frontend/src/api/client.ts` — added `fetchHealthDetails`, `fetchCurrentAccount`, `googleSignIn`
- `frontend/src/context/RoleContext.tsx` — Google auth, `refreshAccount`, UI-only `workspaceView` preview switcher
- `frontend/src/components/GoogleSignInButton.tsx` *(new)* — GIS SDK button with loading/error/cancel handling
- `frontend/src/components/Navbar.tsx` — role-separated buyer vs developer navigation & preview toggle
- `frontend/src/pages/LoginPage.tsx` — Google Sign-In alongside username/password login & buyer registration
- `frontend/src/pages/AccessDeniedPage.tsx` *(new)* — `403` restricted workspace page
- `frontend/src/pages/AccountSettingsPage.tsx` *(new)* — account profile, effective role verification, sign out
- `frontend/src/pages/BuyerHistoryPage.tsx` *(new)* — personal negotiation history & outcomes
- `frontend/src/pages/DeveloperHubPage.tsx` *(new)* — developer console & live system health details
- `frontend/src/pages/HomePage.tsx` — clean buyer-safe overview (no internal architecture or stack details)
- `frontend/src/pages/ProductDetailPage.tsx` — hides strategy override selector from buyers
- `frontend/src/pages/NegotiationPage.tsx` — buyer sees `Public Product Evidence` only; developer keeps trace inspector
- `frontend/src/pages/ResultsPage.tsx` — buyer-safe outcome view vs developer debrief
- `frontend/src/pages/AnalyticsPage.tsx` — updated links to `/developer/*`
- `frontend/src/App.tsx` — `RequireAuth`, `RequireDeveloper`, `/developer/*` routes, protected legacy URLs
- `frontend/src/App.test.tsx` — updated tests for buyer isolation & unauthenticated redirects
- `frontend/src/auth.test.tsx` *(new)* — buyer 403, developer workspace toggle, missing Google client ID tests

### Config & Docs
- `.env.example` — documented `GOOGLE_CLIENT_ID`, `DEVELOPER_EMAIL_WHITELIST`, `VITE_GOOGLE_CLIENT_ID`
- `docs/AUTH_DEPLOYMENT_HANDOVER.md` *(new)* — this handover document

---

## 3. Required Environment Variables

### Backend (set privately in backend hosting environment; never commit values)
| Variable | Required | Description |
|---|---|---|
| `APP_ENV` | Yes | Set to `production` in production (disables password-based developer bypass). |
| `GOOGLE_CLIENT_ID` | Yes (for Google sign-in) | Public Google OAuth 2.0 Web Client ID (`*.apps.googleusercontent.com`). Must match frontend `VITE_GOOGLE_CLIENT_ID`. |
| `DEVELOPER_EMAIL_WHITELIST` | Yes (to grant dev access) | Comma-separated exact Google email addresses allowed developer privileges (case-insensitive, trimmed). **Empty denies all.** Never expose publicly. |
| `CORS_ORIGINS` | Yes | Exact comma-separated frontend origin(s), no wildcards, no paths, no trailing slashes. |
| `ADMIN_API_KEY` | Yes (existing) | Non-default secret for `X-Admin-API-Key` ingestion endpoints. |

### Frontend (public build-time Vite variables; rebuild after changes)
| Variable | Required | Description |
|---|---|---|
| `VITE_GOOGLE_CLIENT_ID` | Yes (for Google sign-in) | Must match backend `GOOGLE_CLIENT_ID` for that environment. Public identifier — never put client secrets or email whitelists in `VITE_*`. |
| `VITE_API_BASE_URL` | Yes (existing) | Backend API base URL including `/api`. |

---

## 4. Google Cloud OAuth Configuration

1. Open Google Cloud Console → **APIs & Services** → **Credentials**.
2. Configure **OAuth consent screen** with minimal scopes (`openid`, `email`, `profile`). Add test users if publishing status is *Testing*.
3. Create an **OAuth 2.0 Client ID** of type **Web application** (use separate clients for development and production).
4. **Authorized JavaScript origins** (exact origins, no paths, no trailing slashes, no wildcards):
   - Local development:
     - `http://localhost`
     - `http://localhost:5173`
     - `http://127.0.0.1:5173`
   - Production:
     - Add your exact confirmed production frontend origin(s). *(Unconfirmed previously observed URL in `TEAMMATE_AUTH_CONTEXT.md`: `https://artha-ai-incognito.vercel.app` — owner must verify before configuring.)*
5. **Authorized redirect URIs:**
   - **None required** for this Google Identity Services ID-token callback flow (`google.accounts.id.initialize` with JS `callback`).
6. No OAuth Client Secret is needed or used by the ID-token verification flow.

---

## 5. Developer Whitelist Configuration

- Set `DEVELOPER_EMAIL_WHITELIST` strictly in the backend server environment:
  - Example format: `DEVELOPER_EMAIL_WHITELIST=owner@company.com,lead@company.com`
- Matching is exact after `.strip().lower()`. No regex, wildcards, or alias guessing.
- To **revoke** a developer immediately: remove their email from `DEVELOPER_EMAIL_WHITELIST` and restart/reload the backend environment. Their next request to any protected endpoint returns `403`, and `GET /api/auth/me` returns `"role": "buyer"`.
- Leave `DEVELOPER_EMAIL_WHITELIST` empty to deny developer access to everyone.

---

## 6. Database Migration Instructions

This change is **strictly additive**: it does **not** alter, rename, or drop any column in `artha_accounts`, `artha_logins`, `negotiation_owners`, or any negotiation history table.

### New Table: `artha_external_identities`

#### PostgreSQL DDL (Production — run manually by owner after backup)
```sql
CREATE TABLE IF NOT EXISTS artha_external_identities (
    id UUID PRIMARY KEY,
    account_id UUID NOT NULL REFERENCES artha_accounts(id) ON DELETE CASCADE,
    provider VARCHAR(32) NOT NULL DEFAULT 'google',
    issuer VARCHAR(255) NOT NULL,
    subject VARCHAR(255) NOT NULL,
    email VARCHAR(320) NOT NULL,
    email_verified BOOLEAN NOT NULL DEFAULT FALSE,
    hosted_domain VARCHAR(255),
    display_name VARCHAR(255),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_external_identity_issuer_subject UNIQUE (issuer, subject)
);

CREATE INDEX IF NOT EXISTS ix_artha_external_identities_account_id
    ON artha_external_identities (account_id);
CREATE INDEX IF NOT EXISTS ix_artha_external_identities_subject
    ON artha_external_identities (subject);
CREATE INDEX IF NOT EXISTS ix_artha_external_identities_email
    ON artha_external_identities (email);
```

#### Local SQLite
- Running `init_db()` on startup or `python -m scripts.migrate_auth_schema` inside `backend/` creates `artha_external_identities` idempotently while preserving all existing records.

---

## 7. Database Backup and Rollback Instructions

### Before Migration (Owner Only)
1. Create a timestamped backup/snapshot of your PostgreSQL database using your provider's backup feature or `pg_dump --format=custom --file=artha_pre_auth_backup.dump "<DATABASE_URL>"` (run privately; never paste credentials or dump files into chat).
2. Confirm restore readiness before applying DDL.

### Rollback
Because the schema change only adds `artha_external_identities`:
1. Roll back backend and frontend deployments to the previous commit.
2. *(Optional cleanup, destroys Google identity links only)*:
   ```sql
   DROP TABLE IF EXISTS artha_external_identities;
   ```
   Existing password-based `artha_accounts`, `artha_logins`, and all negotiation history remain completely intact. Note: if you previously created Google-only accounts, dropping `artha_external_identities` unlinks them (their `artha_accounts` rows retain `!google:...` hashes and remain locked from password login).

---

## 8. Production CORS Requirements

- Configure backend `CORS_ORIGINS` with exact HTTPS frontend origin(s), e.g. comma-separated without trailing slashes or wildcards.
- Unconfirmed previously observed origins from `TEAMMATE_AUTH_CONTEXT.md` (owner to verify):
  - Frontend: `https://artha-ai-incognito.vercel.app`
  - Backend: `https://artha-ai-3h7m.onrender.com`
- Confirm OPTIONS preflight returns `200` with `Access-Control-Allow-Origin` matching your exact production frontend domain and allows `Authorization` and `Content-Type`.

---

## 9. Recommended Deployment Order

1. **Take database backup** (owner).
2. **Apply additive database migration** (`artha_external_identities` DDL on PostgreSQL).
3. **Configure backend environment variables** (`APP_ENV=production`, `GOOGLE_CLIENT_ID`, `DEVELOPER_EMAIL_WHITELIST`, `CORS_ORIGINS`, existing `ADMIN_API_KEY`).
4. **Deploy backend** and verify:
   - `GET /api/health` returns `200` with minimal fields only.
   - `GET /api/observatory/topology` and `GET /api/analytics/summary` return `401` unauthenticated.
5. **Configure frontend build-time variables** (`VITE_GOOGLE_CLIENT_ID`, `VITE_API_BASE_URL`).
6. **Rebuild and deploy frontend** (Vite bakes `VITE_*` variables at build time).
7. **Run post-deploy smoke test** (owner):
   - Unlisted Google account → signs in as `buyer`, receives `403` on `/developer` and `/graph`, sees zero confidential fields in browser network tab.
   - Whitelisted Google account → signs in as `developer`, accesses `/developer`, `/developer/observatory`, `/developer/graph`, `/developer/strategy-lab`, `/developer/analytics`.
   - Remove email from whitelist & reload backend → verify immediate `403` revocation using existing token.
   - Confirm password login with an older developer account returns `"role": "buyer"` in production.

---

## 10. Security Test Results

Executed locally on disposable SQLite database (no production data or credentials used):

- **Backend Python syntax compile (`py_compile`):** Passed across all 12 modified/created backend files.
- **Backend migration script (`python -m scripts.migrate_auth_schema` run twice on disposable SQLite):** Passed idempotently (`Auth schema ready (dialect=sqlite).`).
- **Backend security & API suite:**
  - `pytest -v tests/test_google_auth_security.py tests/test_access.py tests/test_api.py tests/test_stage6_api.py` — **10 passed in 10.05s**
  - `pytest -q tests/test_stage1_concurrency_and_api.py tests/test_database_and_core.py tests/test_negotiation.py` — **16 passed in 5.72s**
  - Covers: valid/expired/wrong-aud/wrong-iss/unverified-email Google claims, dynamic whitelist grant & immediate revocation, empty whitelist denial, production password-developer block, unconfigured Google `503`, collision `409` (no auto-link), Google-only password login block, role escalation rejection (`422` / ignored `X-Role`), `401`/`403` on technical endpoints (`/graph/*`, `/observatory/topology`, `/strategy-lab/run`, `/health/details`, `/analytics/*`), `401` on admin-key routes even for verified developers, minimal public `/api/health`, `/api/auth/me` secret safety, cross-account negotiation `404`, confidential field leakage checks, logout revocation, and session expiry.
- **Frontend unit & access-guard tests:**
  - `npm run test -- --run` (Vitest)
  - **2 test files passed, 10 tests passed in 11.66s** (`src/App.test.tsx`: 7, `src/auth.test.tsx`: 3).
  - Covers: buyer-safe HomePage/NegotiationPage/ResultsPage (zero analytics API call for buyers, zero developer trace tabs), unauthenticated redirects on `/developer*` and legacy `/graph`, `/observatory`, `/strategy-lab`, `/analytics`, authenticated buyer `403 · Access Denied`, developer console nav + UI-only `Buyer Preview` toggle, and graceful unset `VITE_GOOGLE_CLIENT_ID` state.
- **Frontend TypeScript & production build:**
  - `npm run build` (`tsc && vite build`)
  - **Passed** (`2098 modules transformed`, built in `18.37s`).
- **Not run in this pass:**
  - Real end-to-end Google OAuth popup sign-in (requires owner-provisioned OAuth Client IDs; see HA-AUTH-02).
  - Playwright browser E2E suite (existing `smoke.spec.ts` asserts the pre-change behavior where buyers saw Graph/Observatory/Strategy Lab; update E2E assertions if desired in a follow-up).
  - PostgreSQL migration execution (no local Postgres instance configured; DDL provided in Section 6).
  - ML/RAG neural tests requiring `sentence-transformers` / `torch`.

---

## 11. Known Limitations

1. **P1 Business Client / Merchant Isolation Deferred:** The database models (`Product`, `Inventory`, `SellerConfiguration`, `KnowledgeDocument`, `RLTrainingMetadata`) do not yet have merchant/organization ownership foreign keys. `/business/*` intentionally renders `403 · Access Denied` rather than exposing global business data.
2. **In-Memory Session Storage:** Consistent with existing `RoleContext` behavior, bearer tokens live in JS memory only (refreshing the tab signs out). Switching to `HttpOnly` Secure SameSite cookies would require cross-origin cookie/CSRF architecture across Vercel and Render.
3. **Process-Local Rate Limiting:** `AttemptLimit` is in-memory per process (20 attempts/min per client host). Behind multiple replicas or reverse proxies, review `X-Forwarded-For` handling and shared Redis/gateway rate limiting.
4. **No Automated Account Linking UI:** By design, automatic email-based linking is blocked (`409`). Future explicit linking must require fresh proof of ownership of both accounts.
5. **No Versioned Migration Framework (Alembic):** Only additive SQL DDL + `backend/scripts/migrate_auth_schema.py` are provided to avoid altering unrelated tables.
6. **Real Google OAuth Smoke Test Pending:** Automated backend tests use mocked token verification; real Google sign-in requires owner-provisioned OAuth Client IDs (see HA-AUTH-02).

---

## 12. Pending Human Actions

- **HA-AUTH-02:** Provision dev/prod Google OAuth 2.0 Web Client IDs (no client secret needed) and configure authorized JS origins.
- **HA-AUTH-03:** Confirm production frontend/backend URLs and `CORS_ORIGINS`, set `DEVELOPER_EMAIL_WHITELIST` privately on the backend host, and confirm whether any uptime monitor reads removed fields from public `GET /api/health`.
- **HA-AUTH-04:** Back up production PostgreSQL, apply `artha_external_identities` DDL when deploying, and run optional local PostgreSQL verification if desired.
- **Git / Release Approval:** Review diff locally before explicitly authorizing any commit, push, merge, or deployment.
