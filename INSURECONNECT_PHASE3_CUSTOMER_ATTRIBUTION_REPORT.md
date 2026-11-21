# INSURECONNECT Phase 3 Customer Attribution Implementation Report

Scope: Phase 3 only — broker referral links, explicit customer consent, customer attribution records, broker/customer/admin visibility, attribution change workflow, workflow propagation and insurer CRM attribution visibility. Commission calculations, accounting postings, non-motor expansion and production operations remain out of scope.

Status: Complete. All Phase 3 backend, frontend, unit and E2E validation passed. No production records were touched. No database reset was performed outside the isolated `backend/e2e.sqlite3` E2E database. No commit, push or deployment was made.

## Summary

Implemented a dedicated customer attribution layer on top of the accepted Phase 1 permission and Phase 2 broker network foundations:

- Added a first-class `customer_attribution` backend application without changing existing model schemas.
- Added broker referral codes scoped to broker plus insurer, with one active referral code per broker/insurer pair.
- Added public referral validation that never trusts browser-supplied broker IDs, appointment IDs or attribution values.
- Added explicit customer consent capture at public registration using the exact consent text recorded in the attribution record.
- Made invalid, expired, suspended, unauthorised, mismatched-insurer and unconsented referral links fail soft so valid direct registration still succeeds.
- Added customer, broker and platform-admin views for attribution history and referral visibility.
- Added customer-confirmed attribution change requests that remain `pending_review` until platform-admin approval.
- Added workflow attribution propagation into quotation requests, applications, agent-created workflows and dealer-created workflows.
- Added insurer CRM-visible broker attribution on quotation and application detail views.
- Added public referral throttling, generic errors and hashed validation-attempt logging.
- Added backend, frontend unit and browser E2E tests.
- Preserved Phase 1 and Phase 2 behaviour and all existing customer, insurer, dealer, claims, finance and marketplace flows.
- Kept all design tokens and existing visual language intact.

## Backend changes

### New application

Created `backend/apps/customer_attribution/` and registered it in `backend/config/settings.py`.

Mounted APIs in `backend/config/urls.py`:

- `/api/v1/customer-attribution/`

Added public referral throttle scopes:

- `THROTTLE_REFERRAL`
- `THROTTLE_REFERRAL_USER`

### Data model and migrations

Migration:

- `backend/apps/customer_attribution/migrations/0001_initial.py`

Added:

- `BrokerReferralCode`
  - Broker, insurer, generated `REF-...` code, label, status, expiry, creator and last-used timestamp.
  - Status values: active, disabled, expired.
  - Constraint `unique_active_broker_referral_code` allows only one active code per broker and insurer.
- `CustomerReferral`
  - Customer, resolved broker/insurer/appointment, referral source, status, consent metadata and attribution timestamp.
  - Status values: active, pending_review, superseded, revoked, expired, rejected.
  - Source values: referral_code, broker_selection, change_request.
  - Constraint `unique_active_customer_referral`.
- `CustomerAttribution`
  - Customer, broker, insurer, optional referral, source, status, consent version and review metadata.
  - Status values: active, superseded, revoked, change_pending.
  - Source values: referral_code, broker_selection, change_request.
  - Constraint `unique_active_customer_attribution`.
- `AttributionHistory`
  - Complete attribution status audit trail.
- `AttributionChangeRequest`
  - Customer-confirmed revoke or replace requests with platform-admin review state.
  - Status values: pending, approved, rejected, withdrawn.
  - Action values: revoke, replace.
  - `customer_confirmed` and `customer_confirmed_at` preserve explicit customer confirmation.
- `WorkflowAttribution`
  - Links quotation requests or applications to the customer, insurer, referral, attribution and broker.
  - Source values: direct, broker_referral.
  - Check constraint requires a workflow object.
- `ReferralValidationAttempt`
  - Hashed code fingerprint, reason and endpoint only; no raw code or sensitive URL data.

Consent constants:

- `REFERRAL_CONSENT_VERSION = "broker-attribution-v1"`
- Exact consent text shared by the public registration UI and stored attribution records.

### Permissions and authorisation

