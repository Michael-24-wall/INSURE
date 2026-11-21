# INSURECONNECT Phase 2 Broker Network Implementation Report

Scope: Phase 2 only — INSURECONNECT broker network and insurer appointment management. Phase 3 transactional broker insurance workflows, commission calculations, accounting postings and non-motor expansion remain out of scope.

Status: Complete. All Phase 2 backend, frontend, unit and E2E validation passed. No production records were touched. No database reset was performed outside the isolated `backend/e2e.sqlite3` E2E database. No commit, push or deployment was made.

## Summary

Implemented a dedicated broker network layer on top of the accepted Phase 1 organisation and permission foundation:

- Added a first-class `BROKER` user role and broker registration endpoint.
- Added dedicated broker profiles, broker documents, insurer applications, application history, insurer appointments and appointment history.
- Added platform verification controls separate from insurer appointment approval.
- Added insurer-side broker management APIs scoped by organisation membership and the new `brokers` permission.
- Added per-insurer independent appointment lifecycle: approve, suspend, expire, renew and withdraw.
- Enforced that suspended, expired or withdrawn appointments cannot create referrals.
- Added a dedicated broker frontend workspace and insurer broker management page.
- Added backend unit tests and browser E2E tests covering registration, document handling, application workflows and appointment lifecycle.
- Preserved Phase 1 workforce flows and existing customer, insurer, dealer, claims, finance and marketplace flows.
- Kept all design tokens and existing visual language intact.
- No broker commission calculations, carrier accounting, ledger postings or Phase 3 behaviour were introduced.

## Backend changes

### New application

Created `backend/apps/broker_network/` and registered it in `backend/config/settings.py`.

Mounted APIs in `backend/config/urls.py`:

- `/api/v1/broker-network/`

### Data model and migrations

Migrations:

- `backend/apps/accounts/migrations/0006_alter_user_role.py`
- `backend/apps/broker_network/migrations/0001_initial.py`

Added:

- `User.Role.BROKER = "broker"`.
- `BrokerProfile`
  - One-to-one with `User`.
  - Optional link to `Organization` using the existing `AGENCY` organisation type.
  - Broker number, broker type, licence details, status, verification metadata and `can_operate`.
  - Status values: pending, more_info, verified, rejected, suspended.
- `BrokerDocument`
  - Broker-owned private file evidence with document type, original name, content type, size and review state.
- `BrokerApplication`
  - One broker application per insurer in an active state.
  - Tracks status, insurer, submission, review and decision metadata.
- `BrokerApplicationHistory`
  - Complete application status audit trail.
- `InsurerBrokerAppointment`
  - One insurer-specific appointment record per broker and insurer in an active state.
  - Tracks status, effective dates, expiry, suspension reason, renewal link and referral eligibility.
  - Status values: active, suspended, expired, withdrawn, renewed.
- `InsurerBrokerAppointmentHistory`
  - Complete appointment status audit trail.

Important constraints:

- `unique_active_broker_application` prevents duplicate live applications for the same broker and insurer.
- `unique_active_broker_appointment` prevents duplicate active insurer appointments for the same broker and insurer.
- Renewal records keep provenance through `renewal_of` and do not reuse the source application, preserving the application-to-appointment uniqueness rule.

### Permissions and authorisation

Extended `backend/apps/organizations/permissions.py`:

- Added `INSURER_PERMISSIONS["brokers"]`.
- Granted appropriately scoped broker access to insurer owner/admin/staff, underwriter, sales manager and broker relationship manager roles.
- Broker relationship manager retains the Phase 1 read-only rules.

Enforced in `backend/apps/broker_network/permissions.py`, `views.py` and `services.py`:

- Brokers can only view and mutate their own profile, documents, applications and appointments.
- Insurer users can only manage brokers for insurers where they have an active membership and the `brokers` permission.
- Platform admins retain platform-wide oversight.
- Unauthorised cross-broker or cross-insurer access returns `403` or `404` as appropriate without leaking existence.
- Only platform administrators can verify brokers and review broker documents.
- Broker registration does not grant operating authority.
- Regulated activity is blocked until `BrokerProfile.can_operate` is true.
- Referral eligibility is blocked unless at least one active insurer appointment permits referrals.

### Broker registration and APIs

Added `BrokerRegisterSerializer` and `BrokerRegisterView` in `backend/apps/accounts/`.

New auth endpoint:

- `POST /api/v1/auth/register/broker/`

Broker network endpoints:

