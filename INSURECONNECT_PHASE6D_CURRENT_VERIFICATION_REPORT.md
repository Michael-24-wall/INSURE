# INSURECONNECT — Phase 6D Current Verification Report

Date: 2026-11-21

## Conclusion

Phase 6D application and document workflows are verified at committed HEAD `b146e14c45b3c746cf8b4ad90cf61212a0a3aa23` for their intended scope: multiline application creation from accepted quotations, category-specific data capture, document requirements, sensitive-document controls, underwriting handoff, insurer decisions, withdrawal, and readiness-for-issuance handoff.

The blockers in `INSURECONNECT_PHASE6D_APPLICATIONS_DOCUMENT_WORKFLOWS_REPORT.md` were written against the earlier recovery state at `fcec38009ce6735aaca6ce4fc8dae52f1a140044`. The Git-recovery portion of those blockers is obsolete: Phases 1–6D, governance, and shared navigation are now committed in coherent history at `b146e14`. The four defect remediations are present in HEAD and re-verified below.

Policy issuance itself is not created by Phase 6D. That is the next roadmap item, Phase 6E. Phase 6D only proves readiness handoff and deliberately has no policy or ledger side effects.

## Scope

- Verified from the current repository, not from prior reported results.
- No commit, push, deploy, reset, restore, clean, stash, database deletion, database reset, or database replacement was performed.
- No existing tracked source file was modified by this verification.
- Official Playwright E2E was executed from a temporary committed-HEAD copy at `C:/Users/Michael/AppData/Local/Temp/opencode/audit_e2e_copy` because the original `backend/e2e.sqlite3` already exists. The original database was not touched.
- The original working-tree state remains unstaged and preserved:
  - ` D backend/default_1.sqlite3`
  - ` D backend/default_2.sqlite3`
  - ` D backend/default_3.sqlite3`
  - ` D backend/default_4.sqlite3`
  - `?? acceptance-artifacts/`
  - `?? backend/test_media_dynamic_quotation/`

## Blocker Verification

| Phase 6D blocker | Status | Evidence |
| --- | --- | --- |
| Customer withdrawal permissions | Verified | `backend/apps/application_workflows/permissions.py:13` restricts customer writes to editable statuses; `permissions.py:58` enforces access and action gates. Tests: `test_customer_withdrawal_direct_api_rejects_non_owner`, `test_customer_withdrawal_direct_api_rejects_unauthorised_statuses`, `test_customer_withdrawal_matches_backend_authorised_statuses`. |
| Sensitive document metadata exposure | Verified | `backend/apps/application_workflows/permissions.py:88`, `permissions.py:97`, and `permissions.py:108` restrict internal data and sensitive documents; `backend/apps/application_workflows/serializers.py:378` filters sensitive documents and uses summary serializers for non-privileged readers. Tests: `test_sensitive_document_metadata_is_redacted_from_authorized_readers`, `test_broker_cannot_see_sensitive_document_metadata_or_cross_tenant_workflows`, `test_document_download_is_protected_and_scoped`. |
| Underwriting document rejection validation | Verified | Rejection requires a non-blank reason before local mutation or underwriting delegation. Test: `test_document_rejection_reason_is_validated_before_delegation`; underwriting test: `test_decline_requires_reason`. |
| Underwriting authority configuration | Verified fail-closed | Authority is not auto-created and no approval limit is invented. Tests: `test_underwriting_authority_is_not_created_automatically_and_decisions_fail_closed`, `test_decision_requires_configured_authority`, `test_platform_admin_cannot_grant_insurer_underwriting_authority`, `test_platform_admin_without_membership_cannot_decide`. |
| Application-to-quotation relationships | Verified | `backend/apps/application_workflows/models.py:43` binds each workflow to one `DynamicApplication`; `models.py:117` exposes the originating quotation; `backend/apps/application_workflows/services.py:224` snapshots quotation, schema, product, and attribution data; `services.py:277` creates workflows only from validated quotations. Test: `test_customer_conversion_creates_separate_dynamic_application`. |
| Product version preservation | Verified | `backend/apps/application_workflows/models.py:55`–`60` stores application schema version, quotation schema version, product version number, product snapshot, quotation snapshot, and attribution snapshot. `services.py:238`–`249` populates them from the accepted quote. Product catalog tests verify version history, reapproval after material change, and immutability of approved versions. |
| Document verification and authorization | Verified | Document upload/download and review endpoints are protected; sensitive document access requires privileged insurer/platform/customer authorization depending on context. Tests: `test_document_download_is_protected_and_scoped`, `test_document_upload_and_download_are_protected`, `test_customer_can_submit_required_document`. |
| Insurer tenant isolation | Verified | Broker access requires active appointment and active attributed consent (`permissions.py:28`); underwriting and product catalog tests prove other insurers cannot view or decide cross-tenant workflows or products. Tests: `test_other_insurer_cannot_view_assessment`, `test_other_insurer_cannot_view_or_modify_product`, `test_other_insurer_cannot_create_product_for_another_insurer`. |
| Customer and broker permissions | Verified | Customers cannot record insurer decisions; brokers can only support attributed applications and cannot view sensitive metadata. Tests: `test_customers_cannot_record_insurer_decisions`, `test_broker_access_requires_appointment_and_attribution`, `test_broker_requires_active_attribution_and_consent`. |
| Policy issuance readiness | Verified within Phase 6D scope | `backend/apps/application_workflows/services.py:846` creates an issuance handoff only after readiness checks pass. Underwriting tests prove decisions have no policy or ledger side effects. Actual policy issuance remains Phase 6E. |

