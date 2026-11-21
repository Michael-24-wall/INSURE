# INSURECONNECT Phase 1 Implementation Report

Scope: insurer workforce and permissions foundation only. Phase 2 broker regulatory dependency, commission handling and accounting logic remain out of scope.

## Summary

Implemented the insurer organisation workforce layer on top of the existing Django/React platform:

- Extended existing `Organization` and `Membership` records rather than introducing a duplicate membership system.
- Added organisation departments, membership status, job title and new insurer roles.
- Added hashed, expiring, single-use invitation tokens with no access before acceptance.
- Added server-side insurer permission levels and role grant matrix.
- Added read-only enforcement for analyst/customer-service roles.
- Added last-active-owner protection across the main owner removal paths.
- Added role-aware insurer Workforce UI and invitation acceptance page.
- Added backend unit tests, frontend unit tests and a Playwright E2E invitation flow.
- Preserved existing accounts, roles, dashboards, customer registration and Motor workflows.
- No production records were touched. No database reset was performed. No commit, push or deployment was made.

## Backend changes

### Data model and migration

Migration: `backend/apps/organizations/migrations/0004_membership_job_title_membership_status_and_more.py`

Added:

- `OrganizationDepartment`
  - `organization`, `name`, `description`, `is_active`, timestamps.
  - Unique department name per organisation.
- `OrganizationInvitation`
  - `organization`, `email`, `role`, `department`, `invited_by`, `token_hash`, `status`, `message`, `expires_at`, `accepted_at`, `accepted_by`, `revoked_at`, timestamps.
  - Hashed token storage only; the raw token is never persisted.
  - `is_valid` property checks pending status, expiry and acceptance/revocation state.
- `Membership.status` with `active`, `suspended`, `deactivated`.
- `Membership.department` and `Membership.job_title`.
- New membership roles:
  - `hr_manager`
  - `broker_relationship_manager`
  - `customer_service`
- `OWNER` label changed to `Organisation Owner`.
- Role field length increased from 20 to 30.
- Data migration `backfill_membership_status()` marks legacy inactive memberships as `deactivated`.

Token helpers added in `apps/organizations/models.py`:

- `generate_invitation_token()`
- `hash_invitation_token()`
- Both use URL-safe random tokens with SHA-256 hashing.

### Permission model

Implemented in `backend/apps/organizations/permissions.py`:

- `INSURER_PERMISSIONS`
- `INSURER_PERMISSION_LEVELS`
- `READ_ONLY_PERMISSIONS`
- `READ_ONLY_ROLES`
- `SENSITIVE_ROLES`
- `ROLE_GRANTS`

Helpers added:

- `permissions_for_role()`
- `permission_levels_for_role()`
- `membership_for()`
- `has_org_permission(..., write=False)`
- `has_insurer_permission(..., write=False)`
- `is_read_only_insurer_role()`
- `can_manage_workforce()`
- `can_assign_role()`
- `active_owner_count()`
- `is_last_active_owner()`

Permission outcomes enforced:

- `hr_manager`, `broker_relationship_manager` and `customer_service` can view workforce data, but cannot grant finance, underwriting, platform administration or ownership.
- Analysts and customer-service roles remain read-only for insurer resources.
- Only owners/administrators can assign sensitive roles.
- Owners cannot grant the owner role through Workforce APIs.
- Users cannot grant permissions they do not hold.
- Deactivated or suspended memberships are excluded from organisation access checks.

### APIs

Workforce and membership endpoints:

- `GET /api/v1/organizations/{id}/workforce/`
- `GET /api/v1/organizations/{id}/employees/`
- `GET /api/v1/organizations/{id}/members/`
- `PATCH /api/v1/organizations/{id}/members/{member_id}/`
- `GET /api/v1/organizations/{id}/documents/`
- `GET /api/v1/organizations/{id}/documents/{document_id}/download/`
- `POST /api/v1/organizations/{id}/verify/`

Department endpoints:

- `GET /api/v1/organizations/departments/`
- `POST /api/v1/organizations/departments/`
- `PATCH /api/v1/organizations/departments/{id}/`
- `DELETE /api/v1/organizations/departments/{id}/`

Invitation endpoints:

- `GET /api/v1/organizations/invitations/`
- `POST /api/v1/organizations/invitations/`
- `GET /api/v1/organizations/invitations/details/?token=...`
- `POST /api/v1/organizations/invitations/accept/`
- `POST /api/v1/organizations/invitations/{id}/resend/`
- `POST /api/v1/organizations/invitations/{id}/revoke/`

Other changes:

