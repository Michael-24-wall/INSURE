# INSURECONNECT — Direct-To-Insurer Payment Architecture

Date: 2026-11-22
Base HEAD: `b146e14c45b3c746cf8b4ad90cf61212a0a3aa23`

## Principle

INSURECONNECT is a marketplace/intermediary only. Customers pay the relevant insurer directly. The platform holds no premiums, is not an escrow or settlement agent, does not pool or distribute funds, does not settle claims, and does not make automatic commission deductions.

The current architecture records insurer-owned payment destinations and starts direct payment flows without taking custody of money. It does not change accounting postings, account mappings, reclassifications, settlement logic, or revenue recognition.

## Configuration Model

- Migration `0007_insurer_direct_payment_configuration` adds `InsurerPaymentSetting` in `backend/apps/payments/models.py`.
- `InsurerPaymentSetting` is scoped to one insurer and one method (`mpesa`, `card`, `bank`) with a unique insurer/method constraint.
- Status is `unverified`, `verified`, or `suspended`; `enabled` controls availability.
- Public destination metadata includes method, currency, paybill/bank/account/checkout URL, and customer instructions.
- `secret_reference` is a reference only. Raw secrets, API keys, passkeys, webhook secrets, and credentials are not stored in this model.
- Verification metadata records `verified_by`, `verified_at`, `updated_by`, and allowlist documentation status.
- `Payment` now carries `insurer` and `payment_setting` foreign keys so a direct payment record identifies the intended insurer and reviewed destination.

## Endpoints

| Endpoint | Purpose |
| --- | --- |
| `/api/v1/payments/insurer-settings/` | Insurer staff or platform admin list/create scoped payment settings. |
| `/api/v1/payments/insurer-settings/<uuid>/` | Retrieve, update, or delete a scoped payment setting; insurer cannot be changed after creation. |
| `/api/v1/payments/admin/insurer-settings/` | Platform-admin review list. |
| `/api/v1/payments/admin/insurer-settings/<uuid>/verify/` | Platform admin verifies a complete reviewed destination. |
| `/api/v1/payments/admin/insurer-settings/<uuid>/suspend/` | Platform admin suspends and disables a setting. |
| `/api/v1/payments/admin/insurer-settings/<uuid>/activate/` | Platform admin reactivates a reviewed setting. |
| `/api/v1/payments/direct/methods/?insurer=<uuid>` | Customer discovery of available direct methods for one active, verified insurer. |
| `/api/v1/payments/direct/initiate/` | Customer initiation of a direct insurer payment with required idempotency. |

`InsurerPaymentSettingViewSet` is role-scoped to insurer staff for their organizations or platform admins. Admin review actions require the authenticated platform administrator to be the named reviewer and write audit actions.

## Public Method Filtering

`DirectPaymentMethodsView` permits customers only and requires a valid `insurer` UUID. It returns no methods unless the insurer exists, is active, and has a verified organization.

A method is exposed only when:

- setting status is `verified`;
- `enabled` is true;
- currency is `KES`;
- destination metadata is complete;
- M-Pesa and card settings have documented allowlist review;
- the setting belongs to the exact insurer queried.

Unverified, suspended, disabled, incomplete, wrong-insurer, or unreviewed methods are not exposed.

## Initiation Flow

- Customer-only endpoint; requires `Idempotency-Key`.
- Payload validation resolves the exact insurer, method, and customer-owned application context.
- `resolve_direct_setting` requires an active insurer with a verified organization and a verified, enabled, complete setting for the exact insurer and method.
- M-Pesa and card initiation fail closed when the gateway is not configured.
- `Payment` records the insurer and payment setting, with method, amount, purpose, reference, provider metadata, and idempotency key.
- Existing idempotency keys are checked against user, insurer, setting, method, and application context before reuse.
- The returned/direct destination is insurer-owned; the platform does not receive or hold customer premiums.

## Secret Handling

