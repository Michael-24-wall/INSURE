# INSURECONNECT Phase 4 Insurer CRM Implementation Report

Scope: Phase 4 only — insurer customer management, application assignment, work queues, underwriting workflow history, document requests, internal notes, customer communication history, manager dashboards and role-aware frontend workspaces. Accounting postings, commission changes, non-motor transaction engines and production operations remain out of scope.

Status: Complete. All Phase 4 backend, frontend unit, browser E2E, migration and regression validation passed. No production records were touched. No database reset was performed outside the isolated `backend/e2e.sqlite3` E2E database. No commit, push or deployment was made.

## Summary

Implemented a dedicated insurer CRM layer on top of the accepted Phase 1 permissions and the existing motor quote-to-policy workflow:

- Added a first-class `insurer_crm` backend application without changing existing application model schemas.
- Added application assignment with insurer scoping, assignee eligibility checks, reassignment history, unassignment and automatic assignment release when membership becomes inactive.
- Added immutable status history for application submission, review, more information, approval, rejection, withdrawal and policy issuance.
- Added customer document requests with requested, submitted, verified and rejected states driven by real records.
- Added customer communication history for assignment, status changes, documents and underwriting messages.
- Added insurer-internal customer notes with visibility controls; notes are never exposed in the customer journey API.
- Added role-aware insurer dashboards, application queues, customer lists, team workload and my-work APIs.
- Added frontend CRM overview, work queue, customer directory, team workload, underwriting detail and customer application journey screens.
- Preserved existing `Application.Status` values and the existing quote, application, payment, policy, claims and finance workflows.
- Preserved Phase 1 tenant scoping, read-only roles and existing permission matrix.
- Kept the approved design tokens and existing visual language intact.
- Added backend tests and a browser E2E test that use real backend records.

## Backend changes

### New application

Created `backend/apps/insurer_crm/` and registered it in `backend/config/settings.py`.

Mounted APIs in `backend/config/urls.py`:

- `/api/v1/insurer-crm/`

### Data model and migrations

Migration:

- `backend/apps/insurer_crm/migrations/0001_initial.py`

Added:

- `ApplicationAssignment`
  - One active assignment per application, insurer-scoped.
  - Current assignee, assigning manager, previous assignee, reason, timestamp and active flag.
- `ApplicationAssignmentHistory`
  - Assigned, reassigned, removed and deactivated events with actor and reason.
- `ApplicationStatusHistory`
  - From status, to status, actor, reason, source and timestamp.
  - Reuses existing `Application.Status` values.
- `ApplicationDocumentRequest`
  - Real insurer-requested customer documents with reference metadata.
  - Status values: requested, submitted, verified, rejected.
  - Reviewer notes and optional due date.
- `CustomerNote`
  - Insurer-internal notes linked to customer and optional application.
  - Visibility values: internal insurer team or managers only.
- `CommunicationEvent`
  - Customer-visible communication history with channel, event, subject, message, link and actor.

### Assignment and workflow services

Implemented in `backend/apps/insurer_crm/services.py`:

- Insurer-scoped assignment and reassignment with audit logging and communication history.
- Unassignment with reason.
- Assignment eligibility checks using active insurer membership and application write permissions.
- Automatic assignment release when a membership is suspended or deactivated via `backend/apps/insurer_crm/signals.py`.
- Status transitions restricted to valid existing application states.
- Mandatory reasons for more-information and rejection transitions.
- Explicit guard preventing CRM status transition from issuing policies; policy issuance remains in the approved payment/KYC/policy service.
- Document request creation, customer submission, insurer verification and rejection with history.
- Audit log entries for assignment, status, document and note changes.
- In-app notifications through the existing notification service where appropriate.

### Permissions and authorisation

Enforced in `backend/apps/insurer_crm/permissions.py`, `services.py` and `views.py`:

- Application lists and dashboards are limited to insurers where the user has the existing `applications` permission.
- Assignment management requires manager-level roles or existing application write permission.
- Assignee must be an active member of the insurer organization with application write permission.
- Read-only analysts and customer-service roles cannot assign, transition, request documents or add notes.
- Internal notes require application write permission.
- Customer endpoints only return applications and documents belonging to the authenticated customer.
- Cross-insurer and cross-customer access returns `403` or `404` without leaking records.
- Platform admins retain oversight.

### APIs

Insurer APIs:

