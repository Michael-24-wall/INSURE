# InsureConnect Phase 6B Dynamic Quotation Engine Report

## 1. Objective

Phase 6B introduced a backend-driven, extensible dynamic quotation engine for the multi-line catalogue established in Phase 6A. Insurers can now own versioned questionnaire, pricing, and eligibility definitions; platform administrators moderate those definitions before activation; customers can answer insurer-defined questions and receive either an automatically calculated premium or an explicit insurer-assessment request.

The engine is deliberately additive. The existing motor quotation, application, policy, claim, finance, and marketplace workflows remain unchanged. Dynamic non-motor quotations create separate `DynamicApplication` records and do not issue policies, collect payments, post ledger entries, or invent cover.

No fake products, fake rates, fake quotations, fake underwriting decisions, fake policy numbers, or invented customer statistics were introduced.

## 2. Scope and constraints observed

- Added a new Django app, `backend/apps/dynamic_quotation/`, instead of rewriting the legacy `insurance` quotation engine.
- Preserved all existing product, quotation, application, policy, claim, finance, analytics, dealer, registration, and marketplace behavior.
- Added only new tables, additive migrations, and one questionnaire-definition seed; no production data was modified.
- No historical migration was deleted, replaced, rewritten, or edited.
- No migrations were applied to `backend/db.sqlite3`; only read-only `migrate --plan` was used.
- `backend/e2e.sqlite3` was rebuilt by the existing official E2E preparation script during the final E2E run.
- No backend runtime dependency was added. Existing Django, DRF, django-filter, React Query, React Router, lucide-react, Tailwind tokens, and shared UI components were reused.
- Backend authorization and tenant scoping remain authoritative; frontend controls only reflect API permissions.
- All money arithmetic uses `Decimal`; JSON answers may use decimal strings or integers, never floats.
- No hardcoded secrets, commits, pushes, deployments, accounting changes, or production operations were performed.
- No hardcoded rates, pricing tables, eligibility decisions, or coverage promises were added.

## 3. Backend implementation

### 3.1 New app files

Created:

- `backend/apps/dynamic_quotation/__init__.py`
- `backend/apps/dynamic_quotation/apps.py`
- `backend/apps/dynamic_quotation/models.py`
- `backend/apps/dynamic_quotation/schemas.py`
- `backend/apps/dynamic_quotation/engine.py`
- `backend/apps/dynamic_quotation/services.py`
- `backend/apps/dynamic_quotation/permissions.py`
- `backend/apps/dynamic_quotation/serializers.py`
- `backend/apps/dynamic_quotation/views.py`
- `backend/apps/dynamic_quotation/urls.py`
- `backend/apps/dynamic_quotation/admin.py`
- `backend/apps/dynamic_quotation/tests.py`
- `backend/apps/dynamic_quotation/migrations/0001_initial.py`
- `backend/apps/dynamic_quotation/migrations/0002_seed_questionnaire_schemas.py`

Registered the app in `backend/config/settings.py` and mounted the router in `backend/config/urls.py` under `/api/v1/dynamic-quotation/`.

### 3.2 Data model

Implemented:

- `QuestionnaireSchema`
- `PricingConfiguration`
- `EligibilityRuleSet`
- `DynamicQuotation`
- `SensitiveDataConsent`
- `SensitiveQuotationAnswer`
- `PremiumCalculation`
- `QuotationEvent`
- `QuotationDocument`
- `DynamicApplication`

`ConfigurationStatus` includes `draft`, `submitted`, `under_review`, `approved`, `rejected`, and `inactive`.

`PricingConfiguration.Strategy` includes `fixed_premium`, `rate_table`, `deterministic_rule`, `external_api`, and `manual_assessment`.

`DynamicQuotation.Status` includes `pending_review`, `under_review`, `quoted`, `declined`, `withdrawn`, `expired`, and `converted`.

`DynamicQuotation.EligibilityResult` includes `eligible`, `insurer_review`, `not_eligible`, and `requires_information`.

`DynamicQuotation.PricingStatus` includes `calculated`, `insurer_review`, `unavailable`, and `manual`.

### 3.3 Versioned configuration

Questionnaire, pricing, and eligibility records inherit a shared `InsurerConfiguration` base with:

- optional insurer scope;
- optional product scope;
- required category profile;
- integer version;
- status and moderation timestamps;
- creator, updater, submitter, reviewer, approver, and rejector tracking;
- validated JSON definition;
- unique version constraints for platform-level and insurer/product-level configurations.

A platform-level baseline has `insurer=None` and `product=None`. An insurer-specific configuration must be linked to both an insurer and a product belonging to that insurer and category.

