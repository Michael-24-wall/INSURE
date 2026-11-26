from unittest import mock

from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.common.tests_utils import auth_client, make_user
from apps.integrations.kra_auth import KraUnavailable
from apps.integrations.models import KraPinVerification

PIN_URL = "https://sbx.kra.go.ke/checker/v1/pinbypin"
PIN_BY_ID_URL = "https://sbx.kra.go.ke/checker/v1/pin"
TOKEN_URL = "https://sbx.kra.go.ke/v1/token/generate?grant_type=client_credentials"
MOCK_PIN = "P123456789Z"
MOCK_NAME = "Mock KRA Taxpayer"


def documented_pin_payload():
    return {
        "ResponseCode": "23000",
        "Status": "OK",
        "Message": "Valid PIN",
        "PINDATA": {
            "Name": MOCK_NAME,
            "TypeOfTaxpayer": "Individual",
            "StatusOfPIN": "Active",
        },
    }


def documented_by_id_payload():
    return {
        "taxpayerPin": MOCK_PIN,
        "taxpayerName": MOCK_NAME,
        "TaxpayerType": "COMP",
        "requestId": "MOCK-REQ-1",
    }


@override_settings(
    GAVACONNECT_ENVIRONMENT="sandbox",
    GAVACONNECT_CONSUMER_KEY="unit-consumer-key",
    GAVACONNECT_CONSUMER_SECRET="unit-consumer-secret",
    GAVACONNECT_TOKEN_URL=TOKEN_URL,
    GAVACONNECT_PIN_CHECKER_URL=PIN_URL,
    GAVACONNECT_PIN_BY_ID_URL=PIN_BY_ID_URL,
    GAVACONNECT_TIMEOUT_SECONDS=1,
    GAVACONNECT_MAX_RETRIES=0,
    GAVACONNECT_TOKEN_EXPIRY_BUFFER_SECONDS=60,
    GAVACONNECT_TOKEN_LOCK_TIMEOUT_SECONDS=10,
    GAVACONNECT_VERIFY_LOCK_TIMEOUT_SECONDS=30,
)
class KraRegistrationVerificationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.counter = 0

    def register(self, **extra):
        self.counter += 1
        payload = {
            "email": f"kra.reg.{self.counter}@example.com",
            "password": "Test@12345",
            "first_name": "KRA",
            "last_name": "Tester",
        }
        payload.update(extra)
        return self.client.post(reverse("register-customer"), payload, format="json")

    def test_registration_without_kra_fields_succeeds_unverified_without_provider_call(self):
        with mock.patch("apps.integrations.kra_pin.KraApiClient.request") as pin_request:
            with mock.patch("apps.integrations.kra_pin_by_id.KraApiClient.request") as id_request:
                response = self.register()
        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.data["kra_verified"])
        self.assertNotIn("kra_name", response.data)
        self.assertNotIn("kra_pin", response.data)
        pin_request.assert_not_called()
        id_request.assert_not_called()
        record = KraPinVerification.objects.get(user__email="kra.reg.1@example.com")
        self.assertFalse(record.verified)
        self.assertEqual(record.status, KraPinVerification.Status.UNVERIFIED)
        self.assertEqual(record.reason, "not_requested")
        self.assertIsNone(record.verified_at)

    def test_registration_with_valid_pin_returns_verified_name_and_pin(self):
        with mock.patch(
            "apps.integrations.kra_pin.KraApiClient.request",
            return_value=documented_pin_payload(),
        ) as request:
            with mock.patch("apps.integrations.services.KraPinByIdService.lookup_result") as id_lookup:
                response = self.register(
                    kra_pin=MOCK_PIN,
                    national_id="IGNORED-ID",
                    taxpayer_type="Business",
                )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["kra_verified"])
        self.assertEqual(response.data["kra_name"], MOCK_NAME)
        self.assertEqual(response.data["kra_pin"], MOCK_PIN)
        self.assertEqual(request.call_args.kwargs["payload"], {"KRAPIN": MOCK_PIN})
        id_lookup.assert_not_called()
        self.assertNotIn("IGNORED-ID", response.content.decode())
        record = KraPinVerification.objects.get(user__email="kra.reg.1@example.com")
        self.assertTrue(record.verified)
        self.assertEqual(record.status, KraPinVerification.Status.VERIFIED)
        self.assertEqual(record.kra_pin, MOCK_PIN)
        self.assertEqual(record.name, MOCK_NAME)
        self.assertEqual(record.source, "pin")
        self.assertEqual(record.raw_shape, "documented")
        self.assertIsNotNone(record.verified_at)
        self.assertNotIn(MOCK_PIN, record.pin_fingerprint)

    def test_registration_with_by_id_fields_uses_pin_by_id_source(self):
        with mock.patch(
            "apps.integrations.kra_pin_by_id.KraApiClient.request",
            return_value=documented_by_id_payload(),
        ) as request:
            response = self.register(national_id="MOCK-ID-123", taxpayer_type="Business")
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["kra_verified"])
        self.assertEqual(response.data["kra_name"], MOCK_NAME)
        self.assertEqual(response.data["kra_pin"], MOCK_PIN)
        self.assertEqual(request.call_args.kwargs["payload"], {"TaxpayerType": "COMP", "TaxpayerID": "MOCK-ID-123"})
        record = KraPinVerification.objects.get(user__email="kra.reg.1@example.com")
        self.assertEqual(record.source, "by_id")
        self.assertTrue(record.verified)
        self.assertNotIn("MOCK-ID-123", record.pin_fingerprint)
        self.assertNotIn("MOCK-ID-123", response.content.decode())

    def test_registration_with_invalid_pin_response_remains_successful_and_unverified(self):
        payload = {
            "RequestId": "MOCK-REQ-ERR",
            "ErrorCode": "19005",
            "ErrorMessage": "Invalid PIN",
        }
        with mock.patch(
            "apps.integrations.kra_pin.KraApiClient.request",
            return_value=payload,
        ):
            response = self.register(kra_pin=MOCK_PIN)
        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.data["kra_verified"])
        self.assertNotIn("kra_name", response.data)
        self.assertNotIn("kra_pin", response.data)
        record = KraPinVerification.objects.get(user__email="kra.reg.1@example.com")
        self.assertFalse(record.verified)
        self.assertEqual(record.status, KraPinVerification.Status.INVALID)
        self.assertEqual(record.reason, "invalid_pin")
        self.assertEqual(record.raw_shape, "flat_error")

    def test_registration_when_kra_provider_unavailable_remains_successful(self):
        with mock.patch(
            "apps.integrations.kra_pin.KraApiClient.request",
            side_effect=KraUnavailable("KRA service is temporarily unavailable."),
        ):
            response = self.register(kra_pin=MOCK_PIN)
        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.data["kra_verified"])
        record = KraPinVerification.objects.get(user__email="kra.reg.1@example.com")
        self.assertFalse(record.verified)
        self.assertEqual(record.status, KraPinVerification.Status.UNAVAILABLE)
        self.assertEqual(record.reason, "provider_unavailable")
        self.assertEqual(record.raw_shape, "fault")

    def test_existing_user_verify_endpoint_requires_authentication(self):
        response = APIClient().post(
            reverse("kra-verify-identity"),
            {"kra_pin": MOCK_PIN},
            format="json",
        )
        self.assertEqual(response.status_code, 401)

    def test_existing_user_verify_endpoint_returns_verification_result(self):
        user = make_user(email="kra.existing@example.com")
        with mock.patch(
            "apps.integrations.kra_pin.KraApiClient.request",
            return_value=documented_pin_payload(),
        ):
            response = auth_client(user).post(
                reverse("kra-verify-identity"),
                {"kra_pin": MOCK_PIN},
                format="json",
            )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["kra_verified"])
        self.assertEqual(response.data["kra_name"], MOCK_NAME)
        self.assertEqual(response.data["kra_pin"], MOCK_PIN)
        record = KraPinVerification.objects.get(user=user)
        self.assertEqual(record.purpose, "post_registration")
        self.assertTrue(record.verified)

    def test_registration_response_never_contains_credentials_or_raw_kra_response(self):
        with mock.patch(
            "apps.integrations.kra_pin.KraApiClient.request",
            return_value=documented_pin_payload(),
        ):
            response = self.register(kra_pin=MOCK_PIN)
        content = response.content.decode()
        self.assertNotIn(settings.GAVACONNECT_CONSUMER_KEY, content)
        self.assertNotIn(settings.GAVACONNECT_CONSUMER_SECRET, content)
        self.assertNotIn("access_token", content)
        self.assertNotIn("ResponseCode", content)
        self.assertNotIn("PINDATA", content)
        self.assertEqual(
            set(response.data) & {"kra_verified", "kra_name", "kra_pin"},
            {"kra_verified", "kra_name", "kra_pin"},
        )
