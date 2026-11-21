# INSURECONNECT Marketplace Governance Report

## 1. Existing functionality inspected

- `INSURECONNECT_MARKETPLACE_ACCEPTANCE_REPORT.md`, `INSURECONNECT_IMPLEMENTATION_REPORT.md` and related onboarding/verification/architecture documentation.
- Existing insurer onboarding, document review, product moderation, product deals, public marketplace, quotation, application, payment, policy, claims, analytics, audit, integration and organization code.
- Baseline validation before governance changes:
  - `python manage.py test apps`: 202 passed.
  - `npm test -- --run`: 26 passed across 9 files.
  - `npx playwright test --config=e2e/playwright.config.js`: 22 passed.
  - `npm run lint`, `npm run build` and `python manage.py makemigrations --check --dry-run`: passed.
- Public marketplace contracts were preserved:
  - `/api/v1/public/products/` remains paginated with `StandardPagination` and `PAGE_SIZE=25`.
  - `/api/v1/public/deals/` remains an unpaginated list.
  - `Product` and `ProductDeal` APIs still accept omitted `insurer` and assign the provider's insurer server-side.
  - Only Motor has transactional quotation/application/payment/policy/claims flows.

## 2. Files changed

### Backend

- `backend/apps/insurance/models.py`
- `backend/apps/insurance/lifecycle.py`
- `backend/apps/insurance/onboarding_views.py`
- `backend/apps/insurance/onboarding_serializers.py`
- `backend/apps/insurance/views.py`
- `backend/apps/insurance/serializers.py`
- `backend/apps/insurance/services.py`
- `backend/apps/insurance/marketplace.py`
- `backend/apps/insurance/public_views.py`
- `backend/apps/insurance/tests_governance.py`
- `backend/apps/insurance/migrations/0008_insurerdocument_replaces_and_more.py`
- `backend/apps/analytics/models.py`
- `backend/apps/analytics/services.py`
- `backend/apps/analytics/views.py`
- `backend/apps/analytics/analytics_urls.py`
- `backend/apps/analytics/migrations/0001_initial.py`
- `backend/apps/organizations/views.py`
- `backend/apps/integrations/crypto.py`
- `backend/apps/integrations/tests.py`
- `backend/apps/integrations/management/commands/rotate_credential_encryption.py`
- `backend/apps/common/management/commands/check_integrations.py`
- `backend/config/settings.py`

### Frontend

- `frontend/src/pages/admin/Verification.jsx`
- `frontend/src/pages/provider/Onboarding.jsx`
- `frontend/src/pages/provider/Onboarding.test.jsx`
- `frontend/src/pages/admin/ProductModeration.jsx`
- `frontend/src/pages/admin/DealModeration.jsx`
- `frontend/src/pages/admin/DealModeration.test.jsx`
- `frontend/src/lib/constants.js`
- `frontend/src/components/ui.jsx`
- `frontend/src/App.jsx`
- `frontend/src/components/Layout.jsx`
- `frontend/e2e/governance.spec.js`

## 3. New functionality implemented

### Insurer document governance

- Added document states `REPLACEMENT_REQUIRED` and `REPLACED`.
- Added `InsurerDocument.replaces` self-relation and `InsurerDocumentHistory`.
- Added document review actions: verify, reject and request replacement; notes are required for reject/replacement.
- Rejects and replacement requests notify provider organisation members.
- Replacement uploads require an eligible prior document from the same application and mark the previous document `REPLACED`.
- Replaced documents cannot be reviewed again or downloaded through stale replacement paths.
- Document download uses scoped `_assert_document_access`.
- Resubmitting an application resets rejected and replacement-required documents to pending.
- Added an application-scoped document history endpoint.

### Product and deal governance

- Added `ProductDealStatusHistory` and exposed it on `ProductDealSerializer`.
- Added deal services for submit, start review, request information, approve, reject, suspend, expire and withdraw.
- Deal submission, approval and publication require a published, authorised, active-period product owned by the same insurer.
- Material edits to approved, published or suspended deals return them to review and clear publication state.
- Added product request-information and expire services; suspend validates current status.
- Compliance refresh records product versions/logs and expires expired promotions.
- Added admin deal moderation UI at `/admin/deals` with filters, search and lifecycle actions.
- Product moderation UI gained request-information, expire and withdrawal controls.

### Marketplace analytics

- Added `MarketplaceEvent` with privacy-conscious deduplication and subject hashing.
- Recorded public marketplace views, enquiries, quote requests, application submissions and conversions.
- Application submission/conversion events use stable dedupe keys per application.
- Added scoped marketplace event list and summary endpoints:
  - `/api/v1/analytics/marketplace-events/`
  - `/api/v1/analytics/marketplace-events/summary/`
- Platform admins see all events; providers see only their insurer IDs; other roles receive `403`.
- Admin and provider dashboards include marketplace summaries.

### Credential hardening

