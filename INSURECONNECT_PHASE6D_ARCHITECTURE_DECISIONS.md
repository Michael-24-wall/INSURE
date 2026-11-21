# Phase 6D Architecture Decisions and Conflict Register

## Scope decision
- Phase 6D uses `dynamic_quotation.DynamicApplication` as the canonical application record for all Phase 6A/B/C multiline, insurer-product applications.
- Legacy motor applications remain on `insurance.Application` and keep their existing quotation, underwriting, document, payment, policy issuance, claims, inspection, and renewal flow. Phase 6D adds read-only integration views only; it does not move, copy, or replace legacy motor records.
- A new additive Django app, `apps.application_workflows`, stores orchestration state, document requirements, documents, decisions, assignments, and events linked to `DynamicApplication`. No duplicate application table is introduced.

## Conflicts found before implementation
- Three application concepts already exist:
  - `insurance.Application`: legacy motor workflow.
  - `dynamic_quotation.DynamicApplication`: created from accepted dynamic quotations by `convert_to_application(...)`.
  - `underwriting.UnderwritingAssessment`: assessment case linked one-to-one to `DynamicApplication`.
- `DynamicApplication.status` only supports draft, submitted, under_review, information_required, approved, rejected, and withdrawn. Phase 6D needs a richer lifecycle including document and insurer-decision states.
- Dynamic applications are currently not linked to customer attribution, insurer CRM assignments, policy issuance, finance, or accounting. Those systems exist but are bound to legacy application types.
- `User.role` and organization `Membership.Role` coexist. Insurer authority must come from active membership permissions under `apps.organizations.permissions` and `apps.insurer_crm.permissions`; `User.role` alone is not sufficient for insurer actions.
- Product requirements live in `product_catalog.RequiredDocument`; underwriting requests live in `underwriting.UnderwritingDocumentRequirement`; quotation documents live in `dynamic_quotation.QuotationDocument`. Phase 6D must derive requirements from these sources and store snapshots rather than hardcoding insurer requirements.
- Policy issuance already exists only in the legacy motor flow. Phase 6D can mark readiness for issuance but cannot issue policies, create policy numbers, or mutate accounting/finance records.

## Reuse plan
- Reuse `DynamicApplication`, `DynamicQuotation`, `QuestionnaireSchema`, `ProductVersion`, `UnderwritingAssessment`, `UnderwritingCondition`, `RequiredDocument`, `CustomerAttribution`, insurer CRM permission helpers, `notifications.services.notify`, `audit.services.log_action`, `apps.common.fields.ValidatedFileField`, and `apps.common.files.protected_file_response`.
- Additive workflow fields and models snapshot the original quotation, product/version, category, attribution, underwriting case, and lifecycle events.
- Category-specific application forms are versioned JSON structures validated server-side; they describe required structure and do not invent insurer document rules.
- All document downloads use authenticated, permission-checked endpoints returning protected file responses. No public media URLs are exposed by Phase 6D APIs.
- Broker visibility requires an active attributed customer with active consent; insurer visibility requires insurer-scoped organization permissions.
- No background scheduler is introduced. Expiry is evaluated on access through explicit service calls/endpoints.

## Migration and safety strategy
- Only additive migrations. Existing rows remain valid.
- Existing `DynamicApplication.status` remains for backward compatibility. The new workflow state is initialized from it and becomes authoritative for Phase 6D transitions.
- No data backfill beyond creating workflow rows for existing dynamic applications when their workflow record is first accessed or converted.
- No deletion of existing documents, quotations, applications, assignments, conditions, policies, payments, or ledger entries.
- No accounting or finance writes.
