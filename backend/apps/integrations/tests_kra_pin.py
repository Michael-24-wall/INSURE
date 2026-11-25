from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.common.tests_utils import auth_client, make_user
from apps.integrations.kra_auth import KraApiClient, KraAuthenticationError, KraInvalidResponse, KraUnavailable
from apps.integrations.kra_pin import (
    KraPinFormatError,
    KraPinService,
)
from apps.integrations.models import KraPinVerification

SAMPLE_PINS = ["A744610021G", "A521040203F", "P318295670X"]
PIN_URL = "https://sbx.kra.go.ke/checker/v1/pinbypin"
TOKEN_URL = "https://sbx.kra.go.ke/v1/token/generate?grant_type=client_credentials"


def pin_payload(pin_status="Active", response_code="23000", status="OK", message="Valid PIN"):
    return {
        "ResponseCode": response_code,
        "Message": message,
        "Status": status,
        "PINDATA": {
            "KRAPIN": "P318295670X",
            "TypeOfTaxpayer": "Non Individual",
            "Name": "T. AN 052318TEST NA NA",
            "StatusOfPIN": pin_status,
        },
    }


@override_settings(
    GAVACONNECT_ENVIRONMENT="sandbox",
    GAVACONNECT_CONSUMER_KEY="unit-consumer-key",
    GAVACONNECT_CONSUMER_SECRET="unit-consumer-secret",
    GAVACONNECT_TOKEN_URL=TOKEN_URL,
    GAVACONNECT_PIN_CHECKER_URL=PIN_URL,
    GAVACONNECT_TIMEOUT_SECONDS=1,
    GAVACONNECT_MAX_RETRIES=0,
    GAVACONNECT_TOKEN_EXPIRY_BUFFER_SECONDS=60,
    GAVACONNECT_TOKEN_LOCK_TIMEOUT_SECONDS=10,
    GAVACONNECT_VERIFY_LOCK_TIMEOUT_SECONDS=30,
)
class KraPinServiceTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_valid_active_pin_returns_verified(self):
        with mock.patch("apps.integrations.kra_pin.KraApiClient.request", return_value=pin_payload()) as request:
            result = KraPinService().verify(SAMPLE_PINS[2])
        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["response_code"], "23000")
        self.assertEqual(result["pin_status"], "ACTIVE")
        self.assertEqual(result["taxpayer_name"], "T. AN 052318TEST NA NA")
        self.assertEqual(request.call_args.args[0], "POST")
        self.assertEqual(request.call_args.args[1], PIN_URL)
        self.assertEqual(request.call_args.kwargs["payload"], {"KRAPIN": SAMPLE_PINS[2]})

    def test_invalid_pin_is_reported_without_verified_status(self):
        payload = {"ResponseCode": "19005", "Status": "NOK", "Message": "Invalid PIN"}
        with mock.patch("apps.integrations.kra_pin.KraApiClient.request", return_value=payload):
            result = KraPinService().verify(SAMPLE_PINS[0])
        self.assertEqual(result["status"], "invalid")
        self.assertEqual(result["response_code"], "19005")
        self.assertNotIn("T. AN", result["taxpayer_name"])

    def test_incorrect_pin_format_is_rejected_before_request(self):
        with mock.patch("apps.integrations.kra_pin.KraApiClient.request") as request:
            with self.assertRaises(KraPinFormatError):
                KraPinService().verify("12345678")
        request.assert_not_called()

    def test_inactive_pin_statuses_are_normalized(self):
        for pin_status, expected in (
            ("Suspended", "suspended"),
            ("Cancelled", "cancelled"),
            ("Stopped", "stopped"),
        ):
            with self.subTest(pin_status=pin_status):
                with mock.patch(
                    "apps.integrations.kra_pin.KraApiClient.request",
                    return_value=pin_payload(pin_status=pin_status, status="OK"),
                ):
                    result = KraPinService().verify(SAMPLE_PINS[1])
                self.assertEqual(result["status"], expected)
                self.assertEqual(result["pin_status"], pin_status.upper())

    def test_authentication_error_is_raised(self):
        with mock.patch(
            "apps.integrations.kra_pin.KraApiClient.request",
            side_effect=KraAuthenticationError("KRA authentication failed."),
        ):
            with self.assertRaises(KraAuthenticationError):
                KraPinService().verify(SAMPLE_PINS[2])

    def test_expired_token_is_refreshed_once(self):
        with mock.patch(
            "apps.integrations.kra_auth._request_json",
            side_effect=[KraAuthenticationError("expired"), pin_payload()],
        ):
            with mock.patch(
                "apps.integrations.kra_auth.KraAuthService.get_access_token",
                side_effect=["expired-token", "refreshed-token"],
            ) as get_token:
                data = KraApiClient().request("POST", PIN_URL, payload={"KRAPIN": SAMPLE_PINS[2]})
        self.assertEqual(data["ResponseCode"], "23000")
        self.assertEqual(get_token.call_count, 2)
        self.assertTrue(get_token.call_args.kwargs["force_refresh"])

    def test_network_timeout_is_raised_as_unavailable(self):
        with mock.patch(
            "apps.integrations.kra_pin.KraApiClient.request",
            side_effect=KraUnavailable("KRA service is temporarily unavailable."),
        ):
            with self.assertRaises(KraUnavailable):
                KraPinService().verify(SAMPLE_PINS[2])

    def test_api_unavailable_is_raised(self):
        with mock.patch(
            "apps.integrations.kra_pin.KraApiClient.request",
            side_effect=KraUnavailable("KRA service is temporarily unavailable."),
        ):
            with self.assertRaises(KraUnavailable):
                KraPinService().verify(SAMPLE_PINS[2])

    def test_unexpected_response_structure_is_rejected(self):
        payload = {"ResponseCode": "23000", "Status": "OK", "PINDATA": {}}
        with mock.patch("apps.integrations.kra_pin.KraApiClient.request", return_value=payload):
            with self.assertRaises(KraInvalidResponse):
                KraPinService().verify(SAMPLE_PINS[2])