`services.active_config(...)` resolves the approved insurer/product-specific version first, falling back to the approved platform baseline for the same category.

Approved configurations are immutable. They cannot be edited or deleted through the API; a new version is required.

### 3.4 Configuration moderation

`services.py` defines `CONFIG_TRANSITIONS`:

- `submit`: `draft`, `rejected`, or `inactive` → `submitted`
- `start_review`: `submitted` → `under_review`
- `approve`: `under_review` → `approved`
- `request_information`: `under_review` → `submitted`
- `reject`: `submitted` or `under_review` → `rejected`
- `deactivate`: `approved` → `inactive`

Insurer users can create and submit their own configurations. Platform administrators start review, approve, request information, reject, and deactivate. Insurers cannot approve their own configurations.

All transitions write an audit log through `apps.audit.services.log_action(...)`.

### 3.5 Schema validation

`backend/apps/dynamic_quotation/schemas.py` validates all configuration definitions before save and again when answers are submitted.

Supported questionnaire field types:

- `text`
- `textarea`
- `short_text`
- `long_text`
- `number`
- `decimal`
- `currency`
- `boolean`
- `date`
- `date_range`
- `select`
- `multiselect`
- `json`
- `address`
- `country`
- `file_upload`
- `repeating_section`

Questionnaire definitions support groups, display order, descriptions, options, validators, conditional visibility, customer-type visibility, nested repeating sections, sensitivity flags, and consent metadata.

Safety controls include:

- allowed-key whitelists;
- duplicate question-key rejection;
- validation of `visible_when` conditions against known question keys;
- required consent metadata when sensitive questions are used;
- rejection of executable or unsafe syntax such as `eval`, `exec`, `import`, `subprocess`, `pickle`, `__`, `javascript:`, `onerror=`, `onload=`, and `<script`.

`validate_answer_set(...)`:

- rejects unknown answer keys;
- enforces customer-type and conditional visibility;
- validates required answers;
- validates nested repeating sections;
- routes sensitive answers into a separate sensitive payload;
- requires explicit consent with matching version when sensitive questions are applicable.

### 3.6 Questionnaires seed

`0002_seed_questionnaire_schemas.py` inserts approved platform questionnaire version 1 records for all ten Phase 6A categories:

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

These are question definitions only. No pricing, eligibility, premium, or insurer product data is seeded.

The health/medical questionnaire marks member details as sensitive and uses consent version `health_sensitive_v1`. Travel medical notes are also treated as sensitive.

Health products remain constrained by Phase 6A publication rules because `public_products_queryset()` requires `category_profile__publication_available=True`.

### 3.7 Pricing engine

`backend/apps/dynamic_quotation/engine.py` implements deterministic, insurer-owned premium calculation.

- `fixed_premium`: uses the insurer's approved fixed amount.
- `rate_table`: selects an approved non-overlapping band using a decimal answer.
- `deterministic_rule`: multiplies an approved base field by an approved factor with optional bounds.
- `external_api`: no browser or platform-side price invention; returns `Quotation requires insurer assessment.`
- `manual_assessment`: returns `Quotation requires insurer assessment.`

Money values are normalized with `Decimal`, rejected if float or non-finite, and quantized to two decimal places. Adjustments support insurer-defined `tax`, `fee`, `discount`, and `loading` kinds. Negative final premiums are clamped to zero.

Each automatic calculation creates a `PremiumCalculation` with strategy, strategy version, input values, base premium, taxes, fees, discounts, loadings, final premium, currency, method, and timestamp.

Manual insurer quotations are stored with `calculation_method="manual"` and `strategy="manual_assessment"`; the frontend never calculates them.

### 3.8 Eligibility engine

Eligibility definitions contain validated rules with stable IDs, fields, operators, values, results, reasons, priorities, and optional customer-type scopes.

Supported eligibility operators:

- `equals`
- `not_equals`
- `in`
- `not_in`
- `truthy`
- `falsy`
- `required`
- `greater_than`
- `less_than`

Rules are evaluated in priority order. Explicit `not_eligible` outcomes must come from insurer-provided rules; the definition default cannot be `not_eligible`. When no rule matches, the result is `insurer_review` or an insurer-configured `eligible` default. Eligibility is not underwriting approval.

### 3.9 Quotation workflow

`build_quotation(...)` runs atomically and:

- verifies the product is genuinely public and publishable;
- requires a published `ProductVersion` snapshot;
- verifies the questionnaire is approved and matches the product, insurer, and category;
- validates answers and sensitive answers;
- resolves eligibility and pricing configurations;
- stores questionnaire and product snapshots;
- stores consent and sensitive answers separately when applicable;
- records broker attribution as a snapshot from active consented `CustomerAttribution`;
- records a `QuotationEvent` and audit log;
- applies `validity_days` from the insurer pricing definition when supplied.

