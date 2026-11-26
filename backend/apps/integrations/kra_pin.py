import hashlib
import re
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

PIN_PATTERN = re.compile(r"^[AP][0-9]{9}[A-Z]$")
INACTIVE_PIN_STATUSES = {
    "SUSPENDED": "suspended",
    "CANCELLED": "cancelled",
    "STOPPED": "stopped",
}
PIN_CHECK_PATH = "/checker/v1/pinbypin"


def _structured_result(ok, error, shape, data=None):
    return {"ok": bool(ok), "error": error, "shape": shape, "data": data}


def _lower_keys(data):
    return {str(key).strip().lower(): value for key, value in data.items()}


def parse_pin_by_pin_response(data, value="", fingerprint=""):
    if not isinstance(data, dict) or not data:
        return _structured_result(False, "empty_response", "unexpected", None)

    fault = next((item for key, item in data.items() if str(key).strip().lower() == "fault"), None)
    if isinstance(fault, dict):
        faultstring = str(fault.get("faultstring") or "Provider fault").strip()
        return _structured_result(False, faultstring or "provider_fault", "fault", None)

    lowered = _lower_keys(data)
    if any(key in lowered for key in ("requestid", "errorcode", "errormessage")):
        code = str(lowered.get("errorcode") or "").strip()
        message = str(lowered.get("errormessage") or "").strip()
        normalized = {
            "status": "error",
            "response_code": code,
            "message": message or "KRA returned a provider error.",
            "pin_status": "",
            "taxpayer_name": "",
            "taxpayer_type": "",
            "transaction_id": str(lowered.get("requestid") or "").strip(),
            "pin_fingerprint": fingerprint,
        }
        lowered_message = message.lower()
        if code == "19005" or "invalid" in lowered_message:
            normalized["status"] = "invalid"
            normalized["message"] = "Invalid KRA PIN."
            error = "invalid_pin"
        elif code == "401" or "auth" in lowered_message:
            error = "authentication_failed"
        else:
            error = message or code or "flat_error"
        return _structured_result(False, error, "flat_error", normalized)

    pindata = data.get("PINDATA")
    if not isinstance(pindata, dict):
        candidate = lowered.get("pindata")
        pindata = candidate if isinstance(candidate, dict) else {}
    lowered_pindata = _lower_keys(pindata)
    response_code = str(data.get("ResponseCode") or lowered.get("responsecode") or "").strip()
    status = str(data.get("Status") or lowered.get("status") or "").strip().upper()
    message = str(data.get("Message") or lowered.get("message") or "").strip()
    pin_status = str(
        pindata.get("StatusOfPIN") or lowered_pindata.get("statusofpin") or ""
    ).strip().upper()
    normalized = {
        "status": "error",
        "response_code": response_code,
        "message": "KRA verification could not be completed.",
        "pin_status": pin_status,
        "taxpayer_name": str(
            pindata.get("Name") or lowered_pindata.get("name") or ""
        ).strip(),
        "taxpayer_type": str(
            pindata.get("TypeOfTaxpayer") or lowered_pindata.get("typeof taxpayer") or ""
        ).strip(),
        "transaction_id": str(
            data.get("TransactionId")
            or data.get("requestId")
            or lowered.get("transactionid")
            or lowered.get("requestid")
            or pindata.get("TransactionId")
            or lowered_pindata.get("transactionid")
            or ""
        ).strip(),
        "pin_fingerprint": fingerprint,
    }
    lowered_message = message.lower()
    ok = False
    error = "unexpected_application_response"
    if response_code == "19005" or (status == "NOK" and "invalid" in lowered_message):
        normalized["status"] = "invalid"
        normalized["message"] = "Invalid KRA PIN."
        error = "invalid_pin"
    elif INACTIVE_PIN_STATUSES.get(pin_status):
        normalized["status"] = INACTIVE_PIN_STATUSES[pin_status]
        normalized["message"] = f"KRA PIN is {INACTIVE_PIN_STATUSES[pin_status]}."
        error = f"pin_{INACTIVE_PIN_STATUSES[pin_status]}"
    elif response_code == "23000" and status == "OK" and pin_status == "ACTIVE":
        normalized["status"] = "verified"
        normalized["message"] = "Valid PIN."
        ok = True
        error = None
    return _structured_result(ok, error, "documented", normalized)


class KraPinError(Exception):
    pass


class KraPinFormatError(KraPinError):
    pass


class KraPinService:
    def __init__(self, client=None):
        self.client = client or KraApiClient()
        self.pin_checker_url = str(
            getattr(settings, "GAVACONNECT_PIN_CHECKER_URL", "") or ""
        ).strip() or f"https://sbx.kra.go.ke{PIN_CHECK_PATH}"

    def validate_format(self, pin):
        value = str(pin or "").strip().upper()
        if not PIN_PATTERN.fullmatch(value):
            raise KraPinFormatError("KRA PIN must start with A or P, have 9 digits, and end with a letter.")
        return value

    def pin_fingerprint(self, pin):
        value = str(pin or "").strip().upper().encode("utf-8")
        salt = str(getattr(settings, "SECRET_KEY", "")).encode("utf-8")
        return hashlib.sha256(salt + b":" + value).hexdigest()

    def _assert_sandbox_endpoint(self):
        parsed = urllib.parse.urlparse(self.pin_checker_url)
        if (
            not _is_sandbox_url(self.pin_checker_url)
            or parsed.path != PIN_CHECK_PATH
            or parsed.query
        ):
            raise KraNotConfigured("Only the official KRA sandbox PIN checker endpoint is allowed.")

    def verify(self, pin):
        value = self.validate_format(pin)
        self._assert_sandbox_endpoint()
        data = self.client.request(
            "POST",
            self.pin_checker_url,
            payload={"KRAPIN": value},
        )
        return self._normalize(data, value)

    def verify_result(self, pin):
        value = self.validate_format(pin)
        self._assert_sandbox_endpoint()
        data = self.client.request(
            "POST",
            self.pin_checker_url,
            payload={"KRAPIN": value},
        )
        return parse_pin_by_pin_response(data, value, self.pin_fingerprint(value))

    def _normalize(self, data, value):
        parsed = parse_pin_by_pin_response(data, value, self.pin_fingerprint(value))
        result = parsed["data"] or {
            "status": "error",
            "response_code": "",
            "message": "KRA verification could not be completed.",
            "pin_status": "",
            "taxpayer_name": "",
            "taxpayer_type": "",
            "transaction_id": "",
            "pin_fingerprint": self.pin_fingerprint(value),
        }
        if parsed["shape"] == "fault":
            raise KraUnavailable("KRA provider returned a fault.")
        if parsed["shape"] == "flat_error":
            if parsed["error"] == "authentication_failed":
                raise KraAuthenticationError("KRA rejected the API credentials.")
            return result
        if parsed["ok"] or result.get("status") in {
            "invalid",
            "suspended",
            "cancelled",
            "stopped",
        }:
            return result
        if parsed["error"] == "empty_response":
            raise KraInvalidResponse("KRA returned an empty or invalid response.")
        raise KraInvalidResponse("KRA returned an unexpected application response.")
