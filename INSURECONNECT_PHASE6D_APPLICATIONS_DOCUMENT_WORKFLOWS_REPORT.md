# INSURECONNECT — Phase 6D Blocker Remediation Report

Date: 2026-11-21

## Conclusion

B. Partially remediated; blockers remain.

The four identified integration defects were remediated in the working tree and verified with targeted and full validation. Phase 6D is not ready for final review because the seven prior-phase dependency paths remain untracked and absent from HEAD, and the current staged set still cannot be committed independently.

## Preservation

- The original 21 staged files were preserved.
- No commit, push, deploy, clean, stash, reset, restore, or unstage was performed.
- No dependency directory was staged.
- Repository SQLite databases and generated E2E artifacts were not deleted or reset.
- A fresh isolated E2E database and media root were created under `C:/Users/Michael/AppData/Local/Temp/opencode/` for the final E2E run.
- `seed_test_accounts` rewrote the ignored machine-readable credential file `backend/.test-accounts.e2e.json`; no tracked file was changed by that command.
- Status snapshots:
  - Before: `C:/Users/Michael/AppData/Local/Temp/opencode/phase6d_status_before.txt`
  - Staged patch before: `C:/Users/Michael/AppData/Local/Temp/opencode/phase6d_staged_before.patch`
  - Staged file list before: `C:/Users/Michael/AppData/Local/Temp/opencode/phase6d_staged_before.txt`
  - After: `C:/Users/Michael/AppData/Local/Temp/opencode/phase6d_status_after.txt`

## Finding A — Customer withdrawal permissions

### Original finding

The frontend offered customer withdrawal for nine statuses, while backend authorization only permits customers to withdraw from five editable stages. Direct API calls for the four broader stages returned 403.

### Root cause

`APPLICATION_WITHDRAWABLE_STATUSES` copied the backend state-machine source statuses rather than the customer-specific `EDITABLE_STATUSES` authorization gate.

### Fix

- `frontend/src/lib/applicationWorkflows.js`: withdrawal statuses now alias `APPLICATION_EDITABLE_STATUSES`.
- Backend was left authoritative and unchanged for withdrawal authorization.
- `frontend/src/lib/applicationWorkflows.test.js`: added permitted, rejected, terminal, non-customer, and broker cases.
- `frontend/src/pages/applications/ApplicationWorkflowDetail.test.jsx`: added UI visibility tests for permitted and backend-rejected statuses.
- `backend/apps/application_workflows/tests.py`: added direct API tests for permitted transitions, rejected transitions, terminal statuses, and non-owner access.

### Security implication

The UI no longer invites customers into requests the backend rejects. Direct API access remains protected by `assert_application_access` and the workflow state machine.

## Finding B — Sensitive document metadata exposure

### Original finding

Nested workflow serializers exposed internal reviewer notes, decision metadata, issuance metadata, event metadata, and private document references to readers without a privileged insurer role. Brokers were also treated as allowed viewers of sensitive documents.

### Root cause

Full internal serializers were used for nested representations without request-aware field authorization, and sensitive-document access did not distinguish attributed brokers from privileged insurer roles.

### Fix

- `backend/apps/application_workflows/permissions.py`:
  - Added `can_view_internal_application_data`.
  - Restricted privileged internal metadata to platform administrators and active insurer members in existing `SENSITIVE_ROLES`.
  - Removed broker access to sensitive documents.
- `backend/apps/application_workflows/serializers.py`:
  - Added `ApplicationDocumentSummarySerializer`, `ApplicationWorkflowEventSummarySerializer`, `ApplicationDecisionSummarySerializer`, and `ApplicationIssuanceHandoffSummarySerializer`.
  - Redacted `reviewer_note`, `source_reference`, event `reason`/`metadata`, decision internals, issuance details, and category form data for non-privileged readers.
  - Preserved customer visibility of rejection reasons on rejected documents/requirements only.
- `backend/apps/application_workflows/views.py`:
  - Passed request context to manual serializer calls.
  - Selected summary serializers for non-privileged document, event, and note responses.
  - Applied `can_view_sensitive_document` consistently to document listings.
