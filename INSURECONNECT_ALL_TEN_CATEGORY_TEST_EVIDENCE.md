# INSURECONNECT ALL-TEN-CATEGORY TEST EVIDENCE

## Status

`FINAL LOCAL EVIDENCE — 2026-11-24`

## Environment

- Repository root: `C:\Users\Michael\Desktop\INSURE`
- Base HEAD: `b146e14c45b3c746cf8b4ad90cf61212a0a3aa23`
- Backend Python: `C:\Users\Michael\Desktop\INSURE\backend\.venv\Scripts\python.exe`
- Isolated E2E copy: `C:/Users/Michael/AppData/Local/Temp/opencode/phase7_e2e_copy`
- E2E frontend URL: `http://127.0.0.1:5174`
- E2E backend URL: `http://127.0.0.1:8001`
- E2E backend health: `/health/`
- E2E DB: `backend/e2e.sqlite3`
- E2E media: `backend/e2e-media`
- No secrets, DB files, tokens, keys, test-results, or acceptance artifacts are included in the reports.

## Final backend regression

Command:

```powershell
& "C:\Users\Michael\Desktop\INSURE\backend\.venv\Scripts\python.exe" manage.py test -v 2
```

Result:

```text
Ran 460 tests in 1169.431s
OK
Destroying test database for alias 'default' ('file:memorydb_default?mode=memory&cache=shared')...
System check identified no issues (0 silenced).
```

Evidence:

- Console output: `C:\Users\Michael\.local\share\opencode\tool-output\tool_20f1148a4001qNEqK5rcCJ1FLD`
- Tee log: `C:\Users\Michael\AppData\Local\Temp\opencode\final_backend_test_verbose2.log`

Notes:

- This successful verbose run supersedes earlier full-suite command timeouts observed on 2026-11-24.
- Earlier timeout artifacts are retained as investigation evidence only:
  - `C:\Users\Michael\AppData\Local\Temp\opencode\final_backend_test.log`
  - `C:\Users\Michael\AppData\Local\Temp\opencode\final_backend_test_verbose.log`
  - `C:\Users\Michael\AppData\Local\Temp\opencode\final_backend_test_isolated.log`
  - `C:\Users\Michael\AppData\Local\Temp\opencode\final_backend_test_stacks.log`

## Backend focused evidence

| Command / suite | Result |
|---|---|
| `manage.py test apps.common.tests_category_workflows apps.policy_issuance.tests_renewal -v 1` | 27 tests OK |
| `manage.py test apps.policy_issuance.tests_category_journey -v 2` | 10 tests PASS in 78.654s |
| `manage.py test apps.policy_issuance.tests_renewal.MultilineRenewalReminderTests -v 2` | OK |
| `manage.py test apps.policy_issuance -v 1` | 38 tests in 164.123s, OK |
| `manage.py test apps.business_network -v 2` | 25 tests in 163.711s, OK |
| `manage.py test apps.accounts.tests_email_otp_security -v 1` | 16 tests OK in 28.776s |

Business-network evidence: `C:\Users\Michael\AppData\Local\Temp\opencode\business_network_verbose.log`.

## Database/model checks

| Check | Result |
|---|---|
| `manage.py makemigrations --check --dry-run` | `No changes detected` |
| `manage.py check` | `System check identified no issues (0 silenced).` |

New migrations are additive only:

- `backend/apps/accounts/migrations/0007_emailverificationtoken_otp.py`
- `backend/apps/accounts/migrations/0008_emailverificationtoken_otp_timestamps.py`
- `backend/apps/product_catalog/migrations/0004_motor_windshield_claim_type.py`
- plus prior additive migrations from earlier acceptance cycles.

## Frontend evidence

Commands run from `C:\Users\Michael\Desktop\INSURE\frontend`:

```powershell
npm run lint
npx vitest run --maxWorkers=1
npx vite build --outDir "C:/Users/Michael/AppData/Local/Temp/opencode/final_frontend_build"
```

Results:

| Check | Result |
|---|---|
| ESLint | Pass — `eslint src --ext .js,.jsx` |
| Vitest | `Test Files 39 passed (39)` / `Tests 93 passed (93)` |
| Vite build | `✓ 2991 modules transformed` / `✓ built in 11.48s` |

Evidence logs:

- `C:\Users\Michael\AppData\Local\Temp\opencode\final_frontend_lint.log`
- `C:\Users\Michael\AppData\Local\Temp\opencode\final_frontend_vitest.log`
- `C:\Users\Michael\AppData\Local\Temp\opencode\final_frontend_build.log`

Non-blocking warnings observed:

- Vite/esbuild-to-oxc deprecation warnings.
- `--localstorage-file` warnings in the Vitest environment.
- Output directory outside project root is not emptied.
- Chunks larger than 500 kB.

No frontend errors were reported.

## Browser E2E evidence

Command context:

- `npm run test:e2e` from the isolated E2E copy.
- `CI=1`, 1 worker, Chrome channel.
- Backend and frontend launched from isolated DB/media paths.

Result:

```text
62 passed (9.7m)
```

Evidence:

- `C:\Users\Michael\.local\share\opencode\tool-output\tool_208fed73b001IsigKlLYN1mCuR`

Coverage:

- All ten public category discovery pages.
- Query parameter normalization.
- Full Motor transaction journey.
- Multiline policy, claim, renewal, finance, notification, and role/dashboard E2E specs included in the 19-spec / 62-test suite.

Limitations:

- Full browser transaction E2E is not present for every category.
- Landing page, catalog home, and product-detail routes are covered at discovery/selector level in the category specs, not as full transactions for every category.

## Test-to-category mapping

| Stable code | Backend coverage | Frontend coverage | Browser E2E coverage |
|---|---|---|---|
| `motor` | All-category catalog, quotation, underwriting, applications, claims, payments, policy issuance, renewal, journey tests | Category pages, claims, policies, renewals, payments, dashboards | Full transaction plus discovery |
| `health_medical` | Same all-category suites plus sensitive renewal consent | Category pages, dashboards, renewals | Discovery plus sensitive-data-aware specs |
| `life` | Same all-category suites | Category pages, dashboards, renewals | Discovery |
| `business_commercial` | Same all-category suites | Category pages, dashboards, renewals | Discovery |
| `property_home` | Same all-category suites | Category pages, dashboards, renewals | Discovery |
| `travel` | Same all-category suites plus sensitive renewal consent and `new_trip` mode | Category pages, dashboards, renewals | Discovery |
| `marine_cargo` | Same all-category suites plus `repeat_shipment` mode | Category pages, dashboards, renewals | Discovery |
| `agriculture` | Same all-category suites plus `seasonal` mode | Category pages, dashboards, renewals | Discovery |
| `personal_accident` | Same all-category suites | Category pages, dashboards, renewals | Discovery |
| `liability` | Same all-category suites | Category pages, dashboards, renewals | Discovery |

All ten are additionally covered by `apps.policy_issuance.tests_category_journey.AllCategoryEndToEndJourneyTests.test_<stable_code>_full_journey`.

## Final evidence verdict

`LOCAL AUTOMATED EVIDENCE COMPLETE — PRODUCTION READINESS NOT CLAIMED.`
