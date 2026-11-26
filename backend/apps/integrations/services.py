import re

from django.utils import timezone

from apps.audit.services import log_action

from .kra_auth import (
    KraAuthenticationError,
    KraInvalidResponse,
    KraNotConfigured,
    KraUnavailable,
)
from .kra_pin import KraPinFormatError, KraPinService
from .kra_pin_by_id import KraByIdFormatError, KraPinByIdService
from .models import KraPinVerification

TAXPAYER_TYPE_CHOICES = (
    ("Individual", "Individual"),
    ("Business", "Business"),
    ("Non-Individual", "Non-Individual"),
)
TAXPAYER_TYPE_MAP = {
    "individual": "KE",
    "business": "COMP",
    "non-individual": "NKE",
    "non_individual": "NKE",
    "nonindividual": "NKE",
}
PIN_FORMAT = re.compile(r"^[A-Z0-9]{11}$")
KRA_FIELDS = ("kra_pin", "national_id", "taxpayer_type")


def normalize_kra_pin(value):
    cleaned = str(value or "").strip().upper()
    if not cleaned:
        return ""
    if not PIN_FORMAT.fullmatch(cleaned):
        raise ValueError("KRA PIN must be 11 letters or digits.")
    return cleaned


def normalize_taxpayer_type(value):
    cleaned = str(value or "").strip()
    return TAXPAYER_TYPE_CHOICES_DICT.get(cleaned.lower(), cleaned)


TAXPAYER_TYPE_CHOICES_DICT = {label.lower(): value for value, label in TAXPAYER_TYPE_CHOICES}


def unverified_result(reason="not_requested", source="none"):
    return {
        "ok": False,
        "source": source,
        "kra_pin": "",
        "name": "",
        "taxpayer_type": "",
        "pin_status": "",
        "raw_shape": "unexpected",
        "reason": reason,
        "error": reason,
        "response_code": "",
        "request_id": "",
        "fingerprint": "not_requested",
    }


def _error_result(source, reason, raw_shape="fault", fingerprint=""):
    return {
        "ok": False,
        "source": source,
        "kra_pin": "",
        "name": "",
        "taxpayer_type": "",
        "pin_status": "",
        "raw_shape": raw_shape,
        "reason": reason,
        "error": reason,
        "response_code": "",
        "request_id": "",
        "fingerprint": fingerprint or reason,
    }


def _result_from_parsed(source, parsed, value="", taxpayer_type=""):
    data = parsed["data"] or {}
    fingerprint = (
        data.get("pin_fingerprint") or data.get("identity_fingerprint") or "unavailable"
    )
    ok = bool(parsed["ok"])
    reason = "verified" if ok else parsed["error"] or "verification_failed"
    return {
        "ok": ok,
        "source": source,
        "kra_pin": str(
            value if source == "pin" else data.get("taxpayer_pin") or ""
        ) if ok else "",
        "name": str(data.get("taxpayer_name") or "") if ok else "",
        "taxpayer_type": str(
            data.get("taxpayer_type") or taxpayer_type or ""
        ),
        "pin_status": str(data.get("pin_status") or ""),
        "raw_shape": parsed["shape"],
        "reason": reason,
        "error": parsed["error"],
        "response_code": str(data.get("response_code") or ""),
        "request_id": str(data.get("request_id") or data.get("transaction_id") or ""),
        "fingerprint": fingerprint,
    }