- `backend/apps/application_workflows/tests.py`:
  - Added customer, general-support, broker, privileged-insurer, and cross-tenant metadata tests.

### Security implication

Sensitive metadata is no longer exposed through nested API responses. Protected download endpoints remain enforced, and metadata authorization is no longer solely download-level.

## Finding C — Underwriting document rejection

### Original finding

Empty, missing, and whitespace-only rejection notes were handled inconsistently. The Phase 6D service mutated local records before calling the underwriting dependency, and the underwriting API derived `verified` from raw request data.

### Root cause

Validation relied on DRF whitespace trimming and a service-level truthiness check; direct service calls could still receive whitespace. The Phase 6D service did not validate before delegation.

### Business rule

Rejection requires a reason. Evidence includes `INSURECONNECT_PHASE6C_UNDERWRITING_ENGINE_REPORT.md:238`, `INSURECONNECT_VERIFICATION_WORKFLOW.md:46`, and existing underwriting/CRM service checks.

### Fix

- `backend/apps/underwriting/services.py`: strips notes and rejects blank reasons for direct service calls.
- `backend/apps/underwriting/serializers.py`: added `DocumentReviewSerializer` with explicit conditional validation.
- `backend/apps/underwriting/views.py`: uses typed serializer data instead of `bool(request.data.get("verified"))`.
- `backend/apps/application_workflows/serializers.py`: validates rejection reasons before service execution.
- `backend/apps/application_workflows/services.py`: strips/validates the note before any mutation or underwriting delegation.
- `backend/apps/application_workflows/tests.py`: added missing, empty, whitespace-only, and valid-reason regression tests, including assertion that delegation is not called for invalid input.

### Security implication

Invalid rejection data can no longer create rejected documents without a recorded reason or pass silently into the Phase 6C dependency.

## Finding D — Underwriting authority configuration

### Original finding

`record_decision()` requires `UnderwritingAuthority` rows, but seeded/demo/E2E databases had none.

### Root cause

`UnderwritingAuthority` is insurer-controlled configuration data. No migration, seed command, or management command creates it. Phase 6C explicitly states that automatic underwriting approval is not implemented by design.

### Fix

- No automatic authority was granted.
- No authority level or approval limit was invented.
- Existing behavior remains fail closed through `authority_for()`.
- Safe configuration remains the existing insurer-controlled authority API/admin surface.
- `backend/apps/application_workflows/tests.py`: added a test proving no authority is created automatically and that decisions fail closed when authority is absent.
- This report documents the setup requirement:
  - A verified insurer organization and active membership are required.
  - An insurer OWNER/ADMIN with role-assignment authority must explicitly create authority records via `/api/v1/underwriting/authorities/` or restricted admin.
  - Configuration must specify insurer, optional category, membership role, `can_review`, `can_approve`, `can_decline`, `active`, and `max_sum_insured` only if a business-approved limit exists.
  - Platform admins must not be used to bypass insurer authority configuration.

### Security implication

Approval authority remains explicit, insurer-controlled, auditable, and fail-closed.

## Dependency recovery findings

- HEAD: `fcec38009ce6735aaca6ce4fc8dae52f1a140044`.
- Branch: `main`.
- History contains only two commits.
- Origin has only `refs/heads/main` at the same SHA.
- No tags, stash entries, or unreachable Git objects were found.
- All seven dependency paths are present only as untracked working-tree content:
  - `backend/apps/dynamic_quotation/` — Phase 6B, 15 files, report `INSURECONNECT_PHASE6B_DYNAMIC_QUOTATION_REPORT.md`.
  - `backend/apps/product_catalog/` — Phase 6A, 14 files, report `INSURECONNECT_PHASE6A_MULTILINE_ARCHITECTURE_REPORT.md`.
  - `backend/apps/underwriting/` — Phase 6C, 16 files, report `INSURECONNECT_PHASE6C_UNDERWRITING_ENGINE_REPORT.md`.
  - `backend/apps/broker_network/` — Phase 2, 12 files, report `INSURECONNECT_PHASE2_BROKER_NETWORK_REPORT.md`.
  - `backend/apps/customer_attribution/` — Phase 3, 12 files, report `INSURECONNECT_PHASE3_CUSTOMER_ATTRIBUTION_REPORT.md`.
  - `backend/apps/insurer_crm/` — Phase 4, 14 files, report `INSURECONNECT_PHASE4_INSURER_CRM_REPORT.md`.
  - `backend/apps/organizations/permissions.py` — Phase 1, 1 file, report `INSURECONNECT_PHASE1_WORKFORCE_PERMISSIONS_REPORT.md`.
