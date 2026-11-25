# INSURECONNECT FINAL REMAINING BLOCKERS

## Status

`OPEN — EXTERNAL AND PROFESSIONAL APPROVAL BLOCKERS ONLY — 2026-11-24`

Local automated evidence is complete. Local passing tests do not close any blocker below.

## Final readiness statements

| Area | Status | Statement |
|---|---|---|
| Software functional acceptance | `PARTIAL ACCEPTANCE` | All ten categories pass local backend, frontend, and E2E evidence with documented limitations. |
| External integration readiness | `BLOCKED` | Live payment, insurer, provider, storage, and callback integrations are not configured or accepted. |
| Staging readiness | `BLOCKED` | No staging authorization, infrastructure proof, backup/restore proof, rollback plan, monitoring, alerting, or runbook sign-off. |
| Production readiness | `NOT READY — NOT AUTHORIZED` | Legal, licensing, privacy, KYC/AML, accounting, and product approvals remain open. |

## Blockers

| # | Blocker | Classification | Impact | Closure criteria |
|---:|---|---|---|---|
| 1 | Live M-Pesa and Flutterwave sandbox credentials, callback secrets, IP allowlists, and provider Go-Live approvals | `Blocked by external dependency` | Live payment success, callbacks, reconciliation, and provider acceptance are unverified. | Configure approved sandbox/production credentials, callback secrets, allowlists, and obtain provider approval. |
| 2 | Insurer APIs, rates, underwriting rules, and product data | `Blocked by external dependency` | Live insurer quotation, underwriting, product loading, and policy decisions remain external. | Connect accepted insurer endpoints and signed rate/rule/product data. |
| 3 | Private production object storage and document retention policy | `Blocked by external dependency` | Production document storage, retention, and deletion policies are not configured. | Configure private storage, retention policy, access controls, and audit proof. |
| 4 | Backup, restore, monitoring, rollback, staging, and operational runbook | `Blocked by external dependency` | No staging or production operations readiness. | Provision staging, prove backup/restore, approve rollback plan, configure monitoring/alerting, sign off runbook. |
| 5 | Accounting principal/agent and client-money classification | `REQUIRES PROFESSIONAL APPROVAL` | Settlement, commission direction, and client-money treatment are unresolved. | Obtain professional accounting decision and implement only the approved postings. No postings were fabricated. |
| 6 | Accounting report conflicts and dormant account-code conflict including `6000`/`7000` | `REQUIRES PROFESSIONAL APPROVAL` | Finance reporting can conflict with approved chart-of-accounts decisions. | Resolve account codes and report treatment with professional approval. |
| 7 | Legal, licensing, privacy, KYC/AML, product filing, policy wording, and claims-handling approvals | `REQUIRES PROFESSIONAL APPROVAL` | No legal or regulatory production operation is authorized. | Record approvals from qualified legal/compliance professionals. |
| 8 | External category data providers (valuation, inspection, weather/yield, surveyors/carriers, legal notices/defense providers) | `Blocked by external dependency` | Category-specific external data and workflows are local/placeholder only. | Integrate and accept approved provider data sources. |
| 9 | Full per-category browser transaction E2E | `Partially tested` | All ten discovery pages and query normalization are covered; only Motor has full browser transaction coverage. | Add full browser transaction coverage for each category. |
| 10 | Category-specific broker transaction workflows | `Partially tested` | Generic broker workflows are implemented; category-specific broker E2E is incomplete. | Add per-category broker transaction tests and obtain broker workflow acceptance. |

## Additional documented limitations

- `renewal_mode` is stored, filtered, returned, and drives generic renewal workflow metadata, but does not branch into unique per-mode business logic.
- Publication readiness checks category flags, insurer visibility, and authorization, but does not require a product configuration. A stricter gate was reverted after producing 47 failures.
- Legacy application/payment rechecks against unapproved product configuration remain partial.
- Landing page, catalog home, and product-detail routes are covered at discovery/selector level, not as full transactions for every category.
- PostgreSQL row-lock concurrency was not exercised locally; SQLite harness lock errors were handled with deterministic simulations.
- No live SMTP provider was used.
- Console email is blocked only when `DEBUG=False`.
- Shared Redis via `CACHE_URL` is required in production; local-memory cache is per-process and insufficient across multiple workers.
- Only bank/manual payment paths were exercised locally; STK/card remain blocked without credentials.
- Settlement journal posting remains blocked pending accounting approval.

## Non-blockers closed or superseded

- Earlier full-suite command timeouts on 2026-11-24 were superseded by the successful verbose run: `Ran 460 tests in 1169.431s` / `OK`.
- All locally testable defects found during this acceptance cycle are fixed and covered by regression tests; see `INSURECONNECT_CATEGORY_DEFECTS_AND_FIXES.md`.
- Frontend lint, Vitest, and build succeeded on 2026-11-24.
- E2E suite passed 62 tests in 9.7m in the isolated E2E copy.

## Final blocker verdict

`PARTIAL ACCEPTANCE`

No staging or production deployment is authorized. No production readiness is claimed.
