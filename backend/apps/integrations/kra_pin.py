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

    def verify(self, pin):
        value = self.validate_format(pin)
        parsed = urllib.parse.urlparse(self.pin_checker_url)
        if (
            not _is_sandbox_url(self.pin_checker_url)
            or parsed.path != PIN_CHECK_PATH
            or parsed.query
        ):
            raise KraNotConfigured("Only the official KRA sandbox PIN checker endpoint is allowed.")
        data = self.client.request(
            "POST",
            self.pin_checker_url,
            payload={"KRAPIN": value},
        )
        return self._normalize(data, value)

    def _normalize(self, data, value):
        if not isinstance(data, dict):
            raise KraInvalidResponse("KRA returned an unexpected response structure.")

        response_code = str(data.get("ResponseCode") or "").strip()
        status = str(data.get("Status") or "").strip().upper()
        message = str(data.get("Message") or "").strip()
        pindata = data.get("PINDATA") if isinstance(data.get("PINDATA"), dict) else {}
        pin_status = str(pindata.get("StatusOfPIN") or "").strip().upper()
        result = {
            "status": "error",
            "response_code": response_code,
            "message": "KRA verification could not be completed.",
            "pin_status": pin_status,
            "taxpayer_name": str(pindata.get("Name") or "").strip(),
            "taxpayer_type": str(pindata.get("TypeOfTaxpayer") or "").strip(),
            "transaction_id": str(
                data.get("TransactionId") or data.get("requestId") or pindata.get("TransactionId") or ""
            ).strip(),
            "pin_fingerprint": self.pin_fingerprint(value),
        }

        if response_code == "19005" or (status == "NOK" and "invalid" in message.lower()):
            result["status"] = "invalid"
            result["message"] = "Invalid KRA PIN."
            return result

        inactive_status = INACTIVE_PIN_STATUSES.get(pin_status)
        if inactive_status:
            result["status"] = inactive_status
            result["message"] = f"KRA PIN is {inactive_status}."
            return result

        if response_code == "23000" and status == "OK" and pin_status == "ACTIVE":
            result["status"] = "verified"
            result["message"] = "Valid PIN."
            return result

        if status == "NOK" or message:
            raise KraInvalidResponse("KRA returned an unexpected application response.")
        raise KraInvalidResponse("KRA returned an unexpected response structure.")