- Only `secret_reference` is stored; the field is a pointer/reference and not a secret value.
- Serializer/service validation rejects raw secret-looking values and platform verification claims.
- No credential file, provider secret, passkey, webhook hash, or API key was added to the repository.
- Real secret storage and rotation remain staging/production responsibilities.

## Accounting And Custody Boundary

- No platform custody of premiums, claim excess, inspection fees, or other customer funds is implemented.
- No `FinanceJournalEntry`, posting, account mapping, reclassification, settlement journal, settlement posting, commission deduction, pooling, distribution, or revenue-recognition change was added.
- Existing Phase 7 finance/cash status remains read-only.
- Accounting Option A remains unapproved. Principal-versus-agent treatment, client-money segregation, payer of record, net settlement basis, commission account direction, and dormant accounts `6000`/`7000` remain unresolved.
- `INSURECONNECT_ACCOUNTING_APPROVAL.md` conflicts with `INSURECONNECT_INDEPENDENT_STAGING_ACCEPTANCE_REPORT.md` on account codes.
- `INSURECONNECT_ACCOUNTING_CONSISTENCY_REVIEW.md` contains a stale commission claim; current tested code uses debit-based account `4000` reporting.
- No accounting implementation is authorized without accountant/legal approval plus separate user authorization.

## External Blockers And Fail-Closed Behavior

- M-Pesa sandbox integration — BLOCKED BY EXTERNAL DEPENDENCY. Consumer key/secret, shortcode, passkey, public HTTPS callback URL, and IP allowlist are not supplied; no live calls were made.
- Flutterwave sandbox integration — BLOCKED BY EXTERNAL DEPENDENCY. Secret/public keys, webhook hash, and callback URL are not supplied; no live calls were made.
- M-Pesa and card direct initiation fail closed when gateway configuration is absent.
- Bank transfer configuration is destination metadata/instructions only; no platform settlement or reconciliation is performed.
- Insurer API integrations — BLOCKED BY EXTERNAL DEPENDENCY. Real insurer contracts, endpoints, credentials, and webhooks are absent.

## Test Evidence

- Focused payments regression: 39 tests passed.
- Full backend suite with temp DB `integrated_full.sqlite3`: `Ran 382 tests`, `OK`.
- Django check with temp DB `integrated_check.sqlite3`: `System check identified no issues (0 silenced).`
- `manage.py makemigrations --check --dry-run`: `No changes detected`.
- Frontend lint passed; `npx vitest run --maxWorkers=1`: 33 files passed, 70 tests passed.
- Production build via `npx vite build --outDir "C:/Users/Michael/AppData/Local/Temp/opencode/final_2_frontend_dist"` succeeded with existing chunk-size/outDir warnings only.
- Isolated E2E from `C:/Users/Michael/AppData/Local/Temp/opencode/phase7_e2e_copy/frontend`, `CI=1 PYTHON="C:/Python314/python.exe" npm run test:e2e`: 51 passed (7.4m).
- Ports `8001` and `5174` returned connection code `10061` before and after E2E; no listeners remained.

## Staging And Production Requirements

- Sanctioned sandbox credentials, public HTTPS callback URLs, webhook configuration, webhook hash verification, and IP allowlisting.
- Insurer payment terms, insurer/broker/dealer agreements, customer terms, and explicit confirmation of payer-of-record and direct-payment instructions.
- Approved secret storage and rotation for whatever `secret_reference` points to in each environment.
- Provider transaction export, reconciliation review, callback monitoring, alerting, audit review, and incident runbooks.
- Backup/restore rehearsal, rollback proof, staging acceptance, production deployment rehearsal, and explicit deployment authorization.
- Accountant/legal approval and separate user authorization before any accounting posting, mapping, or reclassification is implemented.

## Conclusion

The direct-to-insurer payment configuration, public filtering, admin review, and initiation boundary are implemented and locally tested. Funds remain outside platform custody, and accounting remains unchanged. Live M-Pesa/Flutterwave and insurer integrations remain externally blocked, and production use remains gated by security, regulatory, operational, and professional approvals.
