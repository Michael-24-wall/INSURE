# InsureConnect Phase 6C Underwriting Engine Report

## 1. Objective

Phase 6C introduced a backend-authoritative, configurable, category-aware underwriting engine for the multi-line catalogue established in Phase 6A and the dynamic quotation workflow established in Phase 6B.

The engine creates immutable underwriting cases from submitted dynamic applications, captures the exact product, questionnaire and rule versions used for the decision, presents role-aware workspaces for underwriters, customers, brokers and platform administrators, and records all transitions, document requests, decisions, conditions and notifications.

The engine is deliberately advisory until a human decision is recorded. Rule definitions can request information, refer a case, request an external assessment or add a note; they cannot approve or decline cover. No quotation automatically becomes an approved underwriting case.

No fake products, fake rates, fake underwriting decisions, fake policy numbers or invented customer statistics were introduced. No policy, payment, commission or ledger side effects were added.

## 2. Scope and constraints observed

- Added a new Django app, `backend/apps/underwriting/`, instead of rewriting the legacy `insurance` or `dynamic_quotation` engines.
- Preserved Phase 6A catalogue behavior, Phase 6B quotation behavior, legacy motor quotation/application flows, policies, claims, payments, finance, analytics and marketplace behavior.
- Added only new tables and additive migrations; no historical migration was edited, deleted or replaced.
- No migrations were applied to `backend/db.sqlite3`; only `makemigrations --check --dry-run` and `migrate --plan` were used against the development database.
- `backend/e2e.sqlite3` was rebuilt by the existing official E2E preparation script during validation. This is an isolated test database.
- Backend authorization, tenant scoping and authority checks remain authoritative. Frontend controls only reflect API permissions.
- No new runtime dependency was introduced. Existing Django, DRF, django-filter, React Query, React Router, lucide-react, Tailwind tokens and shared UI components were reused.
- No hardcoded secrets, commits, pushes, deployments, accounting changes or production operations were performed.
- No scheduler was introduced. Expiry work is exposed through authenticated platform-admin endpoints so the deployment can decide how and when to invoke them.

## 3. Backend implementation

### 3.1 New app files

Created:

- `backend/apps/underwriting/__init__.py`
- `backend/apps/underwriting/apps.py`
- `backend/apps/underwriting/schemas.py`
- `backend/apps/underwriting/modules.py`
- `backend/apps/underwriting/engine.py`
- `backend/apps/underwriting/models.py`
- `backend/apps/underwriting/permissions.py`
- `backend/apps/underwriting/services.py`
- `backend/apps/underwriting/serializers.py`
- `backend/apps/underwriting/views.py`
- `backend/apps/underwriting/urls.py`
- `backend/apps/underwriting/admin.py`
- `backend/apps/underwriting/tests.py`
- `backend/apps/underwriting/migrations/0001_initial.py`
- `backend/apps/underwriting/migrations/0002_seed_assessment_modules.py`
- `backend/apps/underwriting/migrations/__init__.py`

Registered `"apps.underwriting"` in `backend/config/settings.py`.

Mounted the router in `backend/config/urls.py` under `/api/v1/underwriting/`.

### 3.2 Data model

Implemented:

- `UnderwritingRuleSet`
- `UnderwritingAssessmentModule`
- `UnderwritingAuthority`
- `UnderwritingAssessment`
- `UnderwritingEvent`
- `UnderwritingDocumentRequirement`
- `UnderwritingCondition`

Enums:

- `ConfigurationStatus`: `draft`, `submitted`, `under_review`, `approved`, `rejected`, `inactive`
- `AssessmentStatus`: `not_started`, `pending_information`, `submitted`, `initial_review`, `underwriting_review`, `referred`, `additional_information_required`, `approved`, `approved_with_conditions`, `declined`, `withdrawn`, `expired`
- `Decision`: `approved`, `approved_with_conditions`, `declined`, `pending_external_assessment`
- Document requirement statuses: `requested`, `submitted`, `verified`, `rejected`, `expired`
- Document sensitivity: `standard`, `sensitive`
- Condition kinds: `condition`, `exclusion`, `limitation`, `external_assessment`
- Condition statuses: `pending`, `satisfied`, `waived`