- No TODO/FIXME/skipped-test markers were found in those paths. The two apparent placeholders are intentional abstractions/aliases.
- Migration graph is statically coherent in the working tree, including dependencies on untracked `insurance`, `organizations`, `accounts`, `analytics`, `claims`, and `payments` migrations.
- Settings and URL wiring for those phases exist only in unstaged tracked files.

## Recovery and integration plan (proposed, not executed)

1. Keep backups outside the repo: full staged patch, full unstaged patch, and `git status --porcelain=v2 -uall`.
2. Unstage the 21 Phase 6D files so they can be committed last: `git restore --staged .`.
3. Commit prerequisite phases on top of current `main` in dependency order, without history rewrite:
   - Marketplace governance prerequisites.
   - Phase 1 workforce permissions.
   - Phase 2 broker network.
   - Phase 3 customer attribution.
   - Phase 4 insurer CRM.
   - Phase 5 analytics.
   - Phase 6A product catalog.
   - Phase 6B dynamic quotation.
   - Phase 6C underwriting.
   - Phase 6D application workflows.
4. Stage explicitly by path or `git add -p`; never use `git add -A`.
5. Exclude SQLite DBs, generated PDFs under `backend/test_media_dynamic_quotation/`, E2E artifacts, credentials, logs, caches, and build outputs.
6. Verify each commit with `git show --stat --oneline HEAD`, `git ls-tree -r --name-only HEAD -- <path>`, and `git diff --check`.
7. Run the validation suite after each phase commit, then after Phase 6D.

## Validation results

- `manage.py check`: no issues.
- `manage.py makemigrations --check --dry-run`: `No changes detected`.
- Focused backend `apps.application_workflows`: `17` tests, OK.
- Focused backend `apps.underwriting`: `18` tests, OK.
- Full backend suite: `325` tests in `743.458s`, OK.
- Focused frontend tests: `2` files, `9` tests passed.
- Full frontend tests: `25` files, `57` tests passed.
- `npm run lint`: passed.
- `npm run build -- --outDir .../phase6d-dist`: passed with pre-existing chunk-size warnings.
- First official Playwright run against the pre-existing isolated E2E DB: `32 passed / 7 failed`; failures were stale-data collisions (duplicate UNIQUE broker rows, duplicate employee/account text, already-active employee), not the remediated defects.
- Fresh isolated temp DB seeded with `migrate`, `seed_e2e`, and `seed_test_accounts`; official Playwright config wrapper with only DB/media/env overrides: `39 passed` in `7.0m`.

## Exact files changed in working tree

- `backend/apps/application_workflows/permissions.py`
- `backend/apps/application_workflows/serializers.py`
- `backend/apps/application_workflows/services.py`
- `backend/apps/application_workflows/views.py`
- `backend/apps/application_workflows/tests.py`
- `backend/apps/underwriting/services.py`
- `backend/apps/underwriting/serializers.py`
- `backend/apps/underwriting/views.py`
- `frontend/src/lib/applicationWorkflows.js`
- `frontend/src/lib/applicationWorkflows.test.js`
- `frontend/src/pages/applications/ApplicationWorkflowDetail.test.jsx`
- `INSURECONNECT_PHASE6D_APPLICATIONS_DOCUMENT_WORKFLOWS_REPORT.md` (new report)

## Remaining blockers

- Seven dependency paths remain untracked and absent from HEAD.
- No prior-phase Git history exists to recover; commits must be reconstructed from current verified working-tree content.
- Cumulative settings/URL/frontend wiring remains unstaged and must be split into phase commits.
- The current 21 staged Phase 6D files still contain the pre-remediation content; fixes are unstaged working-tree changes.
- Phase 6D must not be declared complete until dependency history is coherent and fixes are intentionally staged/committed with their phase.
