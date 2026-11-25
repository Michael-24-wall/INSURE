# AutoInsure Connect Email OTP Verification Security Audit

Date: 2026-11-23  
Scope: registration email verification OTP flow, resend flow, verification link compatibility, backend hardening, frontend handling.  
Repository state used: uncommitted working tree; base commit from prior audit `b146e14c45b3c746cf8b4ad90cf61212a0a3aa23`.

## Verdict

OTP subsystem controls are **verified in the isolated test environment**. Functional regression coverage passes. Production security acceptance is **not granted**: staging/production deployment remains blocked by the external environment and platform gaps already documented in `INSURECONNECT_FINAL_ALL_TEN_CATEGORY_EVIDENCE_AUDIT.md` and `INSURECONNECT_REMAINING_BLOCKERS.md`.

No commit, push, or deployment was performed.

## Implemented controls

| # | Control | Implementation evidence | Result |
|---|---|---|---|
| 1 | Cryptographically random 6-digit OTP | `backend/apps/notifications/tasks.py` uses `secrets.randbelow(900000) + 100000`; test `test_otp_generation_uses_secure_random_range_and_hash` | Pass |
| 2 | OTP stored hashed only | `EmailVerificationToken.set_otp()` uses Django `make_password()`; no plaintext OTP column; test asserts stored hash differs from raw code | Pass |
| 3 | Safe comparison | `EmailVerificationToken.check_otp()` uses Django `check_password()` | Pass |
| 4 | 10-minute OTP expiry | Added `otp_sent_at` and `otp_expires_at`; `OTP_LIFETIME = timedelta(minutes=10)`; `is_otp_valid()` enforces expiry; tests cover expired code | Pass |
| 5 | 3-day token link preserved | Existing `expires_at` link lifetime and `/verify-email?token=...` URL unchanged; test `test_expired_otp_is_rejected_but_token_link_still_works` | Pass |
| 6 | One-time consumption | `consume_for_verification()` performs conditional `UPDATE ... WHERE used_at IS NULL`, then clears `otp_hash` and `otp_expires_at`; reuse test passes | Pass |
| 7 | Attempt counting and lockout | `otp_attempts` incremented with `F()` update; invalid code invalidated at `MAX_OTP_ATTEMPTS = 5`; test `test_five_incorrect_attempts_invalidate_otp` | Pass |
| 8 | Resend invalidates old OTP | `set_otp()` replaces hash and timestamps; test `test_resend_invalidates_old_code_and_accepts_new_code` | Pass |
| 9 | Resend cooldown | 60-second cache lock plus DB `otp_sent_at` cooldown in `ResendVerificationOtpView`; test `test_resend_cooldown_prevents_second_email` | Pass |
| 10 | Resend rate limit | 5 resend requests per 1-hour window per IP and email; test `test_resend_rate_limit_is_enforced_without_account_disclosure` | Pass |
| 11 | Verification rate limit | 20 verification requests per 1-hour window per IP and email, plus `AuthThrottle`; test `test_verification_rate_limit_is_enforced_without_account_disclosure` | Pass |
| 12 | Concurrency resistance | `select_for_update()` on non-SQLite DBs; conditional update prevents stale-read reuse; deterministic stale-read test `test_stale_concurrent_verification_cannot_reuse_one_otp` | Pass with limitation |
| 13 | No OTP disclosure | API accepts OTP only as input; responses use generic detail strings; debug UI exposes only the existing debug token, never the OTP; test `test_otp_is_not_exposed_in_api_responses` | Pass |
| 14 | Email delivery failure handling | `send_mail()` wrapped in `try/except`; failure logged with user ID only; OTP stored only after send succeeds; test `test_email_delivery_failure_does_not_store_otp_or_log_it` | Pass |
| 15 | Non-console email in non-debug | `backend/config/settings.py` raises `ImproperlyConfigured` when `DEBUG=False` and console email backend is configured | Pass |
| 16 | Generic resend/auth errors | Unknown email, already-verified email, exhausted token, and cooldown responses return the same generic resend message; unauthorized verification attempts return generic messages | Pass |
| 17 | Frontend handling | OTP input numeric/6-digit, 10-minute notice, resend/cooldown, clears old code, invalid/expired/used/replaced hint, token fallback preserved; frontend tests added | Pass |

Additional behavior verified: successful verification only sets `email_verified=True` for still-unverified users, so late verification of an old token cannot unverify an existing account.

## Verification evidence

Backend:

- `python manage.py check` → `System check identified no issues (0 silenced).`
- `python manage.py makemigrations --check --dry-run` → `No changes detected`
- `$env:DATABASE_URL="sqlite:///otp_security_audit.sqlite3"; python manage.py test apps.accounts.tests_email_otp_security --noinput` → `Ran 16 tests in 28.776s` / `OK`
- `$env:DATABASE_URL="sqlite:///otp_full_backend.sqlite3"; python manage.py test --noinput` → `Ran 442 tests in 1234.494s` / `OK`
- `python manage.py sqlmigrate accounts 0007` → additive OTP hash/attempt columns; table rebuild preserves all existing columns and data.
- `python manage.py sqlmigrate accounts 0008` → two `ALTER TABLE ... ADD COLUMN` statements for `otp_sent_at` and `otp_expires_at`.

Frontend:

- `npm run lint` → passed.
- `npx vitest run --maxWorkers=1` → `Test Files 39 passed (39)` / `Tests 93 passed (93)`.
- `npx vite build --outDir "C:/Users/Michael/AppData/Local/Temp/opencode/otp_security_frontend_build"` → `2991 modules transformed`, build succeeded. Warnings only: Vite plugin deprecation/localStorage warning, external `outDir`, and pre-existing large chunk sizes.

## Changed files

- `backend/apps/accounts/models.py`
- `backend/apps/accounts/serializers.py`
- `backend/apps/accounts/views.py`
- `backend/apps/accounts/urls.py`
- `backend/apps/accounts/tests.py`
- `backend/apps/accounts/tests_email_otp_security.py`
- `backend/apps/accounts/migrations/0007_emailverificationtoken_otp.py`
- `backend/apps/accounts/migrations/0008_emailverificationtoken_otp_timestamps.py`
- `backend/apps/notifications/tasks.py`
- `backend/config/settings.py`
- `frontend/src/pages/public/Register.jsx`
- `frontend/src/pages/public/VerifyEmail.jsx`
- `frontend/src/pages/public/Register.test.jsx`
- `frontend/src/pages/public/VerifyEmail.test.jsx`

## Limitations

- Rate limits and resend cooldown use Django cache. Production must have `CACHE_URL` configured for shared Redis; local-memory cache is per-process and not sufficient across multiple app workers.
- True multi-threaded SQLite concurrency testing failed with `database table is locked`. The concurrency test was replaced with a deterministic stale-read simulation of the same race. The production path uses `select_for_update()` on non-SQLite databases plus the conditional update; PostgreSQL row-lock concurrency was not exercised in this environment.
- No live SMTP provider was used. Email content and failure handling were verified with Django test mail and mocks.
- End-to-end browser tests were not rerun during this OTP hardening cycle. Prior ten-category E2E results remain documented separately.
- Console email backend is blocked only when `DEBUG=False`; local development may still print emails, which is intentional for development only.
- Temporary SQLite files created for verification are not part of the intended change set and were not staged.

## Authorization

- OTP hardening may be retained in the working tree.
- Do not deploy or mark the platform production-secure until the documented staging/production, shared-cache, SMTP, backup/rollback, monitoring, legal/licensing, and payment-integration blockers are resolved.
