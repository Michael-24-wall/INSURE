from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.common.tests_utils import auth_client, make_user
from apps.integrations.kra_auth import KraAuthenticationError, KraInvalidResponse, KraNotConfigured, KraUnavailable
from apps.integrations.kra_pin_by_id import KraByIdFormatError, KraPinByIdService
from apps.integrations.models import KraPinByIdLookup

BY_ID_URL = "https://sbx.kra.go.ke/checker/v1/pin"
TOKEN_URL = "https://sbx.kra.go.ke/v1/token/generate?grant_type=client_credentials"
SAMPLE_ID = "41789723"
SAMPLE_PIN = "A000000000I"
SAMPLE_NAME = "YAMAS12 TEST OMINI01"


@override_settings(
    GAVACONNECT_ENVIRONMENT="sandbox",
    GAVACONNECT_CONSUMER_KEY="unit-consumer-key",
    GAVACONNECT_CONSUMER_SECRET="unit-consumer-secret",
    GAVACONNECT_TOKEN_URL=TOKEN_URL,
    GAVACONNECT_PIN_BY_ID_URL=BY_ID_URL,
    GAVACONNECT_TIMEOUT_SECONDS=1,
    GAVACONNECT_MAX_RETRIES=0,
    GAVACONNECT_VERIFY_LOCK_TIMEOUT_SECONDS=30,
)
class KraPinByIdServiceTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_successful_lookup_normalizes_success_keys(self):
        payload = {"taxpayerPin": SAMPLE_PIN, "taxpayerName": SAMPLE_NAME}
        with mock.patch("apps.integrations.kra_pin_by_id.KraApiClient.request", return_value=payload) as request:
            result = KraPinByIdService().lookup("ke", f" {SAMPLE_ID} ")
        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["taxpayer_pin"], SAMPLE_PIN)
        self.assertEqual(result["taxpayer_name"], SAMPLE_NAME)
        self.assertEqual(result["response_code"], "")
        self.assertEqual(request.call_args.args[0], "POST")
        self.assertEqual(request.call_args.args[1], BY_ID_URL)
        self.assertEqual(
            request.call_args.kwargs["payload"],
            {"TaxpayerType": "KE", "TaxpayerID": SAMPLE_ID},
        )

    def test_invalid_id_error_is_normalized(self):
        payload = {
            "RequestId": "request-1",
            "ErrorCode": "30002",
            "ErrorMessage": "Invalid ID",
        }
        with mock.patch("apps.integrations.kra_pin_by_id.KraApiClient.request", return_value=payload):
            result = KraPinByIdService().lookup("KE", SAMPLE_ID)
        self.assertEqual(result["status"], "invalid")
        self.assertEqual(result["response_code"], "30002")
        self.assertEqual(result["message"], "Invalid taxpayer identification.")
        self.assertEqual(result["request_id"], "request-1")
        self.assertEqual(result["taxpayer_pin"], "")

    def test_missing_parameter_error_is_normalized(self):
        payload = {
            "requestId": "request-2",
            "errorCode": "400",
            "errorMessage": "Missing mandatory parameter: TaxpayerID.",
        }
        with mock.patch("apps.integrations.kra_pin_by_id.KraApiClient.request", return_value=payload):
            result = KraPinByIdService().lookup("KE", SAMPLE_ID)
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["response_code"], "400")
        self.assertEqual(result["message"], "Missing mandatory parameter: TaxpayerID.")

    @override_settings(GAVACONNECT_PIN_BY_ID_URL="https://api.kra.go.ke/checker/v1/pin")
    def test_production_url_is_rejected(self):
        with mock.patch("apps.integrations.kra_pin_by_id.KraApiClient.request") as request:
            with self.assertRaises(KraNotConfigured):
                KraPinByIdService().lookup("KE", SAMPLE_ID)
        request.assert_not_called()

    def test_invalid_taxpayer_type_is_rejected_before_request(self):
        with mock.patch("apps.integrations.kra_pin_by_id.KraApiClient.request") as request:
            with self.assertRaises(KraByIdFormatError):
                KraPinByIdService().lookup("XX", SAMPLE_ID)
        request.assert_not_called()

    def test_empty_taxpayer_id_is_rejected_without_inventing_format_rules(self):
        with mock.patch("apps.integrations.kra_pin_by_id.KraApiClient.request") as request:
            with self.assertRaises(KraByIdFormatError):
                KraPinByIdService().lookup("KE", "   ")
        request.assert_not_called()

    def test_authentication_error_is_raised(self):
        with mock.patch(
            "apps.integrations.kra_pin_by_id.KraApiClient.request",
            side_effect=KraAuthenticationError("KRA authentication failed."),
        ):
            with self.assertRaises(KraAuthenticationError):
                KraPinByIdService().lookup("KE", SAMPLE_ID)

    def test_error_code_401_is_authentication_failure(self):
        with mock.patch(
            "apps.integrations.kra_pin_by_id.KraApiClient.request",
            return_value={"errorCode": "401", "errorMessage": "Client credentials are invalid"},
        ):
            with self.assertRaises(KraAuthenticationError):
                KraPinByIdService().lookup("KE", SAMPLE_ID)

    def test_timeout_is_raised_as_unavailable(self):
        with mock.patch(
            "apps.integrations.kra_pin_by_id.KraApiClient.request",
            side_effect=KraUnavailable("KRA service is temporarily unavailable."),
        ):
            with self.assertRaises(KraUnavailable):
                KraPinByIdService().lookup("KE", SAMPLE_ID)

    def test_unexpected_response_is_rejected(self):
        with mock.patch(
            "apps.integrations.kra_pin_by_id.KraApiClient.request",
            return_value={"TaxpayerPIN": SAMPLE_PIN},
        ):
            with self.assertRaises(KraInvalidResponse) as context:
                KraPinByIdService().lookup("KE", SAMPLE_ID)
        self.assertIn("unexpected", str(context.exception).lower())


