# INSURECONNECT Marketplace Acceptance Report

## Scope

Real-browser acceptance of the insurer marketplace using isolated E2E infrastructure:

- Backend: `http://127.0.0.1:8001`, database `backend/e2e.sqlite3`, media `backend/e2e-media/`
- Frontend: `http://127.0.0.1:5174`
- Browser: Playwright Chromium
- Test: `frontend/e2e/acceptance.spec.js`
- Screenshots: `acceptance-artifacts/insurer-marketplace/` (27 images)

No production data, financial records, account codes, migrations or external services were modified.

## Result

**PASS.** The complete tested marketplace journey succeeded:

Registration → email verification → insurer onboarding → evidence upload → application submission → pending-product restriction → admin notification → evidence review → insurer approval → provider approval state → product draft → submission → hidden-from-public checks → admin product review → approval → publication → public marketplace/category/insurer/product discovery → customer live quotation → offer selection → application submission → RBAC/tenant checks → analytics/audit checks → clean browser/server diagnostics.

## Acceptance matrix

| Area | Result | Evidence |
|---|---|---|
| Public landing and marketplace baseline | PASS | 01 |
| Fresh provider registration and email verification | PASS | 02 |
| Provider onboarding fields and three PDF evidence uploads | PASS | 03 |
| Insurer application submitted with required evidence | PASS | 04 |
| Unverified insurer cannot publish a product | PASS | 05 |
| Admin receives insurer submission notification | PASS | 06 |
| Admin starts verification review | PASS | 07 |
| Admin verifies all three evidence documents | PASS | 08 |
| Admin approves insurer application | PASS | 09 |
| Provider receives approval notification | PASS | 10 |
| Provider onboarding shows approved state | PASS | 11 |
| Admin audit trail records insurer approval and document verification | PASS | 12 |
| Approved insurer creates a draft motor product | PASS | 13 |
| Draft product absent from public marketplace | PASS | 14 |
| Submitted product remains absent from public marketplace | PASS | 15 |
| Admin moves submitted product into review | PASS | 16 |
| Admin approves product | PASS | 17 |
| Admin publishes product | PASS | 18 |
| Published product visible in public marketplace | PASS | 19 |
| Published product visible in Motor category | PASS | 20 |
| Verified insurer detail page shows insurer and product | PASS | 21 |
| Product detail shows pricing, benefits, exclusions, eligibility and live motor state | PASS | 22 |
| Existing customer requests live quotations and sees the new insurer/product | PASS | 23 |
| Customer selects the new insurer offer and starts an application | PASS | 24 |
| Customer submits the application | PASS | 25 |
| Customer blocked from admin verification route | PASS | 26 |
| Admin dashboard renders after acceptance actions | PASS | 27 |

## Security and data-integrity checks

- Anonymous `/api/v1/products/` returns `401`.
- Public `/api/v1/public/products/` remains accessible.
- Customer `/api/v1/admin/dashboard/` returns `403`.
- Customer product creation returns `403` with a valid product payload.
- Provider `/api/v1/admin/dashboard/` returns `403`.
- Another customer cannot access the created quotation request (`404`).
- Customer frontend route `/admin/verification` redirects to `/app`.
- No browser console errors, page errors or HTTP 5xx responses were observed during the acceptance journey.

## Defects found and fixed

1. **Provider product editor omitted product eligibility**
   - `frontend/src/pages/provider/Products.jsx`
   - Added `eligibility` to create/edit state and a matching textarea.
   - Verified eligibility renders on the public product detail page.

2. **Admin insurer-application notification linked to a non-existent route**
   - `backend/apps/insurance/lifecycle.py`
   - Changed the link from `/admin/insurers` to `/admin/verification`.

No backend authorization, lifecycle, publication or quotation failure was observed in the accepted workflow. Test-only selector/race adjustments were made in `frontend/e2e/acceptance.spec.js`.

## Verification commands

| Command | Result |
|---|---|
| `python manage.py test apps` | 202 passed |
| `npm test -- --run` | 26 passed across 9 files |
| `npm run lint` | Passed |
| `npm run build` | Passed; existing chunk-size warning only |
| `python manage.py makemigrations --check --dry-run` | No changes detected |
| `npm run prepare:e2e && npx playwright test --config=e2e/playwright.config.js` | 22 passed |

The acceptance test itself passed in 29.6 seconds; the full E2E suite completed in 6.1 minutes.

## Not exercised / known limitations

- Admin verification UI currently exposes Start review and Approve; request-information, reject, suspend, expire and similar application transitions were not exercised through the UI.
- Insurer document rejection was not exercised; all three required documents were verified.
- Product rejection, information request, suspension and expiry were not exercised.
- Deal creation, submission, approval & publication were not part of this browser journey.
- Non-motor products remain discovery-only; transactional quotation/payment/policy/claims remain Motor-only.
- Live M-Pesa Daraja and Flutterwave verification still require credentials.
- SMS delivery still requires an approved adapter, sender ID and credentials.
- S3-compatible private storage still requires approval and file-migration review.
- `CREDENTIAL_ENCRYPTION_KEY` remains unset or placeholder-backed.
- No dedicated public-view, enquiry or conversion event analytics store was confirmed; analytics evidence is business aggregates plus audit logs.
- Django emitted `UnorderedObjectListWarning` for paginated Insurer/Organization admin lists. This did not affect acceptance results but pagination ordering should be made explicit.

## Artifacts

- `acceptance-artifacts/insurer-marketplace/01-public-landing.png` through `27-admin-dashboard.png`
- Failure traces/screenshots are not part of the final passing run.
