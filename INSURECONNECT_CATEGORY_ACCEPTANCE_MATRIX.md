# INSURECONNECT CATEGORY ACCEPTANCE MATRIX

## Status

`STAGE 10 COMPLETE — LOCAL ACCEPTANCE ONLY. PRODUCTION READINESS NOT CLAIMED.`

This is the final classification matrix for the all-ten-category implementation. `Tested` means passing local automated evidence, not live provider, staging, or production acceptance.

## Legend

- `Implemented` — code and wiring exist for the stated capability.
- `Tested` — passing local automated evidence covers the stated capability.
- `Partially tested` — local evidence exists but does not cover the full browser/live journey.
- `Blocked by external dependency` — local implementation cannot pass final operational acceptance without external credentials, integrations, callbacks, storage, or approvals.
- `Not implemented` — required capability is absent.

## Final Matrix

| Category | Product configuration | Marketplace publication | Category-specific quotation | Underwriting | Applications | Documents | Direct payment | Policy issuance | Claims | Renewals | Customer tracking | Insurer workspace | Broker workflow | Backend tests | Frontend tests | Browser E2E tests | Outstanding external dependencies |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Motor | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested locally | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Partially tested | Implemented, Tested | Implemented, Partially tested | Tested | Tested | Partially tested | Live M-Pesa/Flutterwave sandbox, callbacks, IP allowlist, insurer APIs, private storage, staging, legal/accounting approval |
| Health & Medical | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested locally | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Partially tested | Implemented, Tested | Implemented, Partially tested | Tested | Tested | Partially tested | Live gateway sandbox, callbacks, insurer APIs/pricing/products, sensitive-data approval, private storage, staging, legal/accounting approval |
| Life | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested locally | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Partially tested | Implemented, Tested | Implemented, Partially tested | Tested | Tested | Partially tested | Live gateway sandbox, callbacks, insurer APIs/pricing/products, beneficiary-data approval, private storage, staging, legal/accounting approval |
| Business & Commercial | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested locally | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Partially tested | Implemented, Tested | Implemented, Partially tested | Tested | Tested | Partially tested | Live gateway sandbox, callbacks, insurer APIs/pricing/products, private storage, staging, legal/accounting approval |
| Property & Home | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested locally | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Partially tested | Implemented, Tested | Implemented, Partially tested | Tested | Tested | Partially tested | Live gateway sandbox, callbacks, insurer APIs/pricing/products, valuation/inspection providers, private storage, staging, legal/accounting approval |
| Travel | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested locally | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Partially tested | Implemented, Tested | Implemented, Partially tested | Tested | Tested | Partially tested | Live gateway sandbox, callbacks, insurer APIs/pricing/products, private storage, staging, legal/accounting approval |
| Marine & Cargo | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested locally | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Partially tested | Implemented, Tested | Implemented, Partially tested | Tested | Tested | Partially tested | Live gateway sandbox, callbacks, insurer APIs/pricing/products, surveyors/carriers, private storage, staging, legal/accounting approval |
| Agriculture | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested locally | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Partially tested | Implemented, Tested | Implemented, Partially tested | Tested | Tested | Partially tested | Live gateway sandbox, callbacks, insurer APIs/pricing/products, weather/yield data if enabled, private storage, staging, legal/accounting approval |
| Personal Accident | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested locally | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Partially tested | Implemented, Tested | Implemented, Partially tested | Tested | Tested | Partially tested | Live gateway sandbox, callbacks, insurer APIs/pricing/products, private storage, staging, legal/accounting approval |
| Liability | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Tested locally | Implemented, Tested | Implemented, Tested | Implemented, Tested | Implemented, Partially tested | Implemented, Tested | Implemented, Partially tested | Tested | Tested | Partially tested | Live gateway sandbox, callbacks, insurer APIs/pricing/products, legal notices/defense providers, private storage, staging, legal/accounting approval |

## Classification Notes

- All ten categories are locally implemented and tested across configuration, publication, category-specific questionnaire/application/underwriting metadata, documents, direct-to-insurer payment wiring, multiline policy issuance, category claim types, and generic multiline renewal.
- `Direct payment` is `Tested` for local insurer-owned destination, fail-closed configuration, tenant isolation, idempotency, verification, and receipt behavior. Live M-Pesa/Flutterwave success remains `Blocked by external dependency`.
- `Renewals` is `Tested` for generic multiline renewal cases and category-specific renewal mode metadata. Travel uses `new_trip`, Marine & Cargo uses `repeat_shipment`, and Agriculture uses `seasonal` instead of a conventional `renew` label.
- `Customer tracking` and `Broker workflow` are `Partially tested`: frontend routes/pages and generic backend workflows are covered, but there is no full per-category browser transaction or category-specific broker transaction E2E.
- `Browser E2E tests` are `Partially tested` by design: all ten public category discovery pages and query-parameter normalization are covered, while the full transaction journey is browser-tested only for Motor.
- No category is classified `Implemented` for live production operation. External dependencies and professional approvals remain explicit in `INSURECONNECT_REMAINING_BLOCKERS.md`.

## Gate Rules

A category may be marked fully operational in production only when all lifecycle stages are implemented, live external integrations are configured and accepted, and accounting/legal/regulatory approvals are recorded. Database models, API endpoints, frontend pages, status-label changes, duplicated motor workflows, placeholder cards, and page-opening tests do not qualify as completion.
