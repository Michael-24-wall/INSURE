import base64
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings

from apps.integrations.kra_auth import (
    KraAuthenticationError,
    KraAuthService,
    KraInvalidResponse,
    KraNotConfigured,
    KraUnavailable,
)

TOKEN_URL = "https://sbx.kra.go.ke/v1/token/generate?grant_type=client_credentials"


@override_settings(
    GAVACONNECT_ENVIRONMENT="sandbox",
    GAVACONNECT_CONSUMER_KEY="unit-consumer-key",
    GAVACONNECT_CONSUMER_SECRET="unit-consumer-secret",
    GAVACONNECT_TOKEN_URL=TOKEN_URL,
    GAVACONNECT_TIMEOUT_SECONDS=1,
    GAVACONNECT_MAX_RETRIES=0,
    GAVACONNECT_TOKEN_EXPIRY_BUFFER_SECONDS=60,
    GAVACONNECT_TOKEN_LOCK_TIMEOUT_SECONDS=10,
)
class KraAuthServiceTests(TestCase):
    def setUp(self):
        cache.clear()

    @staticmethod
    def _token_payload(token="token-1", expires_in="3599"):
        return {"access_token": token, "expires_in": expires_in}

    def test_successful_authentication_and_token_reuse(self):
        with mock.patch(
            "apps.integrations.kra_auth._request_json",
            return_value=self._token_payload(),
        ) as request:
            service = KraAuthService()
            first = service.get_access_token()
            second = service.get_access_token()

        self.assertEqual(first, "token-1")
        self.assertEqual(second, "token-1")
        self.assertEqual(request.call_count, 1)
        headers = request.call_args.args[3]
        expected = base64.b64encode(b"unit-consumer-key:unit-consumer-secret").decode("ascii")
        self.assertEqual(headers["Authorization"], f"Basic {expected}")

    def test_invalid_consumer_key_is_rejected(self):
        with mock.patch("apps.integrations.kra_auth._request_json", side_effect=KraAuthenticationError):
            with self.assertRaises(KraAuthenticationError):
                KraAuthService().get_access_token()

    def test_invalid_consumer_secret_response_is_rejected(self):
        payload = {
            "requestId": "request-1",
            "errorCode": "401",
            "errorMessage": "Client credentials are invalid",
        }
        with mock.patch("apps.integrations.kra_auth._request_json", return_value=payload):
            with self.assertRaises(KraAuthenticationError):
                KraAuthService().get_access_token()

    def test_expired_token_is_refreshed(self):
        service = KraAuthService()
        cache.set(
            service._cache_key(),
            {"token": "expired-token", "expires_in": 3599, "expires_at": time.time() - 1},
            60,
        )
        with mock.patch(
            "apps.integrations.kra_auth._request_json",
            return_value=self._token_payload("token-2"),
        ) as request:
            self.assertEqual(service.get_access_token(), "token-2")
        self.assertEqual(request.call_count, 1)

    def test_forced_token_refresh(self):
        with mock.patch(
            "apps.integrations.kra_auth._request_json",
            side_effect=[self._token_payload("token-1"), self._token_payload("token-2")],
        ) as request:
            service = KraAuthService()
            self.assertEqual(service.get_access_token(), "token-1")
            self.assertEqual(service.get_access_token(force_refresh=True), "token-2")
        self.assertEqual(request.call_count, 2)

    def test_network_timeout_is_handled(self):
        opener = mock.MagicMock()
        opener.open.side_effect = TimeoutError("timed out")
        with mock.patch("apps.integrations.kra_auth.urllib.request.build_opener", return_value=opener):
            with self.assertRaises(KraUnavailable):
                KraAuthService().get_access_token()

    def test_invalid_json_is_handled(self):
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = b"not-json"
        opener = mock.MagicMock()
        opener.open.return_value = response
        with mock.patch("apps.integrations.kra_auth.urllib.request.build_opener", return_value=opener):
            with self.assertRaises(KraInvalidResponse):
                KraAuthService().get_access_token()

    @override_settings(GAVACONNECT_CONSUMER_KEY="")
    def test_missing_environment_variable_is_handled(self):
        with self.assertRaises(KraNotConfigured):
            KraAuthService().get_access_token()

    def test_concurrent_token_requests_generate_one_token(self):
        counter = {"count": 0}
        counter_lock = threading.Lock()

        def fake_request(*args, **kwargs):
            with counter_lock:
                counter["count"] += 1
                number = counter["count"]
            time.sleep(0.05)
            return self._token_payload(f"token-{number}")

        with mock.patch("apps.integrations.kra_auth._request_json", side_effect=fake_request):
            service = KraAuthService()
            with ThreadPoolExecutor(max_workers=5) as executor:
                tokens = list(executor.map(lambda _: service.get_access_token(), range(5)))

        self.assertEqual(counter["count"], 1)
        self.assertEqual(set(tokens), {"token-1"})
