import hashlib
import urllib.parse

from django.conf import settings

from .kra_auth import (
    KraApiClient,
    KraAuthenticationError,
    KraInvalidResponse,
    KraNotConfigured,
    KraUnavailable,
    _is_sandbox_url,
)

PIN_BY_ID_PATH = "/checker/v1/pin"
PIN_BY_ID_URL = f"https://sbx.kra.go.ke{PIN_BY_ID_PATH}"
TAXPAYER_TYPES = frozenset({"KE", "NKE", "NKENR", "COMP"})


def _structured_result(ok, error, shape, data=None):
    return {"ok": bool(ok), "error": error, "shape": shape, "data": data}


def parse_pin_by_id_response(data, taxpayer_type="", taxpayer_id="", fingerprint=""):
    if not isinstance(data, dict) or not data:
        return _structured_result(False, "empty_response", "unexpected", None)

    fault = next((item for key, item in data.items() if str(key).strip().lower() == "fault"), None)
    if isinstance(fault, dict):
        faultstring = str(fault.get("faultstring") or "Provider fault").strip()
        return _structured_result(False, faultstring or "provider_fault", "fault", None)

    lowered = {str(key).strip().lower(): value for key, value in data.items()}
    response_code = str(
        lowered.get("responsecode") or lowered.get("errorcode") or ""
    ).strip()
    message = str(lowered.get("message") or lowered.get("errormessage") or "").strip()
    request_id = str(lowered.get("requestid") or "").strip()
    normalized = {
        "status": "error",
        "response_code": response_code,
        "message": message or "KRA identity lookup could not be completed.",
        "taxpayer_pin": str(lowered.get("taxpayerpin") or "").strip(),
        "taxpayer_name": str(lowered.get("taxpayername") or "").strip(),
        "taxpayer_type": str(taxpayer_type or "").strip().upper(),
        "request_id": request_id,
        "identity_fingerprint": fingerprint,
    }

    if any(key in lowered for key in ("requestid", "errorcode", "errormessage")) and not normalized["taxpayer_pin"]:
        ok = False
        lowered_message = message.lower()
        if response_code == "401" or "auth" in lowered_message:
            error = "authentication_failed"
        elif response_code == "30002" or "invalid" in lowered_message:
            normalized["status"] = "invalid"
            normalized["message"] = "Invalid taxpayer identification."
            error = "invalid_identity"
        else:
            error = message or response_code or "flat_error"
        return _structured_result(ok, error, "flat_error", normalized)

    ok = False
    error = "unexpected_application_response"
    if response_code == "401" or "auth" in message.lower():
        error = "authentication_failed"
    elif response_code == "30002":
        normalized["status"] = "invalid"
        normalized["message"] = "Invalid taxpayer identification."
        error = "invalid_identity"
    elif response_code == "400":
        normalized["message"] = message or "TaxpayerID is missing."
        error = "missing_taxpayer_id"
    elif normalized["taxpayer_pin"] and normalized["taxpayer_name"]:
        normalized["status"] = "verified"
        normalized["message"] = "Taxpayer identity verified."
        ok = True
        error = None
    return _structured_result(ok, error, "documented", normalized)


class KraPinByIdError(Exception):
    pass


class KraByIdFormatError(KraPinByIdError):
    pass


class KraPinByIdService:
    def __init__(self, client=None):
        self.client = client or KraApiClient()
        self.lookup_url = str(
            getattr(settings, "GAVACONNECT_PIN_BY_ID_URL", "") or ""
        ).strip() or PIN_BY_ID_URL

    def validate_taxpayer_type(self, value):
        normalized = str(value or "").strip().upper()
        if normalized not in TAXPAYER_TYPES:
            raise KraByIdFormatError("Unsupported TaxpayerType.")
        return normalized

    def validate_taxpayer_id(self, value):
        normalized = str(value or "").strip()
        if not normalized:
            raise KraByIdFormatError("TaxpayerID is required.")
        return normalized

    def identity_fingerprint(self, taxpayer_type, taxpayer_id):
        value = (
            f"{self.validate_taxpayer_type(taxpayer_type)}:"
            f"{self.validate_taxpayer_id(taxpayer_id)}"
        ).encode("utf-8")
        salt = str(getattr(settings, "SECRET_KEY", "")).encode("utf-8")
        return hashlib.sha256(salt + b":" + value).hexdigest()

    def _assert_sandbox_endpoint(self):
        parsed = urllib.parse.urlparse(self.lookup_url)
        if (
            not _is_sandbox_url(self.lookup_url)
            or parsed.path != PIN_BY_ID_PATH
            or parsed.query
        ):
            raise KraNotConfigured("Only the official KRA sandbox PIN by ID endpoint is allowed.")

    def lookup(self, taxpayer_type, taxpayer_id):
        kind = self.validate_taxpayer_type(taxpayer_type)
        identifier = self.validate_taxpayer_id(taxpayer_id)
        self._assert_sandbox_endpoint()
        data = self.client.request(
            "POST",
            self.lookup_url,
            payload={"TaxpayerType": kind, "TaxpayerID": identifier},
        )
        return self._normalize(data, kind, identifier)

    def lookup_result(self, taxpayer_type, taxpayer_id):
        kind = self.validate_taxpayer_type(taxpayer_type)
        identifier = self.validate_taxpayer_id(taxpayer_id)
        self._assert_sandbox_endpoint()
        data = self.client.request(
            "POST",
            self.lookup_url,
            payload={"TaxpayerType": kind, "TaxpayerID": identifier},
        )
        return parse_pin_by_id_response(
            data,
            kind,
            identifier,
            self.identity_fingerprint(kind, identifier),
        )

    def _normalize(self, data, taxpayer_type, taxpayer_id):
        parsed = parse_pin_by_id_response(
            data,
            taxpayer_type,
            taxpayer_id,
            self.identity_fingerprint(taxpayer_type, taxpayer_id),
        )
        result = parsed["data"] or {
            "status": "error",
            "response_code": "",
            "message": "KRA identity lookup could not be completed.",
            "taxpayer_pin": "",
            "taxpayer_name": "",
            "taxpayer_type": taxpayer_type,
            "request_id": "",
            "identity_fingerprint": self.identity_fingerprint(taxpayer_type, taxpayer_id),
        }
        if parsed["shape"] == "fault":
            raise KraUnavailable("KRA provider returned a fault.")
        if parsed["error"] == "authentication_failed":
            raise KraAuthenticationError("KRA authentication failed.")
        if parsed["ok"]:
            return result
        if parsed["shape"] == "flat_error":
            return result
        if parsed["error"] in {"invalid_identity", "missing_taxpayer_id"}:
            return result
        if parsed["error"] == "empty_response":
            raise KraInvalidResponse("KRA returned an unexpected response structure.")
        raise KraInvalidResponse("KRA returned an unexpected application response.")