Additional services support:

- `submit_manual_premium(...)`
- `mark_under_review(...)`
- `decline_quotation(...)`
- `withdraw_quotation(...)`
- `convert_to_application(...)`
- `expire_quotations()`
- `quotation_definition(...)`

`convert_to_application(...)` creates a separate `DynamicApplication` from a quoted, unexpired, non-converted quotation. This does not create a legacy motor `insurance.Application`.

### 3.10 Sensitive data and documents

Sensitive answers are never stored in `DynamicQuotation.answers` and are never returned by `DynamicQuotationSerializer`. They are stored in `SensitiveQuotationAnswer` against an explicit `SensitiveDataConsent`.

`DynamicQuotationSerializer` exposes only a `sensitive_answer_count`.

`QuotationDocument` uses `ValidatedFileField` for uploads and `protected_file_response(...)` for downloads. Sensitive documents require active customer consent for insurer access. Platform administrators retain moderation access.

Broker attribution is informational metadata only. Brokers do not receive confidential underwriting or health data through these endpoints, and no broker commission is posted.

### 3.11 Permissions and tenant isolation

- Insurers can create, view, and submit configurations only for their own insurer/product scope.
- Platform administrators can view and moderate all configurations.
- Platform-only baseline configurations cannot be managed by insurer users.
- Customers can create quotations only from public published products.
- Customers can view and withdraw only their own quotations.
- Insurer users can review, quote, and decline only quotations belonging to their insurer organization.
- Platform administrators can view all quotations and run the expiry action.
- Document access requires quotation access; sensitive document access requires active consent for non-customer, non-platform users.
- Compare results are filtered through the requester's normal quotation queryset.

### 3.12 Public discovery

Public list and definition endpoints reuse `public_products_queryset()`, requiring:

- product status `published`;
- product `is_active=True`;
- active category with `publication_available=True`;
- active insurer;
- verified insurer organization;
- unexpired insurer license;
- valid approved `InsurerCategoryAuthorisation`;
- valid effective date window.

`public_snapshot(...)` removes private pricing and underwriting configuration references from published product snapshots.

The public definition endpoint exposes product metadata, safe product snapshot, active questionnaire definition, and an assessment flag. It does not expose approved pricing definitions, eligibility rules, insurer configuration internals, sensitive answers, or confidential documents.

### 3.13 API endpoints

All endpoints are under `/api/v1/dynamic-quotation/`.

| Endpoint | Purpose |
| --- | --- |
| `GET /public/products/` | Public products available for dynamic quotation |
| `GET /public/products/<uuid:pk>/definition/` | Safe product + active questionnaire definition |
| `GET|POST /questionnaire-schemas/` | Manage questionnaire schemas |
| `GET|PUT|PATCH|DELETE /questionnaire-schemas/<pk>/` | Manage a questionnaire schema |
| `GET|POST /pricing-configurations/` | Manage pricing configurations |
| `GET|PUT|PATCH|DELETE /pricing-configurations/<pk>/` | Manage a pricing configuration |
| `GET|POST /eligibility-rule-sets/` | Manage eligibility rule sets |
| `GET|PUT|PATCH|DELETE /eligibility-rule-sets/<pk>/` | Manage an eligibility rule set |
| `POST /<config-type>/<pk>/submit/` | Insurer submits a draft/rejected/inactive config |
| `POST /<config-type>/<pk>/start-review/` | Platform starts review |
| `POST /<config-type>/<pk>/approve/` | Platform approves a version |
| `POST /<config-type>/<pk>/request-information/` | Platform requests information |
| `POST /<config-type>/<pk>/reject/` | Platform rejects a version |
| `POST /<config-type>/<pk>/deactivate/` | Platform deactivates an approved version |
| `POST /quotations/` | Submit a dynamic quotation request |
| `GET /quotations/` | List requester/insurer/platform-scoped quotations |
| `GET|PUT|PATCH|DELETE /quotations/<pk>/` | Retrieve a quotation; all serialized fields are read-only |
| `POST /quotations/<pk>/withdraw/` | Customer withdraws an open quotation |
| `POST /quotations/<pk>/review/` | Insurer moves a request under review |
| `POST /quotations/<pk>/quote/` | Insurer submits a manual premium |
| `POST /quotations/<pk>/decline/` | Insurer declines with a reason |
| `POST /quotations/<pk>/convert-to-application/` | Customer converts a quoted request into a `DynamicApplication` |
| `GET /quotations/<pk>/events/` | Quotation event history |
| `POST /quotations/compare/` | Compare up to six accessible quotations |
| `POST /quotations/expire/` | Platform-run expiry sweep |
| `GET|POST /quotations/<quotation_pk>/documents/` | List or upload documents |
| `GET|PUT|PATCH|DELETE /quotations/<quotation_pk>/documents/<pk>/` | Manage a document |
| `GET /quotations/<quotation_pk>/documents/<pk>/download/` | Protected document download |
| `GET /applications/` | List scoped `DynamicApplication` records |