@override_settings(
    GAVACONNECT_ENVIRONMENT="sandbox",
    GAVACONNECT_CONSUMER_KEY="unit-consumer-key",
    GAVACONNECT_CONSUMER_SECRET="unit-consumer-secret",
    GAVACONNECT_TOKEN_URL=TOKEN_URL,
    GAVACONNECT_PIN_BY_ID_URL=BY_ID_URL,
)
class KraPinByIdEndpointTests(TestCase):
    def setUp(self):
        cache.clear()
        self.customer = make_user("kra.byid.customer@example.com")
        self.customer_client = auth_client(self.customer)
        self.admin = make_user("kra.byid.admin@example.com", role=User.Role.ADMIN)
        self.admin_client = auth_client(self.admin)

    @staticmethod
    def _success_result():
        return {
            "status": "verified",
            "response_code": "",
            "message": "Taxpayer identity verified.",
            "taxpayer_pin": SAMPLE_PIN,
            "taxpayer_name": SAMPLE_NAME,
            "taxpayer_type": "KE",
            "request_id": "",
            "identity_fingerprint": "fingerprint-value",
        }

    def test_customer_can_lookup_and_audit_metadata_is_sanitized(self):
        with mock.patch(
            "apps.integrations.views.KraPinByIdService.lookup",
            return_value=self._success_result(),
        ):
            response = self.customer_client.post(
                "/api/v1/integrations/kra/lookup-pin-by-id/",
                {"taxpayer_type": "ke", "taxpayer_id": SAMPLE_ID, "purpose": "kyc", "consent": True},
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["taxpayer_pin"], SAMPLE_PIN)
        self.assertEqual(body["taxpayer_name"], SAMPLE_NAME)
        record = KraPinByIdLookup.objects.get(pk=body["verification_id"])
        self.assertEqual(record.user, self.customer)
        self.assertEqual(record.purpose, "kyc")
        self.assertTrue(record.consent)
        self.assertEqual(record.taxpayer_type, "KE")
        self.assertNotIn(SAMPLE_ID, str(record.__dict__))
        self.assertNotIn(SAMPLE_PIN, str(record.__dict__))
        self.assertNotIn(SAMPLE_NAME, str(record.__dict__))
        audit = AuditLog.objects.filter(action="kra.pin_lookup_by_id").latest("created_at")
        self.assertNotIn(SAMPLE_ID, str(audit.changes))
        self.assertNotIn(SAMPLE_PIN, str(audit.changes))
        self.assertNotIn(SAMPLE_NAME, str(audit.changes))

    def test_root_endpoint_alias_works(self):
        with mock.patch(
            "apps.integrations.views.KraPinByIdService.lookup",
            return_value=self._success_result(),
        ):
            response = self.customer_client.post(
                "/api/integrations/kra/lookup-pin-by-id/",
                {"taxpayer_type": "KE", "taxpayer_id": SAMPLE_ID, "purpose": "onboarding", "consent": True},
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 200, response.content)

    def test_invalid_taxpayer_type_is_rejected(self):
        response = self.customer_client.post(
            "/api/v1/integrations/kra/lookup-pin-by-id/",
            {"taxpayer_type": "XX", "taxpayer_id": SAMPLE_ID, "purpose": "kyc", "consent": True},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(KraPinByIdLookup.objects.exists())

    def test_consent_is_required(self):
        response = self.customer_client.post(
            "/api/v1/integrations/kra/lookup-pin-by-id/",
            {"taxpayer_type": "KE", "taxpayer_id": SAMPLE_ID, "purpose": "kyc", "consent": False},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(KraPinByIdLookup.objects.exists())

    def test_provider_admin_cannot_use_customer_lookup(self):
        provider = make_user("kra.byid.provider@example.com", role=User.Role.PROVIDER_ADMIN)
        response = auth_client(provider).post(
            "/api/v1/integrations/kra/lookup-pin-by-id/",
            {"taxpayer_type": "KE", "taxpayer_id": SAMPLE_ID, "purpose": "kyc", "consent": True},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)

    def test_duplicate_request_is_rejected(self):
        service = KraPinByIdService()
        fingerprint = service.identity_fingerprint("KE", SAMPLE_ID)
        cache.set(f"gavaconnect:lookup-by-id:{self.customer.pk}:{fingerprint}", "1", 30)
        with mock.patch("apps.integrations.views.KraPinByIdService.lookup") as lookup:
            response = self.customer_client.post(
                "/api/v1/integrations/kra/lookup-pin-by-id/",
                {"taxpayer_type": "KE", "taxpayer_id": SAMPLE_ID, "purpose": "kyc", "consent": True},
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 409)
        lookup.assert_not_called()
