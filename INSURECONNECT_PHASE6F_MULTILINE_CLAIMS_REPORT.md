# INSURECONNECT — Phase 6F Multiline Claims Report

Date: 2026-11-22

## Conclusion

PASSED — Phase 6F multiline claims are implemented and verified for their intended scope. Claims can now be created against either a legacy motor policy or a Phase 6E multiline policy, subject data is derived from the selected subject, tenant and role scoping is preserved, and multiline claims can route to a category-neutral assessment workflow without creating finance journal entries.

The implementation remains backend-authoritative. It does not invent insurer settlement rules, coverage decisions, payable amounts, or accounting treatment.

## Scope

- Extended claims from motor-only subjects to `motor` and `multiline` subjects.
- Added multiline claim creation, subject-aware serialization, detail views, document access, and claim-driven multiline assessment scheduling.
- Preserved legacy motor claim behavior and the existing claim status transition map.
- Preserved the original `insurance.Policy` and finance journal paths.
- Added additive migrations only.
- Preserved pre-existing working-tree artifacts; no reset, restore, clean, stash, database mutation, commit, push, or deploy was performed.
- No secrets, credential files, databases, caches, build output, or generated media were staged or included in reports.

## Backend Changes

- `backend/apps/claims/models.py`
  - Added `Claim.SubjectKind` with `motor` and `multiline`.
  - Added indexed `subject_kind`.
  - Added nullable protected link to `policy_issuance.MultilinePolicy`, plus nullable links to `ApplicationWorkflow` and `DynamicApplication`.
  - Expanded claim types with `incident`, `loss`, `damage`, `illness`, and `liability`.
  - Added subject-agnostic properties for subject, insurer, coverage dates, sum insured, and subject summary.
  - Added additive migration `0003_claim_dynamic_application_claim_multiline_policy_and_more.py`.
- `backend/apps/claims/serializers.py`
  - Requires exactly one of `policy` or `multiline_policy`.
  - Validates customer ownership, incident date within subject coverage, positive amount, and amount not exceeding subject sum insured.
  - Adds multiline assessment IDs, derived insurer details, policy number, and subject summary to claim responses.
  - Preserves protected document metadata handling.
- `backend/apps/claims/views.py`
  - Scopes list/detail access by platform admin, customer ownership, and insurer organization membership across both motor and multiline subjects.
  - Keeps claim creation limited to customers and platform admins.
  - Rejects motor inspection scheduling for multiline claims with an explicit routing error.
  - Added `POST /api/v1/claims/{id}/schedule-multiline-assessment/`.
  - Clears stale prefetched reverse relation cache after scheduling so created assessment IDs are returned immediately.
  - Preserves scoped claim document upload/download/delete behavior and audit logging.
- `backend/apps/claims/services.py`
  - Kept the existing claim transition map unchanged: draft, submitted, under review, information required, inspection scheduled, assessment, approved, rejected, settled, closed, and withdrawal paths.
  - No settlement or claim finance journal is posted.
- `backend/apps/common/tests_utils.py`
  - Added `create_multiline_policy(...)` test helper that builds the category, product, quotation, application, workflow, and issued multiline policy stack without posting finance entries.

## Frontend Changes

- Added `MULTILINE_CLAIM_TYPES` to `frontend/src/lib/constants.js`.
- Updated `frontend/src/pages/claims/Claims.jsx`
  - Added motor/multiline coverage selector.
  - Loads active multiline policies for the customer workspace.
  - Sends exactly one of `policy` or `multiline_policy` and omits `subject_kind` from the create payload.
  - Routes claimants to `/app/claims/:id` and staff to `/claims/:id`.
- Updated `frontend/src/pages/claims/ClaimDetail.jsx`
  - Uses subject-aware action routing.
  - Schedules multiline assessments from the claim workflow.
  - Loads inspector options for authorized staff.
  - Shows multiline subject summary, coverage, and linked assessment records.
- Added role-aware multiline assessment routes and navigation shared with Phase 6G.
- Added `Claims.test.jsx` for exactly-one-subject multiline claim submission.

## Validation Commands And Results

- `DATABASE_URL="sqlite:///C:/Users/Michael/AppData/Local/Temp/opencode/multiline_claims_focused.sqlite3" "C:/Python314/python.exe" manage.py test apps.claims apps.policy_issuance -v 1`
  - Result: `Ran 54 tests`, `OK`.
- `DATABASE_URL="sqlite:///C:/Users/Michael/AppData/Local/Temp/opencode/multiline_report_download_focused.sqlite3" "C:/Python314/python.exe" manage.py test apps.claims.tests.MultilineClaimAndAssessmentTests -v 1`
  - Result: `Ran 3 tests`, `OK`.
  - Includes multiline lifecycle/scoping, invalid subject rejection, and protected multiline assessment report download scoping.
- `DATABASE_URL="sqlite:///C:/Users/Michael/AppData/Local/Temp/opencode/phase7_full_backend_final.sqlite3" "C:/Python314/python.exe" manage.py test -v 1`
  - Result: `Ran 338 tests in 575.362s`, `OK`.
- `npm run lint` in `frontend`
  - Result: passed.
- `npx vitest run --maxWorkers=1` in `frontend`
  - Result: `28` files passed, `62` tests passed.
- `npx vite build --outDir "C:/Users/Michael/AppData/Local/Temp/opencode/phase7_frontend_dist"` in `frontend`
  - Result: built successfully with existing chunk-size/outDir warnings only.
- `PYTHON="C:/Python314/python.exe" npm run test:e2e` from `C:/Users/Michael/AppData/Local/Temp/opencode/phase7_e2e_copy/frontend`
  - Result: `51 passed`.
  - Original `backend/e2e.sqlite3`, default databases, and credential file were not touched.
  - Ports `8001` and `5174` were confirmed free before and after the final E2E run.

## Security And Governance Checks

- Other customers and unrelated insurer organizations receive not-found responses for multiline claims and assessment records.
- Claim creation enforces exactly one subject and requires subject ownership for customers.
- Claim amounts and incident dates are checked against the selected subject's coverage and sum insured.
- Claim document download remains protected and scoped; download is audited and uses private/no-store responses.
- Inspector assignment and multiline assessment scheduling are role-gated.
- Claim settlement remains status-and-amount only; no journal posting, account mapping, reclassification, or revenue recognition is created.
- A final audit found and fixed a report-download scoping defect where the customer branch referenced a non-existent `customer_id` attribute and insurer checks were applied to customers. The fixed branch uses the model's `customer` property and keeps role checks mutually exclusive.

## Known Limitations Carried Forward

- Multiline claim scheduling reuses the shared `inspection_scheduled` claim status and `assess` action rather than introducing a separate assessment status.
- The legacy claim-side inspection serializer still lacks future-time validation; multiline assessment scheduling does validate future times.
- Claim admin list/filter/search remain motor-oriented and do not yet expose `subject_kind` or multiline policy columns.
- Motor damage-zone inspection tools remain vehicle-specific; multiline assessments use category-neutral findings and reports.
- Finance recognition, insurer settlement journals, and claim journals remain blocked pending accounting approval and explicit authorization.
- External provider APIs and settlement integrations remain unverified until sanctioned access is supplied.

## Repository State

Source changes are present in the working tree and remain uncommitted and unstaged on base HEAD `b146e14c45b3c746cf8b4ad90cf61212a0a3aa23`. Pre-existing artifacts and deleted default SQLite files were preserved.

## Next Phase Entry Criteria

Phase 6G may proceed only with additive changes that preserve tenant permissions, avoid inventing insurer business rules, and avoid finance journal postings before the accounting approval gate is cleared.