### 3.14 Additive migrations

Generated additive migrations only:

- `backend/apps/dynamic_quotation/migrations/0001_initial.py`
- `backend/apps/dynamic_quotation/migrations/0002_seed_questionnaire_schemas.py`

`0002_seed_questionnaire_schemas.py` depends on `product_catalog.0002_seed_category_registry` and `dynamic_quotation.0001_initial`. No existing migration was changed.

## 4. Frontend implementation

### 4.1 New files

Created:

- `frontend/src/pages/quotation/DynamicQuotationProducts.jsx`
- `frontend/src/pages/quotation/DynamicQuotationStart.jsx`
- `frontend/src/pages/quotation/DynamicQuotationDetail.jsx`
- `frontend/src/pages/quotation/DynamicQuotationCompare.jsx`
- `frontend/src/pages/quotation/DynamicQuotationReview.jsx`
- `frontend/src/pages/quotation/DynamicQuotationConfig.jsx`
- `frontend/src/pages/quotation/DynamicQuotationStart.test.jsx`
- `frontend/src/pages/quotation/DynamicQuotationDetail.test.jsx`
- `frontend/src/pages/quotation/DynamicQuotationReview.test.jsx`
- `frontend/src/pages/admin/DynamicQuotationModeration.jsx`

Updated:

- `frontend/src/App.jsx`
- `frontend/src/components/PublicLayout.jsx`
- `frontend/src/components/Layout.jsx`

### 4.2 Public discovery and questionnaire entry

`DynamicQuotationProducts.jsx` provides a public marketplace for publishable dynamic-quotation products with search, category filtering, insurer display, product version, and links to the questionnaire flow.

`DynamicQuotationStart.jsx` renders backend-defined questionnaire groups and fields, including conditional visibility, customer-type visibility, repeating sections, multiselect, date ranges, addresses, and sensitive-field badges. It:

- never calculates a premium in the browser;
- displays the backend assessment message when pricing requires insurer review;
- separates `answers`, `sensitive_answers`, and `consent` in the submission payload;
- requires an explicit consent checkbox before submitting sensitive information;
- routes the user to the created quotation detail page after submission.

### 4.3 Customer quotation workspace

`DynamicQuotationReview.jsx` shows customer, insurer, or platform-appropriate quotation lists with status filtering and compare selection.

`DynamicQuotationDetail.jsx` shows:

- quotation reference, product, insurer, category, customer type, and status;
- backend assessment message or decline reason;
- eligibility and pricing status;
- premium breakdown when one exists;
- event timeline;
- document upload and protected download;
- withdraw action for open requests;
- convert-to-application action for quoted requests.

`DynamicQuotationCompare.jsx` compares up to six selected quotations through the backend compare endpoint. Selection is stored locally under `autoinssure.dynamic-quotation.compare`. Comparison output contains only safe quotation summaries and never private configuration data.

### 4.4 Insurer configuration and review

`DynamicQuotationConfig.jsx` lets insurer users create versioned questionnaire, pricing, and eligibility definitions from validated JSON templates, choose a pricing strategy, submit definitions for moderation, and inspect status/history.

`DynamicQuotationReview.jsx` provides insurer review actions:

- start review;
- enter a manual premium with currency and notes;
- decline with a reason.

Manual premium entry posts to the backend; no client-side pricing is performed.

### 4.5 Platform administration

`DynamicQuotationModeration.jsx` provides platform-only tabs for questionnaire, pricing, and eligibility configuration queues. It supports:

- start review;
- approve;
- request information with a required reason;
- reject with a required reason;
- deactivate approved versions.

The page states that approval activates a version for quotation use and that insurers cannot approve their own work.

### 4.6 Routes and navigation

Added routes:

- `/marketplace/quotations`
- `/marketplace/quotations/:productId`
- `/app/quotations`
- `/app/quotations/compare`
- `/app/quotations/:id`
- `/provider/quotations`
- `/provider/quotation-config`
- `/admin/quotation-config`