`UnderwritingAssessment` stores immutable history through protected links and snapshots:

- customer, insurer, product, product version and category profile;
- application and original dynamic quotation;
- questionnaire schema and active assessment module;
- resolved rule set version;
- `input_snapshot`;
- `product_snapshot`;
- `questionnaire_snapshot`;
- `module_snapshot`;
- `rule_snapshot`;
- `sensitive_answer_count`;
- recommendation/assessment summary;
- decision, reason, notes, authority role, decision maker and decision time;
- assignment history, expiry time and final-status flag.

Sensitive answer values are not copied into underwriting snapshots. Only `sensitive_answer_count` is retained.

### 3.3 Category assessment modules

`backend/apps/underwriting/modules.py` defines `CATEGORY_MODULES` for all ten Phase 6A stable codes:

- `motor`
- `health_medical`
- `life`
- `business_commercial`
- `property_home`
- `travel`
- `marine_cargo`
- `agriculture`
- `personal_accident`
- `liability`

Each module contains structured review sections, expected document types, referral reasons, optional external-assessment guidance and optional sensitive categories. Migration `0002_seed_assessment_modules.py` seeds one active module per category idempotently.

Modules are read-only through the API.

### 3.4 Versioned rule sets

`UnderwritingRuleSet` supports either:

- a platform baseline with `insurer=None` and `product=None`; or
- an insurer/product-specific rule set where the product belongs to that insurer and category.

Unique constraints prevent duplicate versions in either scope. Approved rule sets are immutable and cannot be edited or deleted through the API; a new version is required.

`services.active_rule_set(product)` resolves the highest approved insurer/product-specific version first and falls back to the highest approved platform baseline for the same category.

Rule set moderation transitions:

- `submit`: `draft`, `rejected` or `inactive` → `submitted`
- `start_review`: `submitted` → `under_review`
- `approve`: `under_review` → `approved`
- `request_information`: `under_review` → `submitted`
- `reject`: `submitted` or `under_review` → `rejected`
- `deactivate`: `approved` → `inactive`

Insurer users with product write permission can create and submit their own rule sets. Platform administrators start review, approve, request information, reject and deactivate. Insurers cannot approve their own rule sets.

All transitions write audit records through `apps.audit.services.log_action(...)`.

### 3.5 Safe rule validation and advisory evaluation

`backend/apps/underwriting/schemas.py` enforces allowlisted rule-set keys and values. Supported operators:

- `equals`
- `not_equals`
- `in`
- `not_in`
- `truthy`
- `falsy`
- `greater_than`
- `less_than`
- `required`

Supported advisory recommendations:

- `request_information`
- `refer`
- `external_assessment`
- `note`

Executable or unsafe syntax is rejected, including `eval`, `exec`, `compile`, `lambda`, `import`, `subprocess`, `pickle`, `marshal`, `__import__`, dunder markers, `javascript:`, event-handler markers and script tags.

`RuleSetSerializer.Meta.validators = []` prevents DRF’s default unique-together validator from blocking partial updates; uniqueness remains enforced at the model/database layer.

`backend/apps/underwriting/engine.py`:

- builds context from quotation answers, application status/reference, category code, customer type, product code/name, quotation reference/status and exposure amount;
- uses `Decimal` for numeric comparison and rejects floats, booleans and non-finite values;
- evaluates allowlisted checks against the snapshot context;
- derives required documents from the category module and rule definition;
- derives referral reasons and external-assessment guidance;
- always returns `decision: "manual_underwriter_decision_required"`;
- states explicitly that findings are advisory only and an authorized underwriter must decide.

No config-level `approve` or `decline` recommendation is supported.

### 3.6 Underwriting workflow

`services.create_assessment(...)`:

- accepts only submitted, under-review or information-required dynamic applications;
- creates at most one assessment per dynamic application;
- requires an active assessment module for the category;
- resolves the active rule set;
- snapshots inputs and configuration;
- records sensitive answer count only;
- derives case expiry from `case_validity_days` when configured;
- records a `created` event;
- evaluates advisory findings immediately and refreshes the assessment from the database.

