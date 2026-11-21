# InsureConnect Phase 6A Multi-Line Insurance Catalogue Architecture Report

## 1. Objective

Phase 6A introduced a scalable, additive multi-line insurance product architecture covering motor, health/medical, life, business/commercial, property/home, travel, marine/cargo, agriculture, personal accident, and liability insurance. Product definitions, category configuration schemas, coverage structures, versioning, moderation, publication, and public discovery are now modeled without changing the existing motor quotation/application/policy/claims engine.

No fake products, prices, quotes, underwriting rules, coverage promises, transactions, policy numbers, or customer statistics were introduced. The existing motor workflow remains transactional; newly expanding lines are represented as insurer-defined product definitions only.

## 2. Scope and constraints observed

- Added a new Django app, `backend/apps/product_catalog/`, instead of rewriting `backend/apps/insurance/`.
- Preserved all existing product, quotation, application, policy, claim, finance, analytics, and marketplace behavior.
- Added only new tables, additive migrations, and one category/configuration registry seed; no production data was modified.
- No historical migration was deleted, replaced, rewritten, or edited.
- No migrations were applied to `backend/db.sqlite3`; only read-only `migrate --plan` was used.
- `backend/e2e.sqlite3` was rebuilt by the existing official E2E preparation script during the final E2E run.
- No new runtime dependencies were added; existing React Query, React Router, lucide-react, Tailwind tokens, and shared UI components were reused.
- Backend authorization and tenant scoping are authoritative; frontend controls only reflect API permissions.
- No hardcoded secrets, commits, pushes, deployments, accounting changes, or production operations were performed.
- No fake product or pricing seed data was added.

## 3. Backend implementation

### 3.1 New app files

Created:

- `backend/apps/product_catalog/__init__.py`
- `backend/apps/product_catalog/apps.py`
- `backend/apps/product_catalog/models.py`
- `backend/apps/product_catalog/schemas.py`
- `backend/apps/product_catalog/services.py`
- `backend/apps/product_catalog/permissions.py`
- `backend/apps/product_catalog/serializers.py`
- `backend/apps/product_catalog/views.py`
- `backend/apps/product_catalog/urls.py`
- `backend/apps/product_catalog/admin.py`
- `backend/apps/product_catalog/tests.py`
- `backend/apps/product_catalog/migrations/0001_initial.py`
- `backend/apps/product_catalog/migrations/0002_seed_category_registry.py`

Registered the app in `backend/config/settings.py` and mounted the router in `backend/config/urls.py` under `/api/v1/catalog/`.

### 3.2 Data model

Implemented:

- `CategoryProfile`
- `CategoryConfiguration`
- `InsuranceProduct`
- `ProductConfiguration`
- `CoverageGroup`
- `CoverageItem`
- `CoveragePackage`
- `ProductExclusion`
- `EligibilityRequirement`
- `RequiredDocument`
- `ProductAddOn`
- `ProductVersion`
- `ProductModerationEvent`

`InsuranceProduct.Status` includes `draft`, `submitted`, `under_review`, `information_required`, `approved`, `published`, `rejected`, `suspended`, `expired`, and `withdrawn`.

`InsuranceProduct.CustomerType` includes `individual`, `business`, `group`, and `all`.

### 3.3 Category registry

`backend/apps/product_catalog/migrations/0002_seed_category_registry.py` seeds ten category profiles and active category configuration schema version 1 records.

| Stable code | Display name | Icon | Publication availability |
| --- | --- | --- | --- |
| `motor` | Motor Insurance | `Car` | Available |
| `health_medical` | Health & Medical Insurance | `HeartPulse` | Expanding |
| `life` | Life Insurance | `Users` | Expanding |
| `business_commercial` | Business & Commercial Insurance | `Building2` | Expanding |
| `property_home` | Property & Home Insurance | `House` | Expanding |
| `travel` | Travel Insurance | `Plane` | Expanding |
| `marine_cargo` | Marine & Cargo Insurance | `Ship` | Expanding |
| `agriculture` | Agriculture Insurance | `Wheat` | Expanding |
| `personal_accident` | Personal Accident Insurance | `ShieldPlus` | Expanding |
| `liability` | Liability Insurance | `Scale` | Expanding |

Public category discovery filters on `active=True`, so all ten registry categories are visible. Public product discovery also requires `publication_available=True` on the category, so only genuinely publishable lines can expose products.

### 3.4 Configuration schemas

`backend/apps/product_catalog/schemas.py` defines validated category and product configuration groups:

- `product_configuration_fields`
- `customer_information_requirements`
- `risk_information_requirements`
- `required_supporting_documents`
- `coverage_structure`
- `eligibility_rules`
- `pricing_configuration`
- `underwriting_configuration`
- `workflow_references`

Supported field types include `text`, `textarea`, `number`, `decimal`, `boolean`, `date`, `select`, `multiselect`, and `json`.