Navigation links were added for public dynamic quotations, customer quotations, insurer quotation review/configuration, and platform quotation moderation.

## 5. Validation results

### 5.1 Focused backend tests

Command:

```bash
cd backend
.venv/Scripts/python.exe manage.py test apps.dynamic_quotation --verbosity 1
```

Result: PASSED with `19` tests, `Ran 19 tests in 79.678s`, and `OK`.

Focused coverage includes unsafe configuration rejection, conditional/repeating questionnaires, decimal-only pricing, eligibility defaults, ten-category questionnaire seed and health consent, private configuration exposure, automatic pricing, missing-pricing assessment message, unapproved pricing rejection, sensitive answer isolation, explicit consent, manual premium events, dynamic application conversion, customer isolation, insurer moderation boundary, multi-insurer comparison, protected documents, unpublished product rejection, and unknown answer-key rejection.

### 5.2 Full backend suite, system checks, and migration checks

Commands:

```bash
cd backend
.venv/Scripts/python.exe manage.py makemigrations --check --dry-run
.venv/Scripts/python.exe manage.py migrate --plan
.venv/Scripts/python.exe manage.py check
.venv/Scripts/python.exe manage.py test --verbosity 1 --parallel 4
```

Results:

- `makemigrations --check --dry-run`: PASSED with `No changes detected`.
- `migrate --plan`: PASSED as a read-only plan; no migrations were applied.
- `manage.py check`: PASSED with `System check identified no issues (0 silenced).`
- Full backend suite: PASSED with `290` tests in `356.848s` and `OK`.

The read-only plan includes the pre-existing unapplied migrations plus:

- `dynamic_quotation.0001_initial`
- `dynamic_quotation.0002_seed_questionnaire_schemas`

No migration was applied to the default development database.

### 5.3 Frontend lint, tests, and build

Command:

```bash
cd frontend
npm run lint && npm test && npm run build
```

Results:

- ESLint: PASSED with no errors or warnings.
- Vitest: PASSED with `21` test files and `45` tests.
- Vite production build: PASSED with `2971` modules transformed and build completed in `27.59s`.

The build output contains the pre-existing chunk-size warning plus pre-existing Vite/Vitest deprecation and `--localstorage-file` notices; none affected the result.

### 5.4 Official end-to-end suite

Command:

```bash
cd frontend
CI=1 npm run test:e2e
```

Result: PASSED with `31 passed (4.1m)` and no failures.

The suite used the official `frontend/e2e/playwright.config.js`: Playwright Chromium with the installed Chrome channel, `workers: 1`, `fullyParallel: false`, fresh backend and frontend servers because `CI=1`, and the isolated E2E database created by the existing preparation script.

The final E2E run confirmed that the original motor/product/dealer/claims/finance/governance/registration/workforce flows were not regressed by Phase 6B. Dynamic quotation behavior itself is covered by the focused backend tests and the three new frontend component tests.

## 6. Known environmental notes

- `backend/db.sqlite3` still has pre-existing migration drift plus the additive Phase 6A and Phase 6B migrations; it was intentionally left unchanged.
- `backend/e2e.sqlite3` is rebuilt by the official E2E preparation script and had all migrations applied during the final E2E run.
- Django tests emit expected warnings for unauthenticated, forbidden, not-found, and bad-request assertions, plus a pre-existing missing `staticfiles` directory warning; these did not affect results.
- Vite/Vitest deprecation notices, `--localstorage-file` warnings, and the chunk-size build warning are non-fatal and pre-existing.
- Public dynamic quotation availability depends on real published catalogue products. Only questionnaire definitions are seeded; product publication and insurer pricing remain real insurer/platform actions.
- The dynamic quotation pages do not issue policies, collect payments, post finance entries, or modify legacy motor records.
- No production, deployment, database migration, commit, push, or secret changes were made.

## 7. Final status

PASSED — Phase 6B is fully implemented and validated in the final verification run.

- Additive dynamic quotation backend delivered.
- Versioned insurer-owned questionnaire, pricing, and eligibility configuration delivered.
- Platform moderation workflow delivered.
- Decimal-only deterministic pricing and insurer-assessment fallback delivered.
- Sensitive answer isolation and explicit consent delivered.
- Protected document upload/download delivered.
- Multi-insurer quotation comparison delivered.
- Separate dynamic application conversion delivered.
- Public, customer, insurer, and admin frontend experiences delivered.
- Motor transactional workflows preserved.
- Backend focused tests, full backend suite, system checks, migration checks, frontend lint/tests/build, and official full E2E suite all passed.
- No unresolved functional validation blockers remain.