- `GET /api/v1/organizations/mine/list/` now filters to active memberships.
- `/api/v1/auth/me/` returns membership status, department, job title, effective permissions and permission levels.
- Existing insurer/onboarding/claims/network membership lookups now filter on `Membership.Status.ACTIVE`.
- Product, onboarding and other insurer write paths now use server-side write permission checks.

### Audit and notifications

Audit action names recorded during Phase 1 flows include:

- `organization.member_added`
- `organization.member_updated`
- `organization.member_deactivated`
- `organization.member_reactivated`
- `organization.department_created`
- `organization.department_updated`
- `organization.department_deleted`
- `organization.invitation_created`
- `organization.invitation_accepted`
- `organization.invitation_expired`
- `organization.invitation_resent`
- `organization.invitation_revoked`

Organisation-scoped notifications are sent to invited users and organisation leaders for invitation, acceptance, revocation, resend and membership status changes. No SMS delivery is claimed.

## Frontend changes

Added or updated:

- `frontend/src/pages/provider/Workforce.jsx`
  - Workforce metrics, employee directory, invitation list, department management, invite modal, role assignment and status controls.
- `frontend/src/pages/AcceptInvitation.jsx`
  - Token-based invitation details and acceptance page.
- `frontend/src/App.jsx`
  - `/provider/workforce`
  - `/invitations/accept`
- `frontend/src/components/Layout.jsx`
  - Permission-aware provider navigation and Workforce links.
- `frontend/src/components/ProtectedRoute.jsx`
  - Redirect query string preserved for invitation links.
- `frontend/src/pages/provider/ProviderDashboard.jsx`
  - Conditional Workforce button.
- `frontend/src/lib/constants.js`
  - Membership role values and labels.

## Tests added

Backend tests in `backend/apps/organizations/tests.py`:

- Invitation lifecycle, hashed token, no access before acceptance, wrong-email rejection, token reuse, expiry, revocation, resend and notification boundaries.
- Role grant matrix, HR manager restrictions, admin restrictions, analyst read-only behavior and permission-aware workforce summary.
- Last active owner protection, owner replacement, suspension revoking access, audit logging and cross-organisation invitation isolation.

Frontend tests:

- `frontend/src/pages/provider/Workforce.test.jsx`
- Updated `frontend/src/pages/provider/ProviderDashboard.test.jsx` for `useAuth()`.

E2E tests:

- `frontend/e2e/workforce.spec.js`
  - Provider invites a customer as HR Manager through the Workforce UI.
  - Employee accepts the invitation through the invitation link.
  - Active HR membership is verified through `/api/v1/auth/me/`.
  - Finance permission is not granted to HR Manager.

## Validation

All validation commands were run after the final fixes.

| Command | Result |
| --- | --- |
| `python manage.py check` | No issues |
| `python manage.py makemigrations --check --dry-run` | No changes detected |
| `python manage.py test apps.organizations --noinput` | 22 tests passed |
| `python manage.py test apps --noinput` | 225 tests passed |
| `npm test -- --run` | 12 files, 31 tests passed |
| `npm run lint` | Passed |
| `npm run build` | Passed; pre-existing chunk-size warning only |
| `npm run prepare:e2e` | Passed; isolated E2E database seeded |
| `npx playwright test --config=e2e/playwright.config.js` | 24 tests passed |

Validation notes:

- Backend full-suite logs contain expected warning/forbidden responses from negative authorization tests and existing payment webhook configuration warnings; the suite passed.
- Django emitted a pre-existing warning that `backend/staticfiles/` is absent during tests.
- `npm run build` emitted the pre-existing chunk-size warning.
- `npm run prepare:e2e` only rebuilt the isolated E2E database `backend/e2e.sqlite3`.
- The first E2E run failed because the invitation URL assertion expected a relative URL while the API returned an absolute URL. The assertion was corrected and the full suite was rerun successfully.

## Issues resolved during implementation

- `OrganizationInvitationCreateSerializer` was a plain serializer but the view called `serializer.save()`, producing `NotImplementedError: create() must be implemented`. Added `create()` to the serializer.
- Removed two incorrect E2E-style assertions from backend tests that assumed the invitation URL ended with the raw token. The API correctly returns a tokenised link, not the raw token alone.
- Fixed `AcceptInvitation.jsx` import paths from `../../` to `../` after the file was placed in `src/pages/`.
- Added the `useAuth()` mock required by the updated `ProviderDashboard.jsx` unit test.

## Outstanding / deferred

No known functional blockers for Phase 1.

Deferred to Phase 2 or later by scope:

- Broker regulatory dependency management.
- Broker commission and accounting logic.
- Real SMS provider integration and delivery claims.
- Full ecosystem report `INSURECONNECT_ORGANISATION_BROKER_ECOSYSTEM_REPORT.md`, which is a later deliverable.