## Validation Commands And Results

- `python manage.py check`
  - Result: `System check identified no issues (0 silenced).`
- `python manage.py makemigrations --check --dry-run`
  - Result: `No changes detected`.
- Focused backend regression:
  - Command: `DATABASE_URL="sqlite:///C:/Users/Michael/AppData/Local/Temp/opencode/audit_phase6d_tests.sqlite3" python manage.py test apps.application_workflows.tests apps.underwriting.tests apps.dynamic_quotation.tests apps.product_catalog.tests -v 2`
  - Result: `Ran 69 tests`, `OK`.
- Full backend regression:
  - Command: `DATABASE_URL="sqlite:///C:/Users/Michael/AppData/Local/Temp/opencode/audit_full_backend.sqlite3" python manage.py test -v 1`
  - Result: `Ran 325 tests`, `OK`.
- Frontend static analysis:
  - Command: `npm run lint`
  - Result: passed.
- Frontend unit tests:
  - Command: `npm test`
  - Result: `25` files passed, `57` tests passed.
- Frontend production build:
  - Command: `npm run build -- --outDir C:/Users/Michael/AppData/Local/Temp/opencode/audit_frontend_dist`
  - Result: built successfully with the existing chunk-size warnings.
- Official Playwright E2E:
  - Command: `PYTHON="C:/Python314/python.exe" npm run test:e2e`
  - Location: temporary committed-HEAD copy at `C:/Users/Michael/AppData/Local/Temp/opencode/audit_e2e_copy/frontend`.
  - Result: `39 passed`.
  - Original `backend/e2e.sqlite3`, default databases, and credential file were not touched in the project repository.

## Current Limitations Carried Forward

- Phase 6E policy issuance is not yet implemented for multiline application workflows.
- Phase 6F claims architecture remains motor-oriented and is not yet multiline end to end.
- Nine non-motor categories are represented in registries, questionnaires, underwriting modules, and application schemas, but full operational lifecycle integration remains pending later phases.
- Claim journal and insurer settlement journal postings remain blocked pending accounting approval and explicit authorization.
- External integrations remain unverified until credentials or sanctioned sandbox access are supplied.

## Next Phase Entry Criteria

Phase 6E may begin only after preserving the current repository state and using additive, explicit changes. It must not delete or replace existing databases, must not invent insurer business rules, and must not post finance journals before the accounting approval gate is cleared.
