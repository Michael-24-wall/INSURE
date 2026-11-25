# INSURECONNECT CATEGORY DEFECTS AND FIXES

## Status

`ALL LOCALLY TESTABLE DEFECTS CLOSED — 2026-11-24`

This document records defects found and fixed during the all-ten-category acceptance cycles. No commit, push, or deployment was performed.

## Defect 1 — Category renewal helpers used raw dictionary access

- **Area**: `backend/apps/common/category_workflows.py`
- **Symptom**: Unsupported or malformed category codes could raise uncontrolled key errors instead of failing closed through the stable-code validator.
- **Root cause**: Renewal helper functions read `CATEGORY_WORKFLOWS[code]` directly.
- **Fix**: `allowed_renewal_modes()` and `default_renewal_mode()` now call `assert_category_code(code)` before indexing.
- **Regression evidence**:
  - `backend/apps/common/tests_category_workflows.py`
  - `manage.py test apps.common.tests_category_workflows apps.policy_issuance.tests_renewal -v 1` → 27 tests OK.
- **Migration required**: No.

## Defect 2 — Motor claim metadata used stale `windscreen` identifier

- **Area**: `backend/apps/common/category_workflows.py`, `INSURE_CATEGORY_SPECIFIC_WORKFLOWS.md`
- **Symptom**: Motor claim type metadata did not use the chosen stable identifier `windshield`.
- **Root cause**: Legacy `windscreen` value remained in `CLAIM_TYPES[MOTOR]` and documentation.
- **Fix**: `CLAIM_TYPES[MOTOR]` now uses `windshield`; documentation updated; additive migration added to keep existing enum metadata consistent.
- **Migration**: `backend/apps/product_catalog/migrations/0004_motor_windshield_claim_type.py`
- **Regression evidence**:
  - Category workflow tests.
  - Full backend 460-test run OK.
- **Manual data operation**: None.

## Defect 3 — Sensitive renewal could be forged by provider-side input

- **Areas**:
  - `backend/apps/policy_issuance/renewal_services.py`
  - `backend/apps/policy_issuance/renewal_serializers.py`
  - `backend/apps/policy_issuance/renewal_views.py`
  - `backend/apps/policy_issuance/tests_renewal.py`
- **Symptom**: Sensitive renewal workflows could be started without customer-supplied sensitive answers/consent, allowing provider-forged consent.
- **Root cause**: Start-renewal input did not consistently require and bind customer consent to the customer actor.
- **Fix**: `start_renewal` now fails closed when sensitive answers or consent are missing, and denies provider-forged consent.
- **Regression evidence**:
  - `MultilineRenewalSensitiveConsentTests`
  - `test_health_renewal_fails_closed_without_customer_sensitive_answers_and_consent`
  - `test_travel_renewal_requires_customer_consent_for_optional_sensitive_data`
  - Full backend 460-test run OK.
- **Security decision**: Sensitive answers and consent remain customer-supplied; no permission or security control was weakened.

## Defect 4 — Email OTP hardening gaps

- **Area**: `backend/apps/accounts/`
- **Findings**: OTP lifecycle needed explicit expiry, attempt limiting, single-use consumption, stale/concurrent verification protection, and timestamp metadata.
- **Fix**:
  - Additive migrations `0007_emailverificationtoken_otp.py` and `0008_emailverificationtoken_otp_timestamps.py`.
  - `OTP_LIFETIME = timedelta(minutes=10)`.
  - `MAX_OTP_ATTEMPTS = 5`.
  - Single-use verification and stale OTP rejection.
  - Production requirement documented: shared Redis via `CACHE_URL`.
- **Regression evidence**:
  - `backend/apps/accounts/tests_email_otp_security.py` → 16 tests OK.
  - Full backend 460-test run OK.
  - Frontend 39 files / 93 tests passed and build succeeded.
- **Limitations**: Live SMTP and PostgreSQL row-lock concurrency were not exercised locally.

## Defect 5 — Prior evidence-audit backend gaps

Previously fixed and retained in the final regression:

- `ClaimCreateSerializer.validate()` now checks `subject.customer_id`, preventing platform admins from submitting claims against another customer's policy.
- Category claim types are validated through `CATEGORY_WORKFLOWS`, not merely stored as metadata.
- `validate_product_configuration()` rejects missing declared required keys.
- `test_broker_cannot_mutate_insurer_product_terms_or_payment_settings` proves tenant isolation for insurer product terms, coverage groups, exclusions, configuration, and payment settings.
- Additive migration `backend/apps/claims/migrations/0004_audit_claim_type_choices.py`.
- Two multiline claims fixtures changed from `"loss"` to `"accident"`.

## Reverted trial change — publication readiness product gate

- A stricter `assert_publication_ready()` product-configuration gate was attempted.
- It produced `FAILED (failures=47)` because legacy publication flows legitimately predate per-product configuration.
- The change was reverted rather than weakening legacy behavior or fabricating product configurations.
- Current documented limitation: publication readiness checks category flags, insurer visibility, and authorization, but does not require a product configuration.

## Harness-only corrections

These were test harness fixes, not application defects:

- Long-running category helpers use DRF in-test authentication to avoid JWT expiry; legacy JWT behavior remains unchanged.
- Stale Motor product-form label updated in E2E acceptance spec.
- Playwright `getByLabel("Make"/"Model")` collision scoped to modal plus regex.
- Invalid `getByHeading` replaced with `getByRole("heading", ...)`.
- Review/info/approval actions include the required additional `Confirm` click.
- Modal submit buttons scoped to `getByRole("dialog")`.

## Full-suite timeout investigation

- Several full-suite runs on 2026-11-24 hit command timeouts while isolated suites passed.
- `apps.policy_issuance` passed 38 tests; `apps.business_network` passed 25 tests; `apps.policy_issuance.tests_renewal.MultilineRenewalReminderTests` passed alone.
- `$env:DATABASE_URL=""` did not change the outcome.
- Final verbose run completed successfully: `Ran 460 tests in 1169.431s` / `OK`.
- No repository code change was made to work around the timeout; it is treated as an environment/harness slowdown, now superseded by the successful final run.

## No changes made

- No security or permission control was weakened to obtain a pass.
- No real customer, payment, policy, insurer production system, or production database was used.
- No commit, push, deployment, or production operation was performed.
