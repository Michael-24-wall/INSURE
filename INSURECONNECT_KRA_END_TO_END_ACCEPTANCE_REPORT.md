# INSURECONNECT — KRA PIN Verification End-to-End Acceptance Report

Date: 2026-11-26  
Branch: `feature/payments-orchestration`  
Scope: KRA PIN verification workflow only. No production KRA requests were made.

## 1. Files inspected and changed

### Inspected
- `backend/apps/integrations/views.py`
- `backend/apps/integrations/serializers.py`
- `backend/apps/integrations/urls.py`
- `backend/apps/integrations/models.py`
- `backend/apps/integrations/kra_auth.py`
- `backend/apps/integrations/kra_pin.py`
- `backend/apps/integrations/kra_pin_by_id.py`
- `backend/apps/integrations/tests_kra_auth.py`
- `backend/apps/integrations/tests_kra_pin.py`
- `backend/apps/integrations/tests_kra_pin_by_id.py`
- `backend/apps/audit/services.py`
- `backend/apps/common/permissions.py`
- `backend/apps/common/tests_utils.py`
- `backend/apps/accounts/kra_gavaconnect.py`
- `backend/config/settings.py`
- `frontend/src/pages/Profile.jsx`
- `frontend/src/pages/Profile.kra.test.jsx`
- `frontend/src/pages/Profile.kra.byid.test.jsx`
- `frontend/package.json`
- `C:\Users\Michael\Desktop\insure_evidence\kra_sandbox_20261126_170100.txt`
- `INSURECONNECT_KRA_SANDBOX_RESPONSE_DIAGNOSTIC.md`

### Changed
- `backend/apps/integrations/views.py`: added a pre-transmission audit event `kra.pin_check_consented` recording purpose, `consent=True`, and salted PIN fingerprint before `KraPinService.verify()` is called. No raw PIN, name, token, or secret is logged.
- New report: `INSURECONNECT_KRA_END_TO_END_ACCEPTANCE_REPORT.md`.

### Not changed
- `kra_pin.py`: unchanged.
- `kra_auth.py`: unchanged.
- Payment orchestration, finance/accounting, unrelated apps: unchanged.
- Models, migrations, database records, fixtures: unchanged.
- No commit, push, deploy, or database reset.

## 2. Existing workflow

1. Frontend `Profile.jsx` collects the KRA PIN in a password input, purpose, and explicit consent checkbox. The Verify button is disabled until consent is checked and the PIN length is 11.
2. Frontend posts only to the backend endpoint `/integrations/kra/verify-pin/`; it does not call KRA directly.
3. `KraPinVerifyView` requires `IsAuthenticated` and `IsCustomer`; `KraThrottle` applies the configured `kra` rate limit (`5/minute` by default).
4. `KraPinVerifySerializer` validates PIN format, allowed purpose, and `consent=True` before any KRA call.
5. The view creates a salted PIN fingerprint and a per-user duplicate-verification lock.
6. Consent is now audited before KRA transmission.
7. `KraPinService.verify()` validates the sandbox URL/path, POSTs `{"KRAPIN": value}` to `https://sbx.kra.go.ke/checker/v1/pinbypin` with a cached Bearer token, and normalizes only documented response shapes.
8. Success/error results are normalized, a `KraPinVerification` record is created, and an audit event is written.
9. The API returns status, response code, message, PIN status, taxpayer type, taxpayer name, transaction ID, and verification ID. Raw KRA PIN is not returned.
10. KRA PIN verification is separate from KYC submission; no customer identity/profile data is overwritten by this workflow.

## 3. API and security findings

