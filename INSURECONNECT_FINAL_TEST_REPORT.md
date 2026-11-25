# INSURECONNECT — Final Test Report

Date: 2026-11-22  
Base HEAD: `b146e14c45b3c746cf8b4ad90cf61212a0a3aa23`  
Reporting note: results below are the final validation baseline for the current working tree after the duplicate customer broker-content route was removed. No commit, push, deploy, external call, or production change was performed. Existing working tree artifacts were preserved.

## Validation table

| Check | Command / context | Result |
| --- | --- | --- |
| Django system check | `manage.py check` with temp DB `integrated_check.sqlite3` | System check identified no issues (0 silenced). |
| Migration drift | `manage.py makemigrations --check --dry-run` | No changes detected. |
| Full backend suite | `manage.py test` with temp DB `integrated_full.sqlite3` | `Ran 382 tests`, OK. |
| Frontend lint | `npm run lint` | Passed. |
| Frontend unit tests | `npx vitest run --maxWorkers=1` | 33 files passed, 70 tests passed. |
| Frontend production build | `npx vite build --outDir "C:/Users/Michael/AppData/Local/Temp/opencode/final_2_frontend_dist"` | Succeeded with existing chunk-size/outDir warnings only. |
| Official isolated E2E | From `C:/Users/Michael/AppData/Local/Temp/opencode/phase7_e2e_copy/frontend`, `CI=1 PYTHON="C:/Python314/python.exe" npm run test:e2e` | 51 passed (7.4m). |
| Staging compose config | Staging compose config validation with dummy local values | Passed. |
| Port cleanup | Connection probe to ports 8001 and 5174 before and after E2E | Both returned connection code 10061 before and after E2E; no listeners remained. |
| Frontend regression fix | Full frontend suite rerun after NotificationSettings fix | Initially exposed an introduced NotificationSettings infinite render loop; application code was fixed by using derived `useMemo` state; rerun passed 70/70. |

The stale 174 backend / 26 frontend / 6 E2E baseline is superseded by this table.

## E2E coverage

Seventeen spec files were included:

1. workforce
2. underwriting
3. role-accounts
4. registration
5. phase7-cash-status
6. multiline-policies
7. multiline-claims
8. marketplace
9. journey
10. insurer-crm
11. governance
12. dealer-network
13. customer-attribution
14. broker-network
15. application-workflows
16. analytics
17. acceptance

## Explicit end-to-end journeys

1. Customer quotation → offer selection → application submit → insurer approve → bank payment initiate/verify → policy issue → certificate download.
2. Dealer partnership approval → commission terms → dealer quotation → customer application → payment verification → policy issue → commission calculation.
3. Insurer manager invites employee → invitation acceptance → scoped access.

## Ten insurance categories

Migration `0006` categories are motor, health and medical, life, business and commercial, property and home, travel, marine and cargo, agriculture, personal accident, and liability.

They are represented across registries, questionnaires, underwriting/application schemas, quotation, workflow, policy, claims, and assessments. E2E includes dedicated multiline policy, claim, and assessment coverage; it does not include a separate end-to-end transaction for every category.

## Cross-tenant and RBAC checks

- Another customer's quotation returns 404.
- Another customer's application returns 404.
- Another customer's vehicle returns 404.
- Dealer cannot see an unrelated customer quotation.
- Customer cannot access platform ledger controls; returns 403.
- Anonymous payments return 401.
- Finance test account cannot access platform-only ledger controls; returns 403.

## Payment negative and adversarial controls

Backend tests cover:

- Webhook fail-closed.
- Invalid signatures.
- Missing signatures.
- Replay/duplicate protection.
- Invalid confirmations.
- Amount validation.
- Currency validation.

No live payment calls were made.

## Known untested or external areas

| Area | Status |
| --- | --- |
| M-Pesa/Flutterwave sandbox verification | BLOCKED BY EXTERNAL DEPENDENCY. Credentials, public HTTPS callbacks, webhook config, and IP allowlist are missing. |
| Insurer API integration | BLOCKED BY EXTERNAL DEPENDENCY. Real provider contracts, endpoints, credentials, and webhooks are missing. |
| Private object storage | BLOCKED BY EXTERNAL DEPENDENCY. Dependency/provider approval and provisioning are outstanding; no `django-storages` or `boto3` assumption. |
| Backup/restore, monitoring/alerting, rollback proof, staging acceptance, production deployment rehearsal | NOT IMPLEMENTED. Not performed; explicit approval and rehearsal are still required. |
| Regulatory/business approvals | REQUIRES PROFESSIONAL APPROVAL. Licensing, privacy/data protection, insurer/broker/dealer agreements, payment terms, customer terms, and KYC/AML are unresolved. |
| Accounting Option A | REQUIRES PROFESSIONAL APPROVAL. Principal-vs-agent, client-money segregation, payer of record, net settlement basis, commission account direction, and dormant `6000`/`7000` remain unresolved. No postings, mappings, reclassifications, or settlement journals are authorized without approval plus separate user authorization. |
| Report conflicts | `INSURECONNECT_ACCOUNTING_APPROVAL.md` conflicts with `INSURECONNECT_INDEPENDENT_STAGING_ACCEPTANCE_REPORT.md` on account codes. `INSURECONNECT_ACCOUNTING_CONSISTENCY_REVIEW.md` contains a stale commission claim; current tested code uses debit-based account `4000` reporting. |
| Staging/production acceptance | REQUIRES PROFESSIONAL APPROVAL. Not claimed. |

## Current work reflected in the baseline

- Broker content, moderation, reporting, saves, follows, enquiries, and public marketplace pages.
- Direct-to-insurer payment configuration endpoints with no platform custody, no journal changes, and fail-closed M-Pesa/card behavior without gateway config.
- Renewal case queue and notification preferences/deliveries.
- Protected multiline policy certificate downloads and renewal status guard from earlier pass.
- CI frontend lint/unit steps and staging DB-name correction from earlier pass.

## Conclusion

Local regression: **PASSED**.

Production go-live: **NOT APPROVED — NOT PRODUCTION READY.**

The baseline supports a controlled staging-progression decision only after explicit approval. It does not support staging acceptance, production acceptance, accounting approval, live payment use, or deployment authorization.