- `GET/PATCH /api/v1/broker-network/brokers/`
- `GET /api/v1/broker-network/brokers/me/`
- `POST /api/v1/broker-network/brokers/{id}/verify/`
- `GET/POST/DELETE /api/v1/broker-network/documents/`
- `GET /api/v1/broker-network/documents/{id}/download/`
- `POST /api/v1/broker-network/documents/{id}/review/`
- `GET /api/v1/broker-network/insurers/`
- `GET/POST /api/v1/broker-network/applications/`
- `POST /api/v1/broker-network/applications/{id}/submit/`
- `POST /api/v1/broker-network/applications/{id}/withdraw/`
- `POST /api/v1/broker-network/applications/{id}/request-info/`
- `POST /api/v1/broker-network/applications/{id}/reject/`
- `POST /api/v1/broker-network/applications/{id}/approve/`
- `GET /api/v1/broker-network/applications/{id}/documents/`
- `GET /api/v1/broker-network/appointments/`
- `POST /api/v1/broker-network/appointments/{id}/suspend/`
- `POST /api/v1/broker-network/appointments/{id}/expire/`
- `POST /api/v1/broker-network/appointments/{id}/withdraw/`
- `POST /api/v1/broker-network/appointments/{id}/renew/`
- `GET /api/v1/broker-network/dashboard/`
- `GET /api/v1/broker-network/referral-eligibility/`

### Workflow services

Implemented in `backend/apps/broker_network/services.py`:

- `assert_broker_can_operate`
- `assert_broker_can_refer`
- `verify_broker`
- `review_document`
- `submit_application`
- `request_application_info`
- `reject_application`
- `withdraw_application`
- `approve_application`
- `suspend_appointment`
- `expire_appointment`
- `withdraw_appointment`
- `renew_appointment`
- `expire_due_appointments`

All state transitions write history records, emit audit logs and send in-app notifications to the relevant party.

Key business rules enforced:

- Approval by one insurer creates only that insurer's appointment.
- An application under review by one insurer does not block an application to another insurer.
- Rejection or withdrawal does not create an appointment.
- Suspension, expiry or withdrawal of one insurer appointment does not affect other insurers.
- Renewal creates a new active appointment and marks the old appointment as renewed.
- Suspended, expired or withdrawn appointments are excluded from referral eligibility.

### Secure files and auditability

- Broker document uploads use `ValidatedFileField` rules from the common layer.
- Broker document downloads use `protected_file_response` with private, no-store responses.
- Documents are scoped by broker ownership or platform administration.
- Audit actions added for broker registration, profile verification, document upload/review/delete, application lifecycle and appointment lifecycle.
- Notifications use the existing in-app notification service.

### Test accounts and seeds

Updated:

- `backend/apps/common/test_accounts.py`
- `backend/apps/common/management/commands/seed_test_accounts.py`

The broker QA account now uses the real `broker` role, home `/broker`, label `Insurance broker`, and a verified broker profile linked to the existing QA agency organisation. This replaced the previous Phase 1 substitute where broker was mapped to agent.

`npm run prepare:e2e` regenerated:

- `backend/e2e.sqlite3`
- `backend/.test-accounts.e2e.json`
- `INSURECONNECT_TEST_CREDENTIALS_E2E.md`

Only isolated E2E data was regenerated.

## Frontend changes

### Registration

Updated `frontend/src/pages/public/Register.jsx`:

- Added a Broker account option.
- Added `/register/broker` alias route.
- Posts to `/auth/register/broker/`.
- Added broker type, brokerage name, licence number, licence expiry, country, county and address fields.
- Shows broker number and pending verification state after account creation.
- Clearly states that registration does not grant selling authority.

### Routing and navigation

Updated:

- `frontend/src/App.jsx`
- `frontend/src/components/Layout.jsx`
- `frontend/src/lib/constants.js`

Added routes:

- `/register/broker`
- `/provider/brokers`
- `/broker`
- `/broker/applications`
- `/broker/appointments`
- `/broker/documents`

Added broker role constants and role labels using the existing visual system.

### New pages

Added broker workspace pages:

- `frontend/src/pages/broker/BrokerDashboard.jsx`
  - Verification state, operating rights, application counts, active appointments and independent approval guidance.
- `frontend/src/pages/broker/BrokerApplications.jsx`
  - Apply to insurers, submit, withdraw and view application status/history.
- `frontend/src/pages/broker/BrokerAppointments.jsx`
  - Appointment list, status and renewal action.
- `frontend/src/pages/broker/BrokerDocuments.jsx`
  - Upload and manage broker evidence.

Added insurer page:

- `frontend/src/pages/provider/BrokerManagement.jsx`
  - Broker list, applications, appointments, document review and approve/reject/request-info/suspend/expire/withdraw/renew actions.

All pages reuse existing `Button`, `Alert`, `Modal`, `PageHeader`, `StatusBadge`, `Input`, `Select`, `Textarea` and `EmptyState` design-system components. No new colour tokens or visual theme were introduced.