Assessment transitions:

- `start_review`: `not_started`, `submitted`, `pending_information` → `initial_review`
- `under_review`: `initial_review` → `underwriting_review`
- `request_information`: `submitted`, `initial_review`, `underwriting_review`, `referred` → `additional_information_required`
- `provide_information`: `pending_information`, `additional_information_required` → `submitted`
- `refer`: `initial_review`, `underwriting_review` → `referred`
- `withdraw`: pre-final states → `withdrawn`
- `expire`: pre-final states → `expired`

`request_information` and `refer` require a reason.

The assessment status is synchronized back to the dynamic application for mapped states:

- approved statuses → `approved`
- declined → `rejected`
- additional information required → `information_required`
- withdrawn → `withdrawn`
- underwriting review → `under_review`

No policy is issued and no payment or ledger record is created by underwriting.

### 3.7 Assignment and notifications

Assignment is restricted to insurer managers or underwriters with write permission. The target employee must have an active insurer membership in an assignable role and write permission on applications.

Notifications are routed through the existing notification service for:

- assignment;
- referral;
- information request;
- approval;
- decline;
- external assessment;
- expiry;
- upcoming expiry.

The notification key `upcoming_expiry` was added so the expiry reminder uses a specific title/message rather than a generic fallback.

### 3.8 Documents and conditions

`UnderwritingDocumentRequirement` records requested evidence with key, document type, label, instructions, required flag, sensitivity, due date, submitted document, submission time, reviewer, review time and reviewer note.

`services.create_document_requirements(...)` creates requirements from the advisory evaluation when information is requested.

Customer or permitted broker submission:

- verifies the selected `QuotationDocument` belongs to the assessment quotation;
- permits the assessment customer or a permitted broker;
- requires active customer consent for sensitive documents;
- records the submitted document and event.

Insurer review verifies or rejects a submitted document. Rejection requires a reviewer note. Submitted or verified requirements cannot be deleted.

`UnderwritingCondition` records conditions, exclusions, limitations and external assessments with pending/satisfied/waived status. Satisfy and waive actions are insurer-only and write audit events.

### 3.9 Manual decisions and authority

`services.record_decision(...)`:

- rejects decisions on final assessments;
- accepts only the four explicit decision values;
- requires a reason for decline;
- requires at least one condition for approval with conditions;
- resolves `UnderwritingAuthority` through `authority_for(...)`;
- selects a category-specific active authority first, then an all-categories active authority;
- requires active insurer membership, configured `can_review`, and the relevant `can_approve` or `can_decline` flag;
- enforces optional `max_sum_insured` using the advisory exposure amount;
- records decision fields, authority role, decision event, application-status sync and notification.

Platform administrators can view assessments, moderate rule sets, manage expiry endpoints and manage platform-level definitions, but cannot grant insurer underwriting authority and cannot decide an assessment without active insurer membership and configured authority.

### 3.10 Expiry endpoints

No background scheduler was added. Two platform-admin endpoints exist:

- `POST /api/v1/underwriting/assessments/expire-due/` — expires due non-final assessments.
- `POST /api/v1/underwriting/assessments/notify-upcoming-expiry/` — notifies assessments expiring within three days.

`notify_upcoming_expiry()` uses the dedicated `upcoming_expiry` notification text.

### 3.11 API endpoints

Router mounted at `/api/v1/underwriting/`:

- `rule-sets/` — CRUD plus `submit`, `start-review`, `approve`, `reject`, `request-information`, `deactivate`
- `modules/` — read-only category module list/detail
- `authorities/` — CRUD for insurer underwriting authorities
- `assessments/` — list/create/detail plus:
  - `assess`
  - `start-review`
  - `under-review`
  - `request-information`
  - `provide-information`
  - `refer`
  - `withdraw`
  - `expire`
  - `assign`
  - `unassign`
  - `decide`
  - `events`
  - `expire-due`
  - `notify-upcoming-expiry`