- Rejected known insecure encryption keys in non-debug environments.
- Added current/previous credential encryption key support, decrypt fallback and re-encryption.
- Added `python manage.py rotate_credential_encryption` with `--dry-run`, audit logging and no secret output.
- Integration readiness checks now use the shared insecure-key list.

### Deterministic pagination

- Organization and insurer admin lists are explicitly ordered by name/display name and ID, removing unordered pagination warnings.

### Regression fix

- Full backend validation exposed `KeyError: 'notes'` when document review omitted notes.
- `backend/apps/insurance/onboarding_views.py` now uses `serializer.validated_data.get("notes", "").strip()`.

## 4. Database changes

- `backend/apps/insurance/migrations/0008_insurerdocument_replaces_and_more.py`
  - Adds `InsurerDocument.replaces`.
  - Alters `InsurerDocument.status`.
  - Creates `InsurerDocumentHistory`.
  - Creates `ProductDealStatusHistory`.
- `backend/apps/analytics/migrations/0001_initial.py`
  - Creates `MarketplaceEvent`.
- No existing migration was deleted or rewritten.
- No production database was reset, dropped, truncated or recreated.
- `npm run prepare:e2e` reseeded only the isolated `backend/e2e.sqlite3` database and `backend/e2e-media/` media directory.
- `python manage.py makemigrations --check --dry-run` reported `No changes detected`.

## 5. Security and authorization checks

- Product and deal public visibility still requires published state plus active, verified insurer eligibility.
- Providers cannot approve or publish their own products or deals.
- Deal lifecycle actions are platform-admin only; provider-created deals remain tenant scoped.
- Document downloads require authenticated, scoped access.
- Marketplace analytics endpoints are role scoped; non-admin/non-provider access returns `403`.
- Quotation generation remains Motor-only and excludes unpublished or unauthorised products.
- Credential rotation skips unreadable values, supports dry-run and logs only non-secret metadata.
- No credentials, private documents, account codes, chart-of-accounts entries or settlement records were exposed or changed.
- RBAC and tenant isolation were exercised by backend tests and the Playwright suite.

## 6. Test results

| Command | Result |
|---|---|
| `python manage.py check` | Passed with 0 issues |
| `python manage.py test apps` | 212 passed |
| `npm test -- --run` | 11 files, 29 tests passed |
| `npm run lint` | Passed |
| `npm run build` | Passed; pre-existing chunk-size warning only |
| `npm run prepare:e2e` | E2E seed ready in isolated database |
| `npx playwright test --config=e2e/playwright.config.js` | 23 passed in 5.3 minutes |
| `python manage.py makemigrations --check --dry-run` | No changes detected |

- New backend governance tests cover deal lifecycle/history, public visibility, material edits, product governance/RBAC, document replacement/history/locks, analytics events/scoping/deduplication and credential rotation.
- New frontend tests cover admin deal actions and provider replacement-document UI.
- New E2E governance coverage drives the admin deal lifecycle through `/admin/deals`, verifies public appearance/disappearance and confirms analytics evidence.
- Test-only selector/race adjustments were made in `frontend/e2e/governance.spec.js`; no production behavior was changed for those adjustments.

## 7. Remaining limitations

- Live M-Pesa Daraja, Flutterwave, SMS delivery and S3-compatible private storage were not exercised against real external services.
- Dedicated consent UI for anonymous marketplace analytics is not implemented; event storage is privacy-conscious but does not replace an explicit consent experience.
- Non-motor products remain discovery-only. No non-motor underwriting/application transaction engine was added.
- No accounting postings, settlement logic or historical financial records were changed.
- No commit, push, deploy or production operation was performed.
- No fake production insurance products, quotations, deals or policies were created; E2E data is isolated and clearly test-scoped.

## 8. Required manual configuration

- Set a strong `CREDENTIAL_ENCRYPTION_KEY`; configure `CREDENTIAL_ENCRYPTION_PREVIOUS_KEYS` only for migration from an old key.
- Run `python manage.py rotate_credential_encryption --dry-run` before real key rotation, then run it without `--dry-run` when approved.
- Configure M-Pesa Daraja credentials and `M_PESA_ALLOWED_IPS`.
- Configure Flutterwave credentials and `FLW_WEBHOOK_HASH`.
- Configure an approved SMS adapter, sender ID and credentials.
- Approve and configure S3-compatible private storage before moving private documents off local/ephemeral storage.
- Rotate the previously exposed Gmail app password and keep SMTP credentials private.
- Define and approve the marketplace analytics consent policy before relying on event analytics for consent-sensitive reporting.

## 9. Confirmation motor workflows remain intact

- Existing Motor quotation, offer selection, application submission, approval, payment verification, policy issuance, policy document and claims paths were preserved.
- The full Playwright suite passed all 23 existing and new tests, including the customer journey, dealer network flow, public marketplace and RBAC/tenant-isolation checks.
- No changes were made to accounting, settlement or historical financial workflows.

## 10. Deployment and repository confirmation

- No commit was created.
- No push was performed.
- No deployment was performed.
- No production data or production database was modified.
