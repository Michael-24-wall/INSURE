# INSURECONNECT — KRA Sandbox Unexpected Response Diagnostic

Timestamp: 2026-11-26T17:06:00+03:00  
Branch: `feature/payments-orchestration`  
Scope: KRA GavaConnect sandbox authentication and PIN Checker by PIN only.

## 1. Actual response structure, safely redacted

### Prior evidence
`C:\Users\Michael\Desktop\insure_evidence\kra_sandbox_20261126_170100.txt` did **not** contain the raw HTTP body. It only recorded that `ResponseCode`, `Status`, `Message`, and `PINDATA` were absent after normalization for PIN `A024132808F`, with HTTP 200 and `KraInvalidResponse: KRA returned an unexpected response structure.`

No conclusion about subscription or parser correctness was drawn from that body-less evidence.

### Controlled diagnostic request
One controlled sandbox request was made with the official sample PIN from KRA documentation (`A744…021G`). The full PIN, consumer key, consumer secret, and access token were not printed.

- Endpoint: `POST https://sbx.kra.go.ke/checker/v1/pinbypin`
- Token fetch count: 1
- PIN HTTP status: `200`
- Content-Type: `application/json`
- Body empty: NO
- Body length: 388 bytes
- JSON: YES
- Top-level type: object
- Top-level keys: `Message`, `PINDATA`, `ResponseCode`, `Status`

Redacted structure:

```json
{
  "Message": "Valid PIN",
  "PINDATA": {
    "KRAPIN": "<redacted:11>",
    "Name": "<redacted:20>",
    "StatusOfPIN": "Active",
    "TypeOfTaxpayer": "Individual"
  },
  "ResponseCode": "23000",
  "Status": "OK"
}
```

This is a documented successful GavaConnect PIN Checker by PIN response shape. No HTML, XML, gateway error page, subscription message, wrapper, or authorization error was returned for the documented sandbox PIN.

## 2. Root cause

Established root cause for the prior failure: `A024132808F` is **not** one of the documented KRA sandbox sample PINs, and the prior evidence did not contain a documented response shape. The service correctly failed closed via `KraInvalidResponse`.

The controlled request proves the failure was **not** caused by:
- Wrong endpoint.
- Wrong Content-Type.
- Wrong request body.
- Missing Bearer authentication.
- Missing GavaConnect subscription or activation.
- A parser that rejects documented responses.

Relevant implementation evidence:
- `backend/apps/integrations/kra_auth.py:15-16` — sandbox host/path.
- `backend/apps/integrations/kra_auth.py:247-249` — `Content-Type: application/json`, `Accept: application/json`, `Authorization: Bearer <token>`.
- `backend/apps/integrations/kra_pin.py:22` — `PIN_CHECK_PATH = "/checker/v1/pinbypin"`.
- `backend/apps/integrations/kra_pin.py:60-64` — `POST` with payload `{"KRAPIN": value}`.
- `backend/apps/integrations/kra_pin.py:71-107` — normalization of documented fields.
- `backend/apps/integrations/kra_pin.py:89` — known invalid PIN handling via `19005` / `NOK` + Invalid PIN.
- `backend/apps/integrations/kra_pin.py:100-103` — known verified response requires `23000`, `OK`, and `StatusOfPIN == ACTIVE`.

## 3. Official documentation comparison

Official GavaConnect documentation reviewed: `https://developer.go.ke/apis/PIN_Validation_by_PIN`

It documents:
- Sandbox token endpoint: `GET sbx.kra.go.ke/v1/token/generate?grant_type=client_credentials`.
- Basic Auth using Consumer Key and Consumer Secret for token generation.
- `Authorization: Bearer <token>` for PIN Checker requests.
- `POST sbx.kra.go.ke/checker/v1/pinbypin`.
- `Content-Type: application/json`.
- Body: `{"KRAPIN": "..."}`.
- Success response with `ResponseCode: 23000`, `Message: Valid PIN`, `Status: OK`, and `PINDATA` containing `KRAPIN`, `TypeOfTaxpayer`, `Name`, `StatusOfPIN`.
- Invalid PIN exception: `19005`, `NOK`, `Invalid PIN`.
- Sample sandbox data: `A744610021G`, `A521040203F`, `P318295670X`.

Comparison result:
- Request body: CORRECT.
- Content-Type: CORRECT.
- Bearer authentication: CORRECT.
- Endpoint: CORRECT.
- Response for documented sample PIN: DOCUMENTED and accepted by existing parser.
- `A024132808F`: not documented as a KRA sandbox sample PIN; its raw response was not retained. Do not classify it as valid.

## 4. KRA authentication and PIN verification status

- KRA authentication: WORKING. Token endpoint returned HTTP 200 and expiry `3599`.
- PIN verification: WORKING for the documented sandbox sample PIN. Existing service would normalize the captured `23000` / `OK` / `Active` response as `verified`.
- PIN verification for `A024132808F`: NOT ESTABLISHED. The prior response was undocumented/unknown and was correctly rejected.
- Production endpoints: NOT USED.

## 5. Subscription or KRA support requirement

- No product subscription or activation failure was observed. The documented PIN Checker call succeeded with the same credentials and token.
- KRA support is **not** required for the documented sandbox flow.
- KRA support/GavaConnect action is required only if `A024132808F` must be treated as an approved sandbox test PIN or if an undocumented response recurs with an official sample PIN. Do not alter the parser for an unconfirmed PIN.

## 6. Changes made

- Application code: NONE.
- Payment orchestration: NONE.
- Unrelated applications: NONE.
- Database records or migrations: NONE.
- Commits/pushes/deploys: NONE.
- New output: this diagnostic report only.

## 7. Test results

Command:

```text
python manage.py test apps.integrations.tests_kra_auth apps.integrations.tests_kra_pin apps.integrations.tests_kra_pin_by_id --verbosity 2
```

Result:

```text
Ran 40 tests in 9.288s
OK
System check identified no issues (0 silenced).
```

Coverage confirmed:
- Authentication and token caching: PASS (`test_successful_authentication_and_token_reuse`, `test_expired_token_is_refreshed`, `test_forced_token_refresh`, `test_concurrent_token_requests_generate_one_token`).
- Missing credentials: PASS (`test_missing_environment_variable_is_handled`).
- Invalid credentials response: PASS (`test_invalid_consumer_key_is_rejected`, `test_invalid_consumer_secret_response_is_rejected`).
- Invalid JSON: PASS (`test_invalid_json_is_handled`).
- Valid PIN response: PASS (`test_valid_active_pin_returns_verified`).
- Invalid PIN response: PASS (`test_invalid_pin_is_reported_without_verified_status`).
- Unexpected response: PASS (`test_unexpected_response_structure_is_rejected`).
- PIN format rejection before external call: PASS.
- Inactive PIN statuses: PASS.
- API unavailable / network timeout: PASS.
- Secret redaction in admin auth response and audit metadata: PASS.

Additional one-off checks without code changes:
- HTML/error-page body rejected as `KraInvalidResponse`: PASS.
- Diagnostic redaction hides tokens, secrets, full PIN values, and taxpayer names: PASS.

## 8. Exact next action

Use only KRA's documented sandbox sample PINs (`A744610021G`, `A521040203F`, or `P318295670X`) for KRA sandbox acceptance tests. Keep `A024132808F` outside acceptance criteria unless KRA confirms it as provisioned sandbox data. Do not change `kra_pin.py`; preserve fail-closed behavior for unknown responses. If an undocumented response recurs with an official sample PIN, retain a redacted body and contact KRA GavaConnect support.