Enforced in `backend/apps/customer_attribution/views.py` and `services.py`:

- Public referral lookup only validates a code and optional insurer; it never returns customer data.
- Referral creation requires an operating broker and an active insurer appointment that permits referrals.
- A browser-supplied insurer is used only to fail closed when it mismatches the backend-validated code insurer.
- Customers can view only their own attribution records and change requests.
- Brokers can view only their own referral codes and customer referrals.
- Insurer and platform-admin views are separated from broker and customer views.
- Platform admins retain oversight and are the only users allowed to approve or reject attribution change requests.
- Admin referral, attribution, change-request and validation-attempt viewsets are read-only except the explicit review actions.
- Unauthorised cross-role access returns `403` or `404` without leaking existence.

### APIs

Public and customer endpoints:

- `GET /api/v1/customer-attribution/public/referrals/{code}/`
- `GET /api/v1/customer-attribution/me/`

Broker endpoints:

- `GET/POST /api/v1/customer-attribution/referral-codes/`
- `POST /api/v1/customer-attribution/referral-codes/{id}/rotate/`
- `POST /api/v1/customer-attribution/referral-codes/{id}/disable/`
- `GET /api/v1/customer-attribution/referrals/`
- `GET/POST /api/v1/customer-attribution/change-requests/`
- `POST /api/v1/customer-attribution/change-requests/{id}/withdraw/`

Platform/workflow endpoints:

- `GET /api/v1/customer-attribution/workflow-attributions/`
- `GET /api/v1/customer-attribution/admin/referrals/`
- `GET /api/v1/customer-attribution/admin/attributions/`
- `GET /api/v1/customer-attribution/admin/change-requests/`
- `POST /api/v1/customer-attribution/admin/change-requests/{id}/approve/`
- `POST /api/v1/customer-attribution/admin/change-requests/{id}/reject/`
- `GET /api/v1/customer-attribution/admin/validation-attempts/`

### Workflow services

Implemented in `backend/apps/customer_attribution/services.py`:

- `hash_identifier`
- `record_validation_attempt`
- `_fail_referral`
- `validate_referral_code`
- `create_broker_referral_code`
- `rotate_referral_code`
- `set_referral_code_status`
- `_consent_fields`
- `create_customer_referral`
- `_create_customer_referral`
- `create_pending_referral_for_change`
- `_create_pending_referral`
- `_attribution_history`
- `review_change_request`
- `withdraw_change_request`
- `record_workflow_attribution`
- `broker_referral_counts`

Key business rules enforced:

- Referral codes are created only from a verified, operating broker with an eligible active appointment.
- Duplicate active referral codes are rejected with a controlled `400` instead of reaching a database integrity error.
- Referral validation checks code existence, status, expiry, broker operating rights, appointment status, referral eligibility and insurer match.
- Failed referral validation uses generic public errors and records only hashed attempt metadata.
- Successful referred registration creates a `CustomerReferral`, `CustomerAttribution` and `AttributionHistory` atomically.
- Invalid or unconsented referrals do not block registration.
- Change requests require explicit customer confirmation.
- Approved revoke requests revoke the active attribution.
- Approved replace requests activate a pending replacement referral and revoke/supersede the previous attribution.
- Workflow attribution reuses the active customer attribution for the customer and insurer, or records a direct customer workflow when no active attribution exists.

### Customer registration integration

Updated `backend/apps/accounts/views.py`:

- `CustomerRegisterView` reads raw request fields without changing `CustomerRegisterSerializer`.
- Accepted raw fields:
  - `referral_code` or `ref`
  - `consent_to_referral_attribution`
  - `insurer`
- No-consent attempts with a referral code are logged with reason `consent_not_granted`.
- `_register_response(user, verification_token, referral_summary=None, referral_warning=None)` returns:
  - `referral` for successful attributed registration.
  - `referral_warning` for invalid, expired, mismatched, unauthorised or unconsented referral links.
- Public account creation behaviour, email verification token behaviour and all other registration endpoints remain unchanged.

### Workflow and insurer CRM propagation

Updated:

- `backend/apps/insurance/serializers.py`
  - `BrokerAttributionMixin`
  - Adds `broker_attribution` to `QuotationRequestSerializer` and `ApplicationSerializer`.