- `GET /api/v1/insurer-crm/dashboard/`
- `GET /api/v1/insurer-crm/customers/`
- `GET /api/v1/insurer-crm/customers/{id}/`
- `GET /api/v1/insurer-crm/employees/assignable/`
- `GET /api/v1/insurer-crm/team/workload/`
- `GET /api/v1/insurer-crm/my-work/`
- `GET /api/v1/insurer-crm/applications/`
- `GET /api/v1/insurer-crm/applications/{id}/`
- `POST /api/v1/insurer-crm/applications/{id}/assign/`
- `POST /api/v1/insurer-crm/applications/{id}/unassign/`
- `POST /api/v1/insurer-crm/applications/{id}/transition/`
- `POST /api/v1/insurer-crm/applications/{id}/escalate/`
- `GET /api/v1/insurer-crm/applications/{id}/history/`
- `GET|POST /api/v1/insurer-crm/applications/{id}/notes/`
- `GET|POST /api/v1/insurer-crm/applications/{id}/document-requests/`
- `GET /api/v1/insurer-crm/documents/`
- `POST /api/v1/insurer-crm/documents/{id}/status/`

Customer APIs:

- `GET /api/v1/insurer-crm/customer/applications/{id}/journey/`
- `GET|POST /api/v1/insurer-crm/customer/documents/`
- `POST /api/v1/insurer-crm/customer/documents/{id}/submit/`

### Existing workflow integration

Updated `backend/apps/insurance/views.py` so existing application actions also write CRM status history and customer communication records:

- Customer submit
- Withdraw
- Dealer-created submitted applications
- Start review
- Request information
- Approve
- Reject
- Issue policy

No existing status field, status value or payment/policy issuance rule was changed.

## Frontend changes

Added role-aware insurer screens:

- `frontend/src/pages/provider/CRMDashboard.jsx`
  - Live counts, status distribution, recent applications and manager actions.
- `frontend/src/pages/provider/WorkQueue.jsx`
  - Filters for status, assignment, insurer and search.
- `frontend/src/pages/provider/CRMCustomers.jsx`
  - Customer directory with application counts and latest application status.
- `frontend/src/pages/provider/TeamWorkload.jsx`
  - Per-employee active, under-review, more-info and approved counts.
- `frontend/src/pages/provider/CRMApplicationDetail.jsx`
  - Assignment, unassignment, status transition, status history, document requests, internal notes, assignment history and customer communication history.
- `frontend/src/pages/customer/ApplicationJourney.jsx`
  - Customer status timeline, document requests, insurer messages and policy status.

Updated:

- `frontend/src/App.jsx`
  - Added customer journey route and provider CRM routes.
- `frontend/src/components/Layout.jsx`
  - Added role-aware CRM navigation and page titles.
- `frontend/src/pages/customer/CustomerDashboard.jsx`
  - Added an application progress section with journey links.
- `frontend/src/pages/ApplicationDetail.jsx`
  - Added a customer "Track progress" action.
- `frontend/src/pages/provider/ProviderDashboard.jsx`
  - Added a CRM overview action.

Design tokens were not changed.

## Tests

Added backend tests in `backend/apps/insurer_crm/tests.py`:

- Manager assignment creates assignment and assignment history.
- Manager status transition creates status history.
- Read-only analyst cannot assign or transition applications.
- Application queues are tenant isolated.
- Document request, customer submission and insurer verification flow works with real records.
- Internal notes are manager-only and absent from the customer journey.
- Invalid direct status jump to policy issued is rejected.

Added browser E2E test:

- `frontend/e2e/insurer-crm.spec.js`
  - Uses real seeded E2E records.
  - Verifies insurer assignment, document request, CRM work queue, CRM detail, customer journey and customer document submission.

## Validation

| Check | Result |
| --- | --- |
| `python manage.py makemigrations insurer_crm` | Created `0001_initial.py` |
| `python manage.py makemigrations --check --dry-run` | No changes detected |
| `python manage.py test apps.insurer_crm --verbosity 1` | 6 tests passed |
| `python manage.py test apps.insurer_crm apps.insurance --verbosity 1` | 52 tests passed |
| `python manage.py test --verbosity 1 --parallel 4` | 249 tests passed |
| `npm run lint` | ESLint passed |
| `npm test` | 13 test files, 33 tests passed |
| `npm run build` | Vite build succeeded with pre-existing chunk-size warning |
| `CI=1 npm run test:e2e` | 30 tests passed with fresh isolated servers |

## Security and data integrity

- No production database was modified.
- No existing migration was deleted or rewritten.
- No fake, placeholder or mock customer/application/analytics data was introduced.
- No accounting or commission postings were introduced.
- No non-motor transaction engines were introduced.
- No secrets were added to source code.
- No commit, push or deployment was made.
- Existing permissions, tenant isolation, customer ownership and document access rules were preserved.
- Customer-facing APIs exclude insurer-internal notes and internal assignment metadata.
- Audit logging records sensitive workflow changes without logging secrets.

## Result

Phase 4 is complete. Insurer staff can manage real customer applications through role-aware queues, assignment, underwriting history, document requests and internal notes, while customers can track real application progress and respond to document requests. All regression suites passed.