`validate_category_configuration(...)` validates platform-managed schemas. `validate_product_configuration(...)` validates insurer product values against the active category schema. Product pricing and underwriting are stored only as references; Phase 6A does not invent rates, rules, fees, or quotes.

### 3.5 Versioning and moderation

`backend/apps/product_catalog/services.py` implements:

- `build_product_snapshot(product)`
- `record_product_version(...)`
- `record_moderation_event(...)`
- `mark_material_change(...)`
- `transition_product(...)`
- `public_products_queryset()`
- `TRANSITIONS`

Supported transitions include `submit`, `start_review`, `request_information`, `approve`, `publish`, `reject`, `suspend`, `expire`, and `withdraw`.

Snapshots include resolved configuration values plus approval and publication metadata. Material changes on approved or published products force the product back to `under_review` and deactivate the previous product state.

Date/time values in snapshots are normalized through `_json_value(...)` so approval, publication, and effective-date values are JSON-serializable.

### 3.6 Permissions and tenant isolation

- Insurer users can create and edit products only for their own insurer organization.
- Platform admins can review and moderate all insurer products.
- Platform admins without insurer membership cannot create or edit insurer-owned products as if they were the insurer.
- Customers cannot manage catalog products.
- Category and configuration management is platform-only.
- Nested product definition endpoints inherit product-level insurer scoping.

### 3.7 Public discovery

Public product visibility requires all of the following:

- product status `published` and `is_active=True`;
- active category with `publication_available=True`;
- active insurer;
- verified insurer organization;
- unexpired insurer license;
- valid approved `InsurerCategoryAuthorisation`;
- valid effective-from and effective-to date window.

Public serializers expose product definitions, coverage, exclusions, eligibility, required documents, add-ons, category, insurer, version, and real product features. They exclude pricing references, underwriting references, rates, fees, quotes, and invented benefits.

### 3.8 API endpoints

All endpoints are under `/api/v1/catalog/`.

| Endpoint | Purpose |
| --- | --- |
| `GET /categories/` | List registry categories |
| `POST /categories/` | Create category |
| `GET /category-configurations/` | List active/historical configuration schemas |
| `POST /category-configurations/` | Create schema version |
| `GET /products/` | List insurer-scoped products |
| `POST /products/` | Create insurer product |
| `GET /public/categories/` | Public category registry |
| `GET /public/products/` | Public published products |
| `POST /public/products/compare/` | Compare selected published product definitions |
| `GET|POST /products/<uuid:product_pk>/coverage-groups/` | Manage coverage groups |
| `GET|POST /products/<uuid:product_pk>/coverage-items/` | Manage coverage items |
| `GET|POST /products/<uuid:product_pk>/coverage-packages/` | Manage coverage packages |
| `GET|POST /products/<uuid:product_pk>/exclusions/` | Manage exclusions |
| `GET|POST /products/<uuid:product_pk>/eligibility/` | Manage eligibility requirements |
| `GET|POST /products/<uuid:product_pk>/documents/` | Manage required documents |
| `GET|POST /products/<uuid:product_pk>/add-ons/` | Manage add-ons |
| `GET|PUT|PATCH /products/<uuid:pk>/configuration/` | Manage validated product configuration |
| `GET /products/<uuid:pk>/configuration/schema/` | Retrieve active category schema |
| `POST /products/<uuid:pk>/submit/` | Submit draft product |
| `POST /products/<uuid:pk>/withdraw/` | Withdraw product |
| `POST /products/<uuid:pk>/start-review/` | Platform review transition |
| `POST /products/<uuid:pk>/request-information/` | Request insurer information |
| `POST /products/<uuid:pk>/approve/` | Platform approval |
| `POST /products/<uuid:pk>/publish/` | Platform publication |
| `POST /products/<uuid:pk>/reject/` | Platform rejection |
| `POST /products/<uuid:pk>/suspend/` | Suspend publication |
| `POST /products/<uuid:pk>/expire/` | Expire product |
| `GET /products/<uuid:pk>/versions/` | Product version history |
| `GET /products/<uuid:pk>/events/` | Moderation event history |

### 3.9 Additive migrations

Generated additive migrations only:

- `backend/apps/product_catalog/migrations/0001_initial.py`
- `backend/apps/product_catalog/migrations/0002_seed_category_registry.py`

`0001_initial.py` depends on the existing `insurance.0008_insurerdocument_replaces_and_more` migration and the swappable user model. No existing migration was changed.

## 4. Frontend implementation

### 4.1 New files

Created:

- `frontend/src/components/CatalogIcon.jsx`
- `frontend/src/pages/provider/CatalogProducts.jsx`
- `frontend/src/pages/admin/CatalogAdmin.jsx`
- `frontend/src/pages/public/CatalogHome.jsx`
- `frontend/src/pages/public/CatalogCategory.jsx`
- `frontend/src/pages/public/CatalogProductDetail.jsx`
- `frontend/src/pages/public/CatalogCompare.jsx`
- `frontend/src/pages/public/catalogStore.js`
- `frontend/src/pages/admin/CatalogAdmin.test.jsx`
- `frontend/src/pages/public/CatalogHome.test.jsx`
- `frontend/src/pages/public/CatalogCompare.test.jsx`
- `frontend/src/pages/public/catalogStore.test.js`