- Authentication/authorization: PASS. Customer-only verification endpoint; admin-only test-auth endpoint; provider users and unauthenticated users are rejected.
- Consent: PASS after change. Backend rejects `consent=False`; frontend disables submission without consent; consent is now audited before transmission.
- Backend-only submission: PASS. Frontend has no direct KRA URL or credentials.
- Token reuse: PASS. Existing auth tests confirm one fetch with cache reuse, expiry refresh, forced refresh, and concurrency lock.
- Documented response accepted: PASS. Valid `23000` / `OK` / `Active` response normalizes to `status=verified`.
- `StatusOfPIN`: PASS. Suspended, cancelled, and stopped statuses normalize to their own statuses, never `verified`.
- Invalid PIN: PASS. `19005` / `NOK` / Invalid PIN normalizes to `invalid`.
- Unexpected structures: PASS. Unknown/HTML/malformed/non-dict responses fail closed with `KraInvalidResponse`; endpoint returns 502, not `verified`.
- Timeouts/service failures: PASS. `KraUnavailable` returns 504 and records `unavailable`, never `verified`.
- Rate limiting: PASS. Configured `kra` scope is `5/minute`. Test runner disables throttles via `settings.py:21-28`; separately validated with `THROTTLE_KRA=2/minute`, producing `200, 200, 429`.
- Tenant isolation: PASS. Verification records are keyed to the authenticated user; no read/update API exists for verification records. Cross-customer GET/PATCH/DELETE returns 405. Admin readonly registration does not expose an API write path.
- Privacy: PASS. Raw PIN and KRA taxpayer name are not stored in `KraPinVerification`; raw PIN is not returned in API responses or audit changes; taxpayer name is returned only to the authenticated customer who submitted the PIN and consented.
- Audit consistency: PASS. Verification record and audit event use normalized status and response code. Consent audit is separate and pre-transmission.
- Identity semantics: PASS. A successful check verifies the KRA PIN data only; it does not establish account ownership, approve KYC, or overwrite customer identity data.

## 4. Test cases and exact results

### Focused KRA tests
Command:
```text
python manage.py test apps.integrations.tests_kra_auth apps.integrations.tests_kra_pin apps.integrations.tests_kra_pin_by_id --verbosity 1
```
Result:
```text
Ran 40 tests in 9.071s
OK
System check identified no issues (0 silenced).
```

### Additional acceptance checks
Executed from an external temporary test module (not added to the repository) against an in-memory test database. All calls used mocked KRA service responses; no real customer PINs and no external KRA calls.

Command:
```text
$env:THROTTLE_KRA = '2/minute'
$env:PYTHONPATH = 'C:\Users\Michael\AppData\Local\Temp\opencode'
python manage.py test kra_acceptance_checks --verbosity 1
```

Result:
```text
Ran 5 tests in 2.134s
OK
System check identified no issues (0 silenced).
```

Cases:
1. Consent audit exists before the mocked KRA call: PASS.
2. Repeat requests return `200, 200, 429`: PASS.
3. Another customer receives 405 for GET/PATCH/DELETE and owns no verification record: PASS.
4. `KraUnavailable` returns 504 and creates `unavailable`, not `verified`: PASS.
5. Raw PIN absent from API response and audit; taxpayer name absent from audit; verification model has no taxpayer name field: PASS.

### Backend regression tests
Command:
```text
python manage.py test apps.integrations apps.accounts apps.common.test_accounts --verbosity 1
```
Result:
```text
Ran 92 tests in 90.165s
OK
System check identified no issues (0 silenced).
```
Covered registration, login, profile/KYC, email/OTP/2FA security, and integration workflows.

### Frontend tests
Command:
```text
npm test
```
Result:
```text
Test Files  41 passed (41)
Tests       95 passed (95)
```
Included `Profile.kra.test.jsx` and `Profile.kra.byid.test.jsx`.

Frontend lint:
```text
npm run lint
```
Result: exit code 0, no lint errors.

### Django system check
Command:
```text
python manage.py check
```
Result:
```text
System check identified no issues (0 silenced).
```

### External configuration
Presence-only check: `GAVACONNECT_ENVIRONMENT`, `GAVACONNECT_CONSUMER_KEY`, `GAVACONNECT_CONSUMER_SECRET`, `GAVACONNECT_TOKEN_URL`, `GAVACONNECT_PIN_CHECKER_URL` all PRESENT. Values were not printed.

## 5. Blockers

None for sandbox acceptance.

Notes:
- The repository test runner intentionally raises throttle limits to `100000/minute`; rate limiting was therefore verified separately with `THROTTLE_KRA=2/minute`.
- The five additional acceptance checks were executed from a temporary external module and are not part of the repository. Promoting them into permanent tests is recommended but not a sandbox-acceptance blocker.
- Production readiness is not asserted. Production credentials, KRA approval, and production endpoint authorization are out of scope.

## 6. Sandbox acceptance decision

READY FOR SANDBOX ACCEPTANCE on `feature/payments-orchestration`.

The KRA PIN verification workflow preserves authentication, authorization, consent, privacy, rate limiting, tenant isolation, fail-closed validation, and separation from identity/KYC approval. Do not treat a successful KRA PIN check as proof that the account user is the PIN owner. No production deployment or commit was performed.