## Tests added

### Backend

`backend/apps/broker_network/tests.py` now contains 12 focused tests covering:

- Broker registration creates a pending profile without operating rights.
- Unverified brokers cannot create applications.
- Application submission and insurer info request history.
- Insurer rejection without appointment creation.
- Application approval creates an insurer-specific appointment.
- Suspending one appointment does not affect another.
- Expiry blocks referrals and renewal restores eligibility.
- Expired and suspended appointments cannot create referrals.
- Cross-broker document/application isolation.
- Cross-insurer application approval isolation.
- Document upload, review and private download.
- Renewal after expiry works for approval-created appointments.

### E2E

Added:

- `frontend/e2e/broker-network.spec.js`
- Broker registration E2E coverage in `frontend/e2e/registration.spec.js`

Extended helpers:

- `frontend/e2e/helpers.js` now supports broker registration labels, fields and submit button.

Broker E2E coverage validates:

- Broker can sign in and reach every broker workspace page.
- Insurer admin can reach broker network management.
- Broker application submission and insurer approval.
- Broker referral eligibility after approval.
- Suspension blocks referrals.
- Expiry blocks referrals.
- Renewal creates a new active appointment and marks the original appointment as renewed.

## Issue found and fixed during validation

The first full E2E run exposed a real renewal defect:

- Renewing an appointment originally created by insurer approval reused `appointment.application`.
- `InsurerBrokerAppointment.application` is unique, so renewal attempted to insert a second appointment with the same application and raised `UNIQUE constraint failed`.
- Fixed in `backend/apps/broker_network/services.py` by setting `application=None` on the renewal record while preserving provenance through `renewal_of`.
- Added a backend regression test using an approval-created appointment.
- Updated E2E assertions to verify the original appointment becomes `renewed` and the new renewal is `active`.
- Re-ran focused backend tests, broker E2E, full backend tests and full E2E suite after the fix.

## Validation evidence

All commands were run from the workspace root unless noted.

| Command | Result |
| --- | --- |
| `python manage.py check` (from `backend/`) | `System check identified no issues (0 silenced).` |
| `python manage.py makemigrations --check --dry-run` (from `backend/`) | `No changes detected` |
| `python manage.py test apps.broker_network --noinput` (from `backend/`) | `12` tests passed |
| `python manage.py test apps --noinput` (from `backend/`) | `237` tests passed |
| `npm run lint` (from `frontend/`) | ESLint passed |
| `npm test -- --run` (from `frontend/`) | `12` files, `31` tests passed |
| `npm run build` (from `frontend/`) | Vite production build succeeded |
| `npm run prepare:e2e` (from `frontend/`) | Isolated E2E database and test accounts regenerated |
| `npx playwright test --config=e2e/playwright.config.js` (from `frontend/`) | `28` tests passed |

E2E suite includes the existing Phase 1 and marketplace journeys plus the new broker registration and broker network flows.

## Non-blocking warnings observed

- Vite test warnings about deprecated `esbuild`/`oxc` options from the React plugin. This is pre-existing and did not fail tests.
- Vite build warning about large chunks. This is pre-existing and did not fail the build.
- Django test warning about a missing `backend/staticfiles/` directory. This is pre-existing and did not fail tests.
- Expected `403`, `404` and `400` request logs appear during negative authorisation and validation tests.

## Out of scope and not started

- Phase 3 broker-issued motor insurance transaction flows.
- Broker commission calculations.
- Carrier accounting postings or ledger integration.
- Non-motor insurance products.
- SMS delivery claims. No real SMS provider was configured or verified.
- Production data changes, commits, pushes or deployments.

## Key files

Backend:

- `backend/config/settings.py`
- `backend/config/urls.py`
- `backend/apps/accounts/models.py`
- `backend/apps/accounts/serializers.py`
- `backend/apps/accounts/views.py`
- `backend/apps/accounts/urls.py`
- `backend/apps/accounts/migrations/0006_alter_user_role.py`
- `backend/apps/organizations/permissions.py`
- `backend/apps/broker_network/`
- `backend/apps/common/test_accounts.py`
- `backend/apps/common/management/commands/seed_test_accounts.py`

Frontend:

- `frontend/src/App.jsx`
- `frontend/src/components/Layout.jsx`
- `frontend/src/lib/constants.js`
- `frontend/src/pages/public/Register.jsx`
- `frontend/src/pages/broker/`
- `frontend/src/pages/provider/BrokerManagement.jsx`
- `frontend/e2e/helpers.js`
- `frontend/e2e/registration.spec.js`
- `frontend/e2e/broker-network.spec.js`

Report:

- `INSURECONNECT_PHASE2_BROKER_NETWORK_REPORT.md`
