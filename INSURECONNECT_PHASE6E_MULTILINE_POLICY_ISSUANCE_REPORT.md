# INSURECONNECT — Phase 6E Multiline Policy Issuance Report

Date: 2026-11-21

## Conclusion

PASSED — Phase 6E multiline policy issuance is implemented and verified for its intended scope. An insurer-approved multiline application can now receive a verified premium payment, be issued through an explicit insurer action, receive a protected platform-generated certificate, and transition to a terminal issued workflow state without creating a legacy motor policy or posting any finance journal.

The implementation remains backend-authoritative. It does not invent insurer pricing, product terms, policy wordings, approval authority, provider API behavior, or accounting treatment.

## Scope

- Added a new `apps.policy_issuance` Django app with additive migrations.
- Added multiline premium payment initiation for `dynamic_quotation.DynamicApplication`.
- Added an explicit `Issue policy` action to the Phase 6D application workflow.
- Added role-aware multiline policy list and detail pages for customer, provider, agent, and platform admin workspaces.
- Preserved the legacy motor `insurance.Policy` and payment/finance paths unchanged.
- Preserved pre-existing working-tree artifacts and databases; no reset, restore, clean, stash, database mutation, commit, push, or deploy was performed.
- No secrets, credential files, databases, caches, build output, or generated media were staged or included in reports.

## Backend Changes

- `backend/config/settings.py`
  - Installed `apps.policy_issuance`.
  - Added `KYC_REQUIRED_FOR_POLICY_ISSUANCE` gating.
- `backend/config/urls.py`
  - Added `/api/v1/multiline-policies/` routing.
- `backend/apps/policy_issuance/models.py`
  - Added `MultilinePolicy` with immutable workflow, application, product, category, quotation, decision, and premium snapshots.
  - Stores explicit cover dates, premium, currency, sum insured, status, provider reference, issued metadata, and protected certificate.
- `backend/apps/policy_issuance/services.py`
  - `issue_policy(...)` checks readiness, handoff state, workflow state, underwriting decisions, authority, product freshness, quotation expiry, KYC, verified premium payment, explicit dates, and superuser/platform override rules.
  - Redacts sensitive schedule and product configuration data before persistence.
  - Creates the policy and certificate, marks the handoff `ISSUED`, records `policy_issuance_verified`, and calls the existing workflow transition to `policy_issued`.
  - Creates no `insurance.Policy` row and no finance journal entry.
  - `scoped_policies(...)` and `assert_policy_access(...)` enforce customer, insurer, and platform-admin visibility.
- `backend/apps/policy_issuance/document.py`
  - Generates a deterministic PDF certificate containing the platform reference, category, product, parties, dates, premium, sum insured, schedule, and conditions.
- `backend/apps/policy_issuance/views.py` / `serializers.py` / `urls.py`
  - Added policy list/detail endpoints and protected `GET /api/v1/multiline-policies/policies/{id}/document/`.
  - Public-facing snapshots exclude sensitive and internal configuration data.
- `backend/apps/application_workflows/`
  - Added `ApplicationIssuanceHandoff.Status.ISSUED`.
  - Added `POST /api/v1/applications/workflows/{pk}/issue-policy/`.
  - Allowed only `ready_for_policy_issuance -> policy_issued`.
  - Added additive migration `0002_alter_applicationissuancehandoff_status.py`.
- `backend/apps/payments/`
  - Added nullable `Payment.dynamic_application` link with additive migration `0006_payment_dynamic_application.py`.
  - Added `initiate_dynamic_premium_payment(...)` and reusing gateway handling.
  - Extended initiation, verification, refund, receipt, and scoping paths to handle multiline applications without weakening tenant access.
  - Requires exactly one of `application` or `dynamic_application` for payment initiation.

## Frontend Changes

- Added `MultilinePolicies.jsx` and `MultilinePolicyDetail.jsx`.
- Added role-aware routes and navigation for:
  - `/app/multiline-policies`
  - `/provider/multiline-policies`
  - `/agent/multiline-policies`
  - `/admin/multiline-policies`
  - Matching detail routes for each workspace.
