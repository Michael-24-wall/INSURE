# INSURECONNECT REMAINING BLOCKERS

## Status

`OPEN — EXTERNAL AND PROFESSIONAL APPROVAL BLOCKERS ONLY.`

Local implementation and local automated acceptance for the ten categories are complete. The items below cannot be closed by local code changes and must not be represented as production readiness.

## Blockers

| # | Blocker | Classification | Evidence already available | What is still required |
|---|---|---|---|---|
| 1 | Live M-Pesa and Flutterwave sandbox | `Blocked by external dependency` | Fail-closed gateway tests, mocked configured-path tests, idempotency, callback signature, IP allowlist, amount mismatch, and direct bank/manual verification tests pass locally | Sandbox credentials, public HTTPS callback URLs, webhook hash/signature configuration, IP allowlist, provider transaction verification, and sandbox acceptance evidence |
| 2 | Insurer pricing/rating/underwriting APIs | `Blocked by external dependency` | Ten seeded questionnaires, application schemas, underwriting modules, category product-field metadata, and local insurer configuration flows are tested | Real insurer contracts, endpoints, credentials, product terms, rate tables, webhooks, and sandbox/live acceptance per insurer |
| 3 | Private production object storage | `Blocked by external dependency` | Local protected upload/download, scoped access, and `Cache-Control: private, no-store` behavior are tested | Production private bucket/container, KMS/encryption policy, lifecycle rules, access logging, retention, and restore rehearsal |
| 4 | Backup, restore, monitoring, rollback, staging | `Blocked by external dependency` | Local isolated DB and E2E runs passed; no production data touched | Staging deployment, backup/restore proof, rollback rehearsal, monitoring/alerting, log retention, and post-deploy validation |
| 5 | Accounting principal/agent and client-money classification | `REQUIRES PROFESSIONAL APPROVAL.` | No accounting code was changed; direct initiation does not create a new platform journal in tested paths | Written accountant/legal determination of principal vs agent, client-money segregation, settlement journals, commission direction, and treatment of dormant accounts `6000`/`7000` |
| 6 | Accounting report conflicts | `REQUIRES PROFESSIONAL APPROVAL.` | Conflict is recorded in `INSURECONNECT_ACCOUNTING_CONSISTENCY_REVIEW.md` and `INSURECONNECT_INDEPENDENT_STAGING_ACCEPTANCE_REPORT.md` | Reconcile conflicting account-code statements and approve a single authoritative accounting treatment |
| 7 | Legal, licensing, privacy, KYC/AML, product terms | `REQUIRES PROFESSIONAL APPROVAL.` | Sensitive-data flags and consent flow are implemented for Health & Medical and Travel; no live personal data was used | Legal review of insurer/broker/agent agreements, regulatory licensing, privacy notices, consent wording, KYC/AML controls, and category product terms |
| 8 | External category data providers | `Blocked by external dependency` | Agriculture, Property/Home, Marine/Cargo, and Liability carry external-data references and focus metadata only | Surveyor, carrier, weather/yield, valuation, legal-notice, and defense-provider integrations if enabled by product terms |
| 9 | Full per-category browser transaction E2E | `Partially tested` | All ten public category discovery pages and query-param normalization are browser-tested; the full transaction journey is browser-tested for Motor | Optional additional E2E transactions per category would strengthen evidence but are not an external dependency |
| 10 | Category-specific broker transaction workflows | `Partially tested` | Generic broker content, appointment, referral, and attribution flows are covered; broker workspace routing is intact | No category-specific broker product transaction was requested or built; scope must be confirmed if required |

## Explicit Non-Claims

- No production readiness is claimed.
- No live provider integration, real payment, real policy, real customer, or production data was used.
- No commit, push, deployment, or production operation was performed.
- No accounting postings, account definitions, settlement journals, reclassifications, or commission/client-money treatment were changed.
- Local passing tests do not close any blocker above.
