# INSURECONNECT E2E Test Report

## Summary

- **Date:** 18 November 2026
- **Command:** `npm run test:e2e` from `frontend/`
- **Result:** **20 passed, 0 failed** (1.9 minutes)
- **Database:** disposable `backend/e2e.sqlite3`, reset and reseeded before the run
- **Browser:** Playwright Chromium using system Chrome, one worker
- **External services:** none; no live payments, SMS, email, or storage were used

The suite covers dealer network workflows, the customer application-to-policy journey, customer/insurer/dealership registration, API tenant isolation, and every supported role account.

## Coverage

| Spec file | Tests | Result | Coverage |
| --- | ---: | --- | --- |
| `frontend/e2e/dealer-network.spec.js` | 1 | Passed | Dealer partnership, customer quotation, commission terms |
| `frontend/e2e/journey.spec.js` | 2 | Passed | Quotation to paid policy; API RBAC and tenant isolation |
| `frontend/e2e/registration.spec.js` | 3 | Passed | Customer, insurer, and dealership registration and verification |
| `frontend/e2e/role-accounts.spec.js` | 14 | Passed | All 13 QA role accounts plus finance ledger denial |

## Role account coverage

Verified sign-in and role workspace access for:

- Platform super admin
- Platform admin
- Insurer admin
- Insurer staff
- Underwriter
- Claims officer
- Finance officer
- Vehicle inspector
- Insurance agent
- Insurance broker
- Dealer admin
- Dealer staff
- Customer

The finance test account can reach its workspace dashboard but receives **403** from `/api/v1/finance/ledger/balances/`, confirming platform-only ledger controls remain restricted.

## First-run investigation

The first full run had three cold-start timeouts at the 15-second Playwright expectation limit:

- Dealer login remained at `/login` during `dealer-network.spec.js`.
- Customer login remained at `/login` during `journey.spec.js`.
- The account-created step timed out during `registration.spec.js`.

Direct Django login was measured at approximately **0.707s**, so this was not backend authentication latency. A targeted rerun of the three failing spec files passed **6/6**, followed by the complete suite passing **20/20** without weakening assertions or increasing the timeout.

No application behavior, accounting logic, or security control was changed to obtain a passing result.

## Integration-readiness check

`python manage.py check_integrations` completed without printing secrets and reported:

- M-Pesa Daraja: missing sandbox configuration.
- Flutterwave cards: missing sandbox configuration.
- Email delivery: **READY** using local SMTP.
- SMS delivery: provider adapter not implemented.
- Private S3-compatible storage: not activated.
- Integration secret encryption: `CREDENTIAL_ENCRYPTION_KEY` missing/placeholder.

E2E forces the console email backend and in-app notifications, so this suite does not send external email even though the local `.env` has SMTP configured. No external accounts, paid services, or production data were created or modified. The remaining payment/storage gaps are expected for local/E2E testing.

## Validation commands

```bash
cd frontend
npm run test:e2e

cd ../backend
python manage.py check
python manage.py check_integrations
python manage.py test
```

## Remaining external-test blockers

- M-Pesa and Flutterwave require sandbox credentials and public HTTPS callbacks.
- Email requires an approved SMTP test account and enabling the email channel.
- SMS requires a provider adapter, sender ID, credentials, retries, and delivery receipts.
- S3-compatible storage requires explicit approval, dependency review, private-bucket policy, encryption, and file-migration approval.
