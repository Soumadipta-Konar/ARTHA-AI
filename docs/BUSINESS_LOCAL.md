
# ARTHA AI for Business

Local synthetic commercial policy checks. No real credit decisions, orders, inventory reservations, production data or LLM calls.

## Implementation

The isolated module is backend/app/business. service.py owns scoped SQLite reads, deterministic ledger metrics and preview_quote behavior through Ledger.preview. api.py creates a router requiring the existing current_account dependency. Account IDs are mapped to company memberships. Company identity is bound server-side. Developer role never grants membership. Sales representatives see assigned retailers; retailer members receive a restricted own summary and cannot preview commercial policy. Aggregation is limited to each authorized retailer. SQLite reads are serialized; demo/MCP connections become query-only after seeding.

Data tables are companies, memberships, retailers, invoices, payments and policies. Invoice codes may overlap between companies. Payment IDs are unique per company. Currency is integer paise. No write endpoints exist. The ledger is separate from the negotiation database and is discarded at shutdown.

The fixed demonstration cutoff is 2026-12-20. Due today is not overdue. Future invoices/payments are excluded. Fully paid invoices form the on-time denominator, with partial payments counted toward balances. Overpayment, negative amounts, conflicting new-account history and missing/stale records force review. Missing records still require review for Pay today. Seven-day freshness and policy v1 are synthetic assumptions. Policy v1 requires five settled invoices, 90 percent on time, no overdue and enough remaining credit. Pay today changes only the payment-terms check and never clears old debt.

The quote requires explicit unit/total/ambiguous basis. Ambiguous price or non-divisible total requires confirmation. Product, quantity, stock, floor, 10 percent concession and ceiling checks are independent. Existing DecisionValidator checks acceptance as an additional guard, without invoking negotiation turns. Integer checks remain authoritative. The synthetic fixture has ask INR 1,000, floor INR 800, stock 50. These values are not imported into active policy.

## Run on Windows

From C:/Users/Soumadipta Konar/Desktop/ARTHA-AI-Business in PowerShell.
A local .venv-business already exists for this session and reuses installed system packages. For a fresh machine create a standard isolated venv and install backend/requirements.txt.

~~~powershell
python -m venv .venv-business
.venv-business/Scripts/python.exe -m pip install -r backend/requirements.txt
.venv-business/Scripts/python.exe -m pip install -r backend/business-mcp-requirements.txt
Set-Location backend
../.venv-business/Scripts/python.exe -m scripts.business_demo
~~~

Enter a disposable password privately at the prompt. The account is business-demo. The launcher calls scripts.offline.configure before importing the existing app, uses temporary SQLite and local graph, disables hosted models, and adds only the business router to the existing application on 127.0.0.1:8017. The production app is unchanged.

In another terminal from the checkout root:

~~~powershell
Set-Location frontend
npm ci
$env:VITE_API_BASE_URL='/api'
$env:VITE_API_PROXY_TARGET='http://127.0.0.1:8017'
npm run dev
~~~

Open http://localhost:5173/business-preview/ and sign in as business-demo. This HTML entry is a local harness within the existing frontend using its RoleProvider and LoginPage. It is deliberately excluded from the normal production build. The page is frontend/src/features/business/BusinessPage.tsx. Authentication and shared routing/navigation were not changed. Stop both servers before browser tests.

## Sixty-second demo

1. Select Repeat, INR 1,000 per unit, quantity 2 and Net 30. Eligible for INR 2,000, 12/12 timely settled invoices and INR 10,000 available credit.
2. Expand the invoice timeline and inspect dated payments.
3. Select New with the same quote. Prepayment is offered.
4. Select Overdue. Net 30 is unavailable and INR 3,000 debt remains flagged even after toggling Pay today.
5. Select Unknown. Review remains necessary under both payment choices.
6. Return to Repeat, choose Pay today, INR 18,000 as Entire order and quantity 20. The unit price is INR 900. An unconfirmed price basis requires review.

## Test commands

~~~powershell
$env:Path=(Resolve-Path .venv-business/Scripts).Path+';'+$env:Path
$env:OMP_NUM_THREADS='2'
$env:MKL_NUM_THREADS='2'
python -m pytest -q backend/tests/test_business.py
python -m pytest -q backend/tests
Set-Location frontend
npm test -- --run
npm run build
npx playwright test --config business.playwright.config.ts
$env:ARTHA_BROWSER_CHANNEL='chrome'
npx playwright test e2e/smoke.spec.ts
~~~

Business browser config currently uses installed Chrome. It launches disposable servers, generates a temporary test password and checks desktop/mobile behavior. Test outputs stay under ignored frontend/test-results.

## Actual MCP

Optional official Python SDK pinned at mcp 1.30.0. From backend:

~~~powershell
../.venv-business/Scripts/python.exe -m app.business.mcp_server
~~~

This is stdio, with no HTTP listener. An MCP client launches it using the absolute interpreter path, arguments -m app.business.mcp_server and backend as cwd. It binds demo-admin/company-a internally. Only get_retailer_summary and preview_quote are exposed. Tool arguments cannot choose a principal, company, policy, SQL or external resource. Outputs are synthetic, evidence is capped at 50 invoices and errors are sanitized.

~~~powershell
../.venv-business/Scripts/python.exe -m scripts.check_business_mcp
~~~

The actual client initializes MCP, discovers both tools, verifies four-retailer parity, summary parity and scope denial. No model is required.

## Integration contract reserved for AGY

1. Account.id from existing current_account is the verified identity. Add reviewed, persisted business memberships through an owner-approved process. No role-name or email shortcut.
2. Mount router_for only after a durable company resolver and ledger lifecycle are agreed. Current factory's company is trusted configuration, not a tool/query argument. Do not deploy the synthetic launcher.
3. Replace /business/* placeholder with an authorized BusinessPage and denied/loading states. Continue enforcing memberships server-side, including direct API requests.
4. Keep developer permissions separate and keep internal invoice evidence out of buyer pages.
5. Choose a production migration system, membership provisioning, stable product-policy mapping, ingestion reconciliation and data retention before any real customer use.
6. Auth/session files, App.tsx, Navbar, live models, experiments, RL and GraphRAG remain unchanged.

## Limitations

This is the smallest local demo, not a production ledger or credit platform. No ERP synchronization, membership administration, company switcher, aging buckets, policy editing or write workflow. Cutoff and policy selection are fixed for the fixture; arbitrary policy schedules and malformed upstream feeds need an ingestion contract. Evidence is intentionally synthetic. Existing production build omits the isolated HTML entry. Domain authorization, API and MCP are tested, while hosted integration remains pending. Do not claim regulatory certification or measured LLM improvements.