- `backend/apps/insurance/views.py`
  - Calls `record_workflow_attribution(...)` on quotation request, application and agent workflow creates.
- `backend/apps/business_network/views.py`
  - Calls `record_workflow_attribution(quotation_request=req)` in `DealerQuotationRequestView`.
- `backend/apps/broker_network/views.py`
  - Broker dashboard counts merged with `broker_referral_counts(broker)`.

## Frontend changes

### Public registration

Updated `frontend/src/pages/public/Register.jsx`:

- Supports `/register?ref={code}` and `/register?ref={code}&insurer={id}`.
- Also accepts `referral_code` as a query-string alias.
- Shows a fail-soft referral banner with broker and insurer names.
- Shows an invalid-referral warning without disabling the form.
- Adds the exact consent checkbox and links registration submission to broker attribution only when consent is granted.
- Submits `referral_code`, `insurer` and `consent_to_referral_attribution` for customer registrations.
- Shows successful broker attribution or referral warning in the post-registration modal.
- Existing customer, insurer, dealership and broker registration behaviour remains unchanged.

### New pages

Added:

- `frontend/src/pages/broker/BrokerReferrals.jsx`
  - Create referral links for eligible insurers.
  - Copy, rotate and disable actions.
  - Referral code list and masked customer referral list.
  - Link counts and workflow status badges.
- `frontend/src/pages/customer/CustomerAttribution.jsx`
  - Active attribution, referral history, change requests and customer-confirmed change actions.
- `frontend/src/pages/admin/Attribution.jsx`
  - Platform oversight of referrals, attributions, change requests and validation attempts.
  - Admin approve/reject actions for customer change requests.

### CRM and navigation

Updated:

- `frontend/src/App.jsx`
  - Added `/app/attribution`, `/broker/referrals` and `/admin/attribution` routes.
- `frontend/src/components/Layout.jsx`
  - Added navigation and title entries for the new pages.
- `frontend/src/pages/broker/BrokerDashboard.jsx`
  - Added referrals link/stat.
- `frontend/src/pages/QuotationDetail.jsx`
  - Added insurer CRM broker attribution card.
- `frontend/src/pages/ApplicationDetail.jsx`
  - Added insurer CRM broker attribution card.

All pages reuse existing design-system components and the accepted design tokens: primary `#174A8B`, navy `#102F59`, secondary `#2868B2`, light blue `#EAF2FC`, orange `#F47B20`, background `#F5F8FC` and white `#FFFFFF`. No new visual theme was introduced.

## Tests added

### Backend

`backend/apps/customer_attribution/tests.py` contains 6 focused tests covering:

- Active appointment requirement for referral code creation.
- Duplicate active referral codes rejected with `400`.
- Public referral lookup resolves broker and insurer safely.
- Invalid or unconsented referrals do not create attribution.
- Consent-based registration creates referral, attribution and consent metadata.
- Customer change request followed by platform-admin approval revokes attribution.
- Workflow attribution follows a referred customer into a quote request.
- Scoped broker, customer, admin and workflow listing access.

### Frontend unit tests

Added `frontend/src/pages/public/Register.test.jsx` covering:

- Valid referral banner and consent checkbox are shown.
- Registration payload includes explicit consent for a valid referral.
- Invalid referral shows a warning and does not block registration.

### E2E

Added `frontend/e2e/customer-attribution.spec.js` covering:

- Broker appointment eligibility.
- Referral code creation or reuse.
- Public referral lookup.
- Public registration with referral and consent.
- Registration response attribution summary.
- Email verification.
- Customer attribution API verification.
- Broker referrals page masked-email visibility.

Updated `frontend/e2e/backend-config.mjs` with high referral throttle env overrides for isolated E2E runs.

## Issues found and fixed during validation

- Missing validation attempt on no-consent registration:
  - Added `record_validation_attempt(..., "consent_not_granted", "registration")` to `CustomerRegisterView`.
- Admin workflow listing returned `401`:
  - Added admin authentication before the listing call in the focused backend test.