def verify_kra_identity(kra_pin=None, national_id=None, taxpayer_type=None):
    if kra_pin:
        source = "pin"
        try:
            value = normalize_kra_pin(kra_pin)
            parsed = KraPinService().verify_result(value)
            return _result_from_parsed(source, parsed, value=value)
        except ValueError:
            return _error_result(source, "invalid_format", "unexpected")
        except KraPinFormatError:
            return _error_result(source, "invalid_format", "unexpected")
        except KraAuthenticationError:
            return _error_result(source, "authentication_failed")
        except (KraUnavailable, OSError):
            return _error_result(source, "provider_unavailable")
        except KraNotConfigured:
            return _error_result(source, "configuration_error", "unexpected")
        except (KraInvalidResponse, Exception):
            return _error_result(source, "unexpected_error", "unexpected")

    if national_id and taxpayer_type:
        source = "by_id"
        try:
            normalized_type = TAXPAYER_TYPE_MAP.get(
                str(taxpayer_type).strip().lower().replace(" ", "-").replace("_", "-")
            )
            if not normalized_type:
                return _error_result(source, "invalid_format", "unexpected")
            parsed = KraPinByIdService().lookup_result(normalized_type, national_id)
            return _result_from_parsed(
                source,
                parsed,
                taxpayer_type=normalize_taxpayer_type(taxpayer_type),
            )
        except KraByIdFormatError:
            return _error_result(source, "invalid_format", "unexpected")
        except KraAuthenticationError:
            return _error_result(source, "authentication_failed")
        except (KraUnavailable, OSError):
            return _error_result(source, "provider_unavailable")
        except KraNotConfigured:
            return _error_result(source, "configuration_error", "unexpected")
        except (KraInvalidResponse, Exception):
            return _error_result(source, "unexpected_error", "unexpected")

    return unverified_result()


def _status_for_result(result):
    if result.get("ok"):
        return KraPinVerification.Status.VERIFIED
    reason = str(result.get("reason") or "")
    if reason in {"invalid_pin", "invalid_identity", "invalid_format"}:
        return KraPinVerification.Status.INVALID
    if reason == "pin_suspended":
        return KraPinVerification.Status.SUSPENDED
    if reason == "pin_cancelled":
        return KraPinVerification.Status.CANCELLED
    if reason == "pin_stopped":
        return KraPinVerification.Status.STOPPED
    if reason == "provider_unavailable":
        return KraPinVerification.Status.UNAVAILABLE
    if reason == "not_requested":
        return KraPinVerification.Status.UNVERIFIED
    return KraPinVerification.Status.ERROR


def record_kra_identity_verification(user, result, purpose="registration"):
    verified = bool(result.get("ok"))
    verified_at = timezone.now() if verified else None
    record = KraPinVerification.objects.create(
        user=user,
        purpose=purpose,
        pin_fingerprint=str(result.get("fingerprint") or "unavailable")[:64],
        status=_status_for_result(result),
        verified=verified,
        verified_at=verified_at,
        kra_pin=str(result.get("kra_pin") or "")[:20] if verified else "",
        name=str(result.get("name") or "")[:255] if verified else "",
        source=str(result.get("source") or "")[:20],
        raw_shape=str(result.get("raw_shape") or "")[:20],
        reason=str(result.get("reason") or "")[:120],
        response_code=str(result.get("response_code") or "")[:20],
        pin_status=str(result.get("pin_status") or "")[:20],
        taxpayer_type=str(result.get("taxpayer_type") or "")[:100],
        transaction_id=str(result.get("request_id") or "")[:100],
        checked_at=timezone.now(),
    )
    log_action(
        user,
        "kra.registration_verified" if verified else "kra.registration_unverified",
        entity=record,
        changes={
            "purpose": purpose,
            "verified": verified,
            "status": record.status,
            "source": record.source,
            "raw_shape": record.raw_shape,
            "reason": record.reason,
        },
    )
    return record


def kra_identity_response(result):
    body = {"kra_verified": bool(result.get("ok"))}
    if result.get("ok"):
        if result.get("name"):
            body["kra_name"] = result["name"]
        if result.get("kra_pin"):
            body["kra_pin"] = result["kra_pin"]
    return body


def registration_kra_summary(user, validated_data, purpose="registration"):
    requested = any(validated_data.get(field) for field in KRA_FIELDS)
    result = (
        verify_kra_identity(
            kra_pin=validated_data.get("kra_pin"),
            national_id=validated_data.get("national_id"),
            taxpayer_type=validated_data.get("taxpayer_type"),
        )
        if requested
        else unverified_result()
    )
    record_kra_identity_verification(user, result, purpose=purpose)
    return kra_identity_response(result)
