import base64
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

SANDBOX_HOST = "sbx.kra.go.ke"
TOKEN_PATH = "/v1/token/generate"


class KraError(Exception):
    pass


class KraNotConfigured(KraError):
    pass


class KraAuthenticationError(KraError):
    pass


class KraInvalidResponse(KraError):
    pass


class KraUnavailable(KraError):
    pass


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "Redirect refused", headers, fp)


def _parse_json(raw):
    try:
        data = json.loads(raw)
    except (TypeError, ValueError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _is_sandbox_url(url):
    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        return False
    return (
        parsed.scheme == "https"
        and parsed.hostname == SANDBOX_HOST
        and parsed.port in (None, 443)
        and not parsed.username
        and not parsed.password
        and not parsed.fragment
    )


def _request_json(url, method, payload, headers, timeout, max_retries):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    opener = urllib.request.build_opener(_NoRedirectHandler())
    last_error = None
    for attempt in range(max_retries + 1):
        request = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
        try:
            with opener.open(request, timeout=timeout) as response:
                parsed = _parse_json(response.read().decode("utf-8"))
            if parsed is None:
                raise KraInvalidResponse("KRA returned malformed data.")
            return parsed
        except urllib.error.HTTPError as exc:
            parsed = _parse_json(exc.read().decode("utf-8", "ignore"))
            if exc.code in (401, 403) or str((parsed or {}).get("errorCode") or "") == "401":
                raise KraAuthenticationError("KRA authentication failed.") from None
            if parsed is not None and any(
                key in parsed
                for key in (
                    "ResponseCode",
                    "Status",
                    "Message",
                    "ErrorCode",
                    "errorCode",
                    "ErrorMessage",
                    "errorMessage",
                    "RequestId",
                    "requestId",
                )
            ):
                return parsed
            if exc.code >= 500 or exc.code == 429:
                last_error = KraUnavailable("KRA service is temporarily unavailable.")
            else:
                raise KraInvalidResponse("KRA returned an unexpected HTTP response.") from None
            logger.warning("kra_http_error status=%s attempt=%s", exc.code, attempt + 1)
        except (urllib.error.URLError, TimeoutError, OSError):
            last_error = KraUnavailable("KRA service is temporarily unavailable.")
            logger.warning("kra_network_error attempt=%s", attempt + 1)
        if attempt < max_retries:
            time.sleep(0.25 * (attempt + 1))
    raise last_error or KraUnavailable("KRA service is temporarily unavailable.")


class KraAuthService:
    def __init__(self):
        self.environment = str(getattr(settings, "GAVACONNECT_ENVIRONMENT", "sandbox") or "").strip().lower()
        self.consumer_key = str(getattr(settings, "GAVACONNECT_CONSUMER_KEY", "") or "")
        self.consumer_secret = str(getattr(settings, "GAVACONNECT_CONSUMER_SECRET", "") or "")
        self.token_url = str(getattr(settings, "GAVACONNECT_TOKEN_URL", "") or "").strip()
        self.timeout = max(1, int(getattr(settings, "GAVACONNECT_TIMEOUT_SECONDS", 8)))
        self.max_retries = max(0, min(3, int(getattr(settings, "GAVACONNECT_MAX_RETRIES", 2))))
        self.token_buffer = max(30, int(getattr(settings, "GAVACONNECT_TOKEN_EXPIRY_BUFFER_SECONDS", 60)))
        self.lock_timeout = max(1, int(getattr(settings, "GAVACONNECT_TOKEN_LOCK_TIMEOUT_SECONDS", 10)))

    def configuration_missing(self):
        missing = []
        if self.environment != "sandbox":
            missing.append("GAVACONNECT_ENVIRONMENT")
        if not self.consumer_key:
            missing.append("GAVACONNECT_CONSUMER_KEY")
        if not self.consumer_secret:
            missing.append("GAVACONNECT_CONSUMER_SECRET")
        if not self._valid_token_url():
            missing.append("GAVACONNECT_TOKEN_URL")
        return missing

    def _valid_token_url(self):
        if not self.token_url or not _is_sandbox_url(self.token_url):
            return False
        parsed = urllib.parse.urlparse(self.token_url)
        return parsed.path == TOKEN_PATH and urllib.parse.parse_qs(parsed.query) == {
            "grant_type": ["client_credentials"]
        }

    def _ensure_configured(self):
        missing = self.configuration_missing()
        if missing:
            raise KraNotConfigured("KRA GavaConnect is not configured.")

    def _cache_key(self):
        digest = uuid.uuid5(uuid.NAMESPACE_URL, self.consumer_key).hex
        return f"gavaconnect:token:{digest}"

    def _auth_header(self):
        raw = f"{self.consumer_key}:{self.consumer_secret}".encode("utf-8")
        return "Basic " + base64.b64encode(raw).decode("ascii")

    def _cached_record(self):
        record = cache.get(self._cache_key())
        if isinstance(record, dict) and record.get("token") and record.get("expires_at", 0) > time.time():
            return record
        return None

    def _request_token(self):
        data = _request_json(
            self.token_url,
            "GET",
            None,
            {"Authorization": self._auth_header(), "Accept": "application/json"},
            self.timeout,
            self.max_retries,
        )
        if "errorCode" in data:
            if str(data.get("errorCode")) == "401":
                raise KraAuthenticationError("KRA authentication failed.")
            raise KraInvalidResponse("KRA returned an unexpected token error.")
        token = data.get("access_token")
        if not isinstance(token, str) or not token:
            raise KraInvalidResponse("KRA token response is missing the access token.")
        try:
            expires_in = int(data.get("expires_in"))
        except (TypeError, ValueError):
            raise KraInvalidResponse("KRA token response has an invalid expiry.") from None
        if expires_in <= 0:
            raise KraInvalidResponse("KRA token response has an invalid expiry.")
        return token, expires_in

    def get_token_record(self, force_refresh=False):
        self._ensure_configured()
        cached = self._cached_record()
        if cached and not force_refresh:
            return cached

        cache_key = self._cache_key()
        lock_key = f"{cache_key}:lock"
        lock_value = uuid.uuid4().hex
        acquired = False
        deadline = time.monotonic() + min(self.lock_timeout, 5)
        while time.monotonic() < deadline:
            if cache.add(lock_key, lock_value, self.lock_timeout):
                acquired = True
                break
            cached = self._cached_record()
            if cached and not force_refresh:
                return cached
            time.sleep(0.05)
        if not acquired:
            raise KraUnavailable("A KRA token refresh is already in progress.")

        try:
            if not force_refresh:
                cached = self._cached_record()
                if cached:
                    return cached
            token, expires_in = self._request_token()
            ttl = max(1, expires_in - self.token_buffer)
            record = {
                "token": token,
                "expires_in": expires_in,
                "expires_at": time.time() + ttl,
            }
            cache.set(cache_key, record, ttl)
            return record
        finally:
            if acquired and cache.get(lock_key) == lock_value:
                cache.delete(lock_key)

    def get_access_token(self, force_refresh=False):
        return self.get_token_record(force_refresh=force_refresh)["token"]

    def test_authentication(self):
        record = self.get_token_record(force_refresh=True)
        return {
            "success": True,
            "environment": self.environment,
            "expires_in": record["expires_in"],
        }


class KraApiClient:
    def __init__(self, auth_service=None):
        self.auth = auth_service or KraAuthService()

    def request(self, method, url, payload=None, headers=None, retry_on_auth=True):
        self.auth._ensure_configured()
        if not _is_sandbox_url(url):
            raise KraNotConfigured("Only KRA sandbox URLs are allowed.")

        request_headers = dict(headers or {})
        request_headers.setdefault("Content-Type", "application/json")
        request_headers.setdefault("Accept", "application/json")
        request_headers["Authorization"] = f"Bearer {self.auth.get_access_token()}"
        try:
            return _request_json(
                url,
                method,
                payload,
                request_headers,
                self.auth.timeout,
                self.auth.max_retries,
            )
        except KraAuthenticationError:
            if not retry_on_auth:
                raise
            request_headers["Authorization"] = f"Bearer {self.auth.get_access_token(force_refresh=True)}"
            return _request_json(
                url,
                method,
                payload,
                request_headers,
                self.auth.timeout,
                self.auth.max_retries,
            )