- `document-requirements/` — CRUD plus `submit`, `review`
- `conditions/` — read-only list/detail plus `satisfy`, `waive`

Filters are available for status, insurer, product, category, decision, assignment, rule-set scope, document requirement status/sensitivity and condition kind/status.

## 4. Permissions and safe representation

`backend/apps/underwriting/permissions.py` implements:

- `assert_assessment_access`
- `assert_insurer_write`
- `assert_assignment_manager`
- `assert_assignable`
- `assert_platform_admin`
- `assert_rule_owner`
- `assert_rule_viewer`
- `authority_for`
- `broker_can_view`
- `viewer_is_internal`

Rules:

- Customers can view only their own assessments and cannot change underwriting records.
- Brokers can view and submit documents only with an operating `BrokerProfile`, an active insurer appointment with `can_create_referrals`, and an active consented `CustomerAttribution`.
- Insurer users can view and write only within their insurer membership/permission scope.
- Platform administrators can view across insurers but do not automatically gain underwriting decision authority.
- Sensitive documents require active customer consent.

`AssessmentSerializer.to_representation(...)` removes internal fields for non-internal viewers and adds a safe `customer_summary`. Hidden fields include snapshots, recommendation details, assignment reason, decision reason, decision notes, authority role, decision maker and internal identifiers.

`EventSerializer` removes reason and metadata for non-internal viewers. `DocumentRequirementSerializer` removes reviewer notes for non-internal viewers.

## 5. Frontend implementation

Created:

- `frontend/src/pages/underwriting/UnderwritingQueue.jsx`
- `frontend/src/pages/underwriting/UnderwritingCase.jsx`
- `frontend/src/pages/underwriting/UnderwritingQueue.test.jsx`
- `frontend/src/pages/underwriting/UnderwritingCase.test.jsx`
- `frontend/e2e/underwriting.spec.js`

Updated:

- `frontend/src/App.jsx`
- `frontend/src/components/Layout.jsx`

Routes added:

- `/app/underwriting`
- `/app/underwriting/:id`
- `/provider/underwriting`
- `/provider/underwriting/:id`
- `/broker/underwriting`
- `/broker/underwriting/:id`
- `/admin/underwriting`
- `/admin/underwriting/:id`

Navigation and page/detail titles were added for customer, insurer/provider, broker and admin workspaces.

The queue supports status tabs and search over reference, application, product, insurer, category and decision.

The case workspace supports:

- advisory assessment refresh;
- status transitions;
- request information;
- referral;
- assignment and unassignment;
- expiry;
- manual decision submission;
- document requirements;
- document submission;
- document review;
- conditions satisfy/waive;
- event timeline;
- safe customer summary;
- insurer-only internal fields.

The frontend does not evaluate rules locally. Decision and action controls call backend endpoints; server-side authorization remains authoritative.

The platform admin queue displays “Underwriting oversight” while insurer queue displays “Underwriting queue”; this distinction is covered by E2E route checks.

## 6. Migrations and data handling

Generated migrations:

- `backend/apps/underwriting/migrations/0001_initial.py`
  - creates all underwriting tables, indexes and constraints.
- `backend/apps/underwriting/migrations/0002_seed_assessment_modules.py`
  - idempotently seeds ten category assessment modules from `CATEGORY_MODULES`.

No production or development database migration was applied during validation. The full backend validation used `migrate --plan` only. The isolated E2E database was rebuilt by the existing E2E preparation script.

Historical cases retain their own product version, questionnaire schema, module and rule snapshots. Later configuration changes do not mutate existing assessments.

## 7. Validation

### 7.1 Backend

Passed:

- Python compile check for all underwriting Python modules.
- Focused underwriting suite:
  - `Ran 18 tests in 36.607s`
  - `OK`
- Full backend validation chain:
  - `makemigrations --check --dry-run` → `No changes detected`
  - `migrate --plan` → expected planned operations, no application
  - `manage.py check` → `System check identified no issues (0 silenced).`
  - `manage.py test --verbosity 1 --parallel 4` → `Ran 308 tests in 188.895s`, `OK`

Backend test coverage includes:

- all ten seeded category modules;
- rejection of executable or auto-decision rule definitions;
- rule-set moderation and immutability;
- advisory evaluation that never approves;
- customer serializer hiding internal deliberations;
- customer, insurer and broker isolation;
- broker appointment and attribution requirements;
- information request requirements and notification;
- customer document submission;
- authority-required decisions;
- platform admin without membership cannot decide;
- approval with conditions;
- decline reason requirement;
- sensitive answers not copied or exposed;
- no policy or ledger side effects;
- expiry and upcoming-expiry notifications;
- platform admin cannot grant insurer underwriting authority.

### 7.2 Frontend

Passed:

- `npm run lint`
- `npm test`
  - `Test Files 23 passed (23)`
  - `Tests 48 passed (48)`
- `npm run build`
  - Vite production build succeeded.
  - Only non-blocking chunk-size warnings were emitted.

Focused underwriting frontend tests passed:

- queue renders accessible cases with role-specific links;
- insurer decision submission does not evaluate rules client-side;
- customer can submit a requested document by document id.

### 7.3 End-to-end

Passed:

- Focused underwriting E2E:
  - insurer admin, customer, broker and platform admin workspaces
  - `4 passed (20.5s)`
- Full isolated E2E:
  - `35 passed (4.1m)`

E2E used the existing isolated preparation with `backend/e2e.sqlite3`, `backend/e2e-media`, backend port `8001` and frontend port `5174`.

Expected 401/403/404 responses in negative RBAC tests remained test assertions and did not indicate suite failures.

## 8. Deliberate exclusions and limitations

- No automatic underwriting approval is implemented by design.
- No executable rule expressions, config-level approve/decline outcomes or actuarial scoring model were added.
- No scheduler/background job was added; expiry operations must be invoked through the platform-admin endpoints.
- No external medical, motor, claims or credit data source was integrated.
- No policy issuance, payment, commission or ledger posting occurs on underwriting decisions.
- No accounting changes were made.
- Frontend pages are intentionally thin clients over backend authority and status rules.
- Vite, Vitest, staticfiles and expected negative-API warnings are non-blocking and pre-existing in nature.

## 9. Key files

Backend:

- `backend/config/settings.py`
- `backend/config/urls.py`
- `backend/apps/underwriting/schemas.py`
- `backend/apps/underwriting/modules.py`
- `backend/apps/underwriting/engine.py`
- `backend/apps/underwriting/models.py`
- `backend/apps/underwriting/permissions.py`
- `backend/apps/underwriting/services.py`
- `backend/apps/underwriting/serializers.py`
- `backend/apps/underwriting/views.py`
- `backend/apps/underwriting/urls.py`
- `backend/apps/underwriting/admin.py`
- `backend/apps/underwriting/tests.py`
- `backend/apps/underwriting/migrations/0001_initial.py`
- `backend/apps/underwriting/migrations/0002_seed_assessment_modules.py`

Frontend:

- `frontend/src/App.jsx`
- `frontend/src/components/Layout.jsx`
- `frontend/src/pages/underwriting/UnderwritingQueue.jsx`
- `frontend/src/pages/underwriting/UnderwritingCase.jsx`
- `frontend/src/pages/underwriting/UnderwritingQueue.test.jsx`
- `frontend/src/pages/underwriting/UnderwritingCase.test.jsx`
- `frontend/e2e/underwriting.spec.js`

Phase reports retained:

- `INSURECONNECT_PHASE6A_MULTILINE_ARCHITECTURE_REPORT.md`
- `INSURECONNECT_PHASE6B_DYNAMIC_QUOTATION_REPORT.md`
- `INSURECONNECT_PHASE6C_UNDERWRITING_ENGINE_REPORT.md`

## 10. Status

Phase 6C is implemented and validated.

The authoritative engine, role-aware frontend workflows, safe customer/broker representations, underwriting authority model, document and condition handling, audit history, notification hooks and expiry endpoints are in place. Full backend, frontend and isolated E2E suites pass. No production data was migrated, no side effects were introduced and no commit, push or deployment was performed.