### 4.2 Provider experience

`CatalogProducts.jsx` provides insurer product management:

- multi-line product list with search and status/category filters;
- create/edit product modal;
- active-schema-driven product configuration editor;
- coverage, package, exclusion, eligibility, document, and add-on editors;
- version and moderation event history;
- submit and withdraw actions;
- no price, quote, premium, or policy-issuance controls for expanding lines.

### 4.3 Platform administration

`CatalogAdmin.jsx` provides:

- category registry management;
- category configuration schema activation;
- product moderation queue;
- platform-only review, request-information, approve, publish, reject, suspend, expire, and withdraw actions;
- real product/insurer/category data only.

### 4.4 Public discovery

Public pages provide:

- category home listing all ten registry categories;
- category detail with published products for that line;
- product detail with coverage, packages, exclusions, required documents, features, insurer, version, and publication metadata;
- side-by-side comparison of up to four selected published definitions;
- explicit messaging that pages do not quote premiums, calculate rates, issue cover, or create policies.

Compare selection is stored locally under `autoinssure.catalog.compare` and capped at four product IDs.

### 4.5 Routes and navigation

Updated:

- `frontend/src/App.jsx`
- `frontend/src/components/Layout.jsx`
- `frontend/src/components/PublicLayout.jsx`
- `frontend/src/test/setup.js`

Added routes:

- `/marketplace/catalog`
- `/marketplace/catalog/category/:code`
- `/marketplace/catalog/product/:id`
- `/marketplace/catalog/compare`
- `/provider/catalog/products`
- `/admin/catalog`

Navigation links were added for the multi-line catalogue in public, provider, and admin layouts.

`frontend/src/test/setup.js` now provides an in-memory `localStorage` shim when the current Vitest/jsdom environment exposes a non-functional storage object. This affects tests only.

## 5. Validation results

### 5.1 Focused backend tests

Command:

```bash
cd backend
.venv/Scripts/python.exe manage.py test apps.product_catalog --verbosity 1
```

Result: PASSED with `15` tests, `Ran 15 tests in 24.031s`, and `OK`.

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
- Full backend suite: PASSED with `271` tests in `277.204s` and `OK`.

The read-only plan includes the pre-existing unapplied migrations plus:

- `product_catalog.0001_initial`
- `product_catalog.0002_seed_category_registry`

No migration was applied to the default development database.

### 5.3 Frontend lint, tests, and build

Command:

```bash
cd frontend
npm run lint && npm test && npm run build
```

Results:

- ESLint: PASSED with no errors or warnings.
- Vitest: PASSED with `18` test files and `42` tests.
- Vite production build: PASSED with `2964` modules transformed and build completed in `17.80s`.

Remaining build output contains the pre-existing chunk-size warning; no build failure occurred.

### 5.4 Official end-to-end suite

Command:

```bash
cd frontend
CI=1 npm run test:e2e
```

Result: PASSED with `31 passed (7.0m)`, `0 failed`, `0 skipped`, and `0 flaky`.

The suite used the official `frontend/e2e/playwright.config.js`: Playwright Chromium with the installed Chrome channel, `workers: 1`, `fullyParallel: false`, fresh backend and frontend servers because `CI=1`, and the isolated E2E database created by the existing preparation script.

The final E2E run covered all existing motor/product/dealer/claims/finance/governance/registration/workforce flows and confirmed that Phase 6A did not regress the original platform.

## 6. Known environmental notes

- `backend/db.sqlite3` still has pre-existing migration drift plus the new additive Phase 6A migrations; it was intentionally left unchanged.
- `backend/e2e.sqlite3` is rebuilt by the official E2E preparation script and had all migrations applied during the final E2E run.
- Django tests emit expected warnings for unauthenticated, forbidden, not-found, and bad-request assertions, plus a pre-existing missing `staticfiles` directory warning; these did not affect results.
- Vite/Vitest deprecation notices and the chunk-size build warning are non-fatal and pre-existing.
- The public catalogue deliberately shows no price data because no real pricing engine or insurer-provided rates were supplied in Phase 6A.
- No production, deployment, database migration, commit, push, or secret changes were made.

## 7. Final status

PASSED — Phase 6A is fully implemented and validated in the final verification run.

- Additive multi-line catalogue backend delivered.
- Ten-category registry with validated configuration schemas delivered.
- Insurer product definition management delivered.
- Platform moderation, publication, versioning, and event history delivered.
- Public discovery, detail, and comparison delivered.
- Motor transactional workflows preserved.
- Backend focused tests, full backend suite, system checks, migration checks, frontend lint/tests/build, and official full E2E suite all passed.
- No unresolved functional validation blockers remain.