- Added an insurer-facing issue modal to `ApplicationWorkflowDetail.jsx` with explicit start date, end date, and optional provider reference.
- Added frontend unit coverage for issuing from a ready handoff.

## Validation Commands And Results

- `python manage.py check`
  - Result: `System check identified no issues (0 silenced).`
- `python manage.py makemigrations --check --dry-run`
  - Result: `No changes detected`.
- Focused backend regression:
  - Command: `DATABASE_URL="sqlite:///C:/Users/Michael/AppData/Local/Temp/opencode/policy_issuance_tests_final.sqlite3" "C:/Python314/python.exe" manage.py test apps.policy_issuance apps.application_workflows apps.payments -v 1`
  - Result: `Ran 46 tests`, `OK`.
- Full backend regression:
  - Command: `DATABASE_URL="sqlite:///C:/Users/Michael/AppData/Local/Temp/opencode/policy_issuance_full_backend_final.sqlite3" "C:/Python314/python.exe" manage.py test -v 1`
  - Result: `Ran 329 tests`, `OK`.
- Frontend static analysis:
  - Command: `npm run lint`
  - Result: passed.
- Frontend unit tests:
  - Command: `npx vitest run --maxWorkers=1`
  - Result: `25` files passed, `58` tests passed.
  - Serial execution was used to avoid the environment's parallel-test timeout issue; no source behavior was weakened.
- Frontend production build:
  - Command: `npm run build -- --outDir C:/Users/Michael/AppData/Local/Temp/opencode/policy_issuance_frontend_dist_final3`
  - Result: built successfully with the existing chunk-size warnings.
- Official Playwright E2E:
  - Command: `PYTHON="C:/Python314/python.exe" npm run test:e2e`
  - Location: fresh current-source isolated copy at `C:/Users/Michael/AppData/Local/Temp/opencode/policy6e_e2e_copy/frontend`.
  - Result: `43 passed`.
  - Added coverage verified that customer, provider, agent, and platform admin workspaces can reach the multiline policy area.
  - Original `backend/e2e.sqlite3`, default databases, and credential file were not touched in the project repository.
  - Ports `8001` and `5174` were confirmed closed before and after the E2E run.

## Security And Governance Checks

- Other-provider policy access returns not found before any policy detail is exposed.
- Sensitive product configuration references are omitted from persisted and API-returned policy snapshots.
- Certificate download requires authenticated scoped access.
- Payment verification remains a prerequisite except for explicit platform administrative override.
- KYC can be required by environment configuration and fail-closes when missing.
- Insurer approval and underwriting authority remain prerequisites for issuance.
- No finance journal entries, account mappings, settlement reclassifications, or legacy motor policy rows are created by Phase 6E.
- Provider issuance remains a platform certificate plus optional provider reference; no external provider API is assumed or invented.

## Current Limitations Carried Forward

- Phase 6F multiline claims are not yet implemented end to end; claims remain motor-oriented.
- Inspections remain vehicle-oriented and are not yet generalized across all ten categories.
- Nine non-motor categories remain represented in registries, questionnaires, underwriting modules, application schemas, catalog, quotation, workflow, and now policy issuance, but not every downstream operational flow is category-complete.
- Finance recognition, claim journals, insurer settlement journals, and accounting treatment remain gated on the approved accounting decision and separate explicit authorization.
- External payment, provider, and integration credentials remain unverified until sanctioned access is supplied.
- Generated certificates are platform certificates; insurer-issued document ingestion or provider callbacks are out of scope.

## Repository State

The source changes are present in the working tree and remain uncommitted and unstaged. Pre-existing working-tree artifacts were preserved, including the deleted default SQLite files and unrelated untracked artifact directories.

## Next Phase

Phase 6F may begin after explicit confirmation of its intended scope and acceptance criteria. It must remain additive, preserve tenant permissions, avoid inventing claims rules or settlement amounts, and must not post finance journals before the accounting approval gate is cleared.
