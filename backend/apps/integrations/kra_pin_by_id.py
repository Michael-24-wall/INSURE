import hashlib
import urllib.parse

from django.conf import settings

from .kra_auth import (
    KraApiClient,
    KraAuthenticationError,
    KraInvalidResponse,
    KraNotConfigured,
    _is_sandbox_url,
)

PIN_BY_ID_PATH = "/checker/v1/pin"
PIN_BY_ID_URL = f"https://sbx.kra.go.ke{PIN_BY_ID_PATH}"
TAXPAYER_TYPES = frozenset({"KE", "NKE", "NKENR", "COMP"})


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

    def lookup(self, taxpayer_type, taxpayer_id):
        kind = self.validate_taxpayer_type(taxpayer_type)
        identifier = self.validate_taxpayer_id(taxpayer_id)
        parsed = urllib.parse.urlparse(self.lookup_url)
        if (
            not _is_sandbox_url(self.lookup_url)
            or parsed.path != PIN_BY_ID_PATH
            or parsed.query
        ):
            raise KraNotConfigured("Only the official KRA sandbox PIN by ID endpoint is allowed.")
        data = self.client.request(
            "POST",
            self.lookup_url,
            payload={"TaxpayerType": kind, "TaxpayerID": identifier},
        )
        return self._normalize(data, kind, identifier)

    def _normalize(self, data, taxpayer_type, taxpayer_id):
        if not isinstance(data, dict):
            raise KraInvalidResponse("KRA returned an unexpected response structure.")
        fields = {str(key).strip().lower(): value for key, value in data.items()}
        response_code = str(fields.get("responsecode") or fields.get("errorcode") or "").strip()
        message = str(fields.get("message") or fields.get("errormessage") or "").strip()
        request_id = str(fields.get("requestid") or "").strip()
        result = {
            "status": "error",
            "response_code": response_code,
            "message": message or "KRA identity lookup could not be completed.",
            "taxpayer_pin": str(fields.get("taxpayerpin") or "").strip(),
            "taxpayer_name": str(fields.get("taxpayername") or "").strip(),
            "taxpayer_type": taxpayer_type,
            "request_id": request_id,
            "identity_fingerprint": self.identity_fingerprint(taxpayer_type, taxpayer_id),
        }
        if response_code == "401":
            raise KraAuthenticationError("KRA authentication failed.")
        if response_code == "30002":
            result["status"] = "invalid"
            result["message"] = "Invalid taxpayer identification."
            return result
        if response_code == "400":
            result["message"] = message or "TaxpayerID is missing."
            return result
        if result["taxpayer_pin"] and result["taxpayer_name"]:
            result["status"] = "verified"
            result["message"] = "Taxpayer identity verified."
            return result
        if message:
            raise KraInvalidResponse("KRA returned an unexpected application response.")
        raise KraInvalidResponse("KRA returned an unexpected response structure.")