@override_settings(
    GAVACONNECT_ENVIRONMENT="sandbox",
    GAVACONNECT_CONSUMER_KEY="unit-consumer-key",
    GAVACONNECT_CONSUMER_SECRET="unit-consumer-secret",
    GAVACONNECT_TOKEN_URL=TOKEN_URL,
    GAVACONNECT_PIN_CHECKER_URL=PIN_URL,
)
class KraIntegrationEndpointTests(TestCase):
    def setUp(self):
        cache.clear()
        self.customer = make_user("kra.customer@example.com")
        self.customer_client = auth_client(self.customer)
        self.admin = make_user("kra.admin@example.com", role=User.Role.ADMIN)
        self.admin_client = auth_client(self.admin)

    @staticmethod
    def _verified_result():
        return {
            "status": "verified",
            "response_code": "23000",
            "message": "Valid PIN.",
            "pin_status": "ACTIVE",
            "taxpayer_name": "T. AN 052318TEST NA NA",
            "taxpayer_type": "Non Individual",
            "transaction_id": "",
        }

    def test_customer_can_verify_valid_pin_and_audit_metadata_is_sanitized(self):
        with mock.patch(
            "apps.integrations.views.KraPinService.verify",
            return_value=self._verified_result(),
        ):
            response = self.customer_client.post(
                "/api/v1/integrations/kra/verify-pin/",
                {"kra_pin": SAMPLE_PINS[2], "purpose": "kyc", "consent": True},
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["status"], "verified")
        self.assertEqual(body["taxpayer_name"], "T. AN 052318TEST NA NA")
        record = KraPinVerification.objects.get(pk=body["verification_id"])
        self.assertEqual(record.user, self.customer)
        self.assertEqual(record.status, "verified")
        self.assertEqual(record.response_code, "23000")
        audit = AuditLog.objects.filter(action="kra.pin_checked").latest("created_at")
        self.assertNotIn(SAMPLE_PINS[2], str(audit.changes))

    def test_root_endpoint_alias_works(self):
        with mock.patch("apps.integrations.views.KraPinService.verify", return_value=self._verified_result()):
            response = self.customer_client.post(
                "/api/integrations/kra/verify-pin/",
                {"kra_pin": SAMPLE_PINS[0], "purpose": "onboarding", "consent": True},
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 200, response.content)

    def test_provider_admin_cannot_use_customer_verification(self):
        provider = make_user("kra.provider@example.com", role=User.Role.PROVIDER_ADMIN)
        response = auth_client(provider).post(
            "/api/v1/integrations/kra/verify-pin/",
            {"kra_pin": SAMPLE_PINS[2], "purpose": "kyc", "consent": True},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)

    def test_consent_is_required(self):
        response = self.customer_client.post(
            "/api/v1/integrations/kra/verify-pin/",
            {"kra_pin": SAMPLE_PINS[2], "purpose": "kyc", "consent": False},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(KraPinVerification.objects.exists())

    def test_admin_test_auth_returns_no_token(self):
        with mock.patch(
            "apps.integrations.views.KraAuthService.test_authentication",
            return_value={"success": True, "environment": "sandbox", "expires_in": 3599},
        ):
            response = self.admin_client.post("/api/v1/integrations/kra/test-auth/")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["expires_in"], 3599)
        self.assertNotIn("access_token", response.json())
        self.assertNotIn("consumer_secret", response.json())

    def test_customer_cannot_use_admin_test_auth(self):
        response = self.customer_client.post("/api/v1/integrations/kra/test-auth/")
        self.assertEqual(response.status_code, 403)