- E2E duplicate broker application:
  - Initial new E2E spec always created a broker application and hit the Phase 2 unique-active-application rule on repeated runs.
  - Updated the spec to reuse an eligible active appointment when one already exists.
- Duplicate active referral code returned `500`:
  - Added a controlled service-level validation in `create_broker_referral_code`.
  - Duplicate active codes now return `400` with guidance to rotate or disable the existing code.
  - Added a backend regression test.
- E2E list pages appeared empty:
  - Several new pages passed the whole Axios response to `listData`.
  - Fixed to pass `.data` in `BrokerReferrals.jsx`, `CustomerAttribution.jsx` and `Attribution.jsx`.
- E2E masked-email assertion matched multiple elements:
  - Replaced the short `e2` text match with `/e2\*+@example\.com/`.
- Full E2E initially failed after a killed run left stale reused servers:
  - Reran with `CI=1 npm run test:e2e` so Playwright started fresh backend and frontend servers.
  - Final full suite passed all `29` tests.

## Validation evidence

All commands were run from the workspace root unless noted.

| Command | Result |
| --- | --- |
| `python manage.py check` (from `backend/`) | `System check identified no issues (0 silenced).` |
| `python manage.py makemigrations --check --dry-run` (from `backend/`) | `No changes detected` |
| `.venv/Scripts/python.exe manage.py test apps.customer_attribution --verbosity 1` (from `backend/`) | `6` tests passed |
| `.venv/Scripts/python.exe manage.py test --verbosity 1 --parallel 4` (from `backend/`) | `243` tests passed |
| `npm run lint` (from `frontend/`) | ESLint passed |
| `npm test` (from `frontend/`) | `13` files, `33` tests passed |
| `npm run build` (from `frontend/`) | Vite production build succeeded |
| `npm run prepare:e2e` (from `frontend/`) | Isolated E2E database and test accounts regenerated as part of `npm run test:e2e` |
| `CI=1 npm run test:e2e` (from `frontend/`) | `29` tests passed |

The E2E suite includes existing Phase 1, marketplace, registration, broker network and role journeys plus the new customer attribution journey.

## Non-blocking warnings observed

- Vite test warnings about deprecated `esbuild`/`oxc` options from the React plugin. Pre-existing and did not fail tests.
- Vite build warning about large chunks. Pre-existing and did not fail the build.
- Django test warning about a missing `backend/staticfiles/` directory. Pre-existing and did not fail tests.
- Expected `400`, `401`, `403`, `404` and `429`-style negative-path logs appear during validation and E2E tests.
- Expected invalid-referral warning is logged during the focused backend test.

## Out of scope and not started

- Broker commission calculations.
- Carrier accounting postings or ledger integration.
- Policy issuance, claims, finance or marketplace behaviour changes beyond attribution visibility and propagation.
- Non-motor insurance products.
- Real SMS or email provider configuration.
- Production data changes, commits, pushes or deployments.

## Key files

Backend:

- `backend/config/settings.py`
- `backend/config/urls.py`
- `backend/apps/accounts/views.py`
- `backend/apps/insurance/serializers.py`
- `backend/apps/insurance/views.py`
- `backend/apps/business_network/views.py`
- `backend/apps/broker_network/views.py`
- `backend/apps/customer_attribution/`
- `backend/apps/customer_attribution/migrations/0001_initial.py`

Frontend:

- `frontend/src/App.jsx`
- `frontend/src/components/Layout.jsx`
- `frontend/src/pages/public/Register.jsx`
- `frontend/src/pages/public/Register.test.jsx`
- `frontend/src/pages/broker/BrokerReferrals.jsx`
- `frontend/src/pages/broker/BrokerDashboard.jsx`
- `frontend/src/pages/customer/CustomerAttribution.jsx`
- `frontend/src/pages/admin/Attribution.jsx`
- `frontend/src/pages/QuotationDetail.jsx`
- `frontend/src/pages/ApplicationDetail.jsx`
- `frontend/e2e/backend-config.mjs`
- `frontend/e2e/customer-attribution.spec.js`

Report:

- `INSURECONNECT_PHASE3_CUSTOMER_ATTRIBUTION_REPORT.md`
