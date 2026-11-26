import hmac
import logging
import re
from decimal import Decimal
from urllib.parse import urlparse

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.common.utils import generate_reference
from apps.notifications.services import notify

from .gateways import (
    FlutterwaveCardGateway,
    GatewayError,
    GatewayNotConfigured,
    MpesaDarajaClient,
    normalize_phone,
)
from .models import InsurerPaymentSetting, Payment, Refund, Transaction

logger = logging.getLogger(__name__)

SECRET_FIELD_PATTERN = re.compile(
    r"(secret|password|passkey|api[_-]?key|token|webhook[_-]?hash|private[_-]?key|credential|authorization|bearer)",
    re.IGNORECASE,
)
RAW_SECRET_VALUE_PATTERN = re.compile(
    r"(?:sk_live_[A-Za-z0-9]{8,}|FLWSECK-[A-Za-z0-9-]{8,}|Bearer\s+[A-Za-z0-9._-]{8,}"
    r"|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}|[A-Za-z0-9+/]{32,}={0,2})"
)
VERIFICATION_CLAIM_PATTERN = re.compile(
    r"(?:platform|we|system|site|app)\s+(?:has\s+|have\s+)?(?:verified|approved|certified|accredited|licensed)"
    r"|(?:verified|approved|certified|accredited|licensed)\s+by\s+(?:the\s+)?(?:platform|us|system|site|app)"
    r"|(?:regulator|regulatory)\s+(?:verified|approved|certified|licensed)",
    re.IGNORECASE,
)


class PaymentError(Exception):
    pass


def validate_no_secret_payload(data):
    for key, value in (data or {}).items():
        name = str(key).lower().replace("-", "_")
        if name != "secret_reference" and SECRET_FIELD_PATTERN.search(name):
            raise ValidationError({key: "Raw credentials are not accepted."})
        if isinstance(value, str):
            validate_public_text(value, field=key)


def validate_public_text(value, field="value"):
    if RAW_SECRET_VALUE_PATTERN.search(value):
        raise ValidationError({field: "Raw secret-looking values are not accepted."})
    if VERIFICATION_CLAIM_PATTERN.search(value):
        raise ValidationError({field: "Verification claims must not be made by the platform."})
    return value


def setting_destination_complete(setting):
    if not setting or setting.currency != "KES":
        return False
    if not (setting.instructions or "").strip():
        return False
    if setting.method == InsurerPaymentSetting.Method.MPESA:
        return bool((setting.paybill or "").strip() and (setting.account or "").strip())
    if setting.method == InsurerPaymentSetting.Method.BANK:
        return bool((setting.bank or "").strip() and (setting.account or "").strip())
    if setting.method == InsurerPaymentSetting.Method.CARD:
        return bool((setting.checkout_url or "").strip() and (setting.account or "").strip())
    return False


def direct_destination_metadata(setting):
    return {
        "direct_to_insurer": True,
        "insurer_id": str(setting.insurer_id),
        "payment_setting_id": str(setting.pk),
        "destination": {
            "method": setting.method,
            "currency": setting.currency,
            "paybill": setting.paybill,
            "bank": setting.bank,
            "account": setting.account,
            "checkout_url": setting.checkout_url,
            "instructions": setting.instructions,
        },
        "callback": {
            "auth_reference": setting.callback_auth_reference,
            "ip_allowlist": setting.callback_ip_allowlist,
        },
    }


def resolve_direct_setting(insurer, method):
    from apps.organizations.models import Organization

    if not insurer.is_active or insurer.organization.status != Organization.Status.VERIFIED:
        raise PaymentError("This insurer is not active for direct payments.")
    setting = (
        InsurerPaymentSetting.objects.filter(
            insurer=insurer,
            method=method,
            enabled=True,
            status=InsurerPaymentSetting.Status.VERIFIED,
            currency="KES",
        )
        .select_related("insurer", "insurer__organization")
        .first()
    )
    if not setting:
        raise PaymentError("Direct payment is not available for this insurer and method.")
    if not setting_destination_complete(setting):
        raise PaymentError("The insurer payment destination is incomplete.")
    if (
        method in {InsurerPaymentSetting.Method.MPESA, InsurerPaymentSetting.Method.CARD}
        and not setting.allowlist_documented
    ):
        raise PaymentError("The insurer payment destination has not been reviewed.")
    return setting


def _insurer_from_context(context):
    if isinstance(context, dict):
        insurer = context.get("insurer")
        if insurer is not None:
            return insurer
        application = context.get("application")
    else:
        insurer = getattr(context, "insurer", None)
        if insurer is not None:
            return insurer
        application = context
    if application is None:
        return None
    quotation = getattr(application, "quotation", None)
    if quotation is not None:
        return getattr(quotation, "insurer", None)
    return getattr(application, "insurer", None)


def supported_methods(context):
    insurer = _insurer_from_context(context)
    if insurer is None:
        return []
    if isinstance(context, dict):
        requested = context.get("methods")
    else:
        requested = None
    methods = requested or [value for value, _label in InsurerPaymentSetting.Method.choices]
    supported = []
    for method in methods:
        try:
            setting = resolve_direct_setting(insurer, method)
        except PaymentError:
            continue
        if setting_destination_complete(setting) and method not in supported:
            supported.append(method)
    return supported


def _workflow_state_allows(caller_workflow_state):
    if not isinstance(caller_workflow_state, dict):
        raise PaymentError("The caller workflow state is required.")
    if caller_workflow_state.get("ready") is False:
        raise PaymentError("This application is not ready for premium payment.")
    if caller_workflow_state.get("underwriting_complete") is False:
        raise PaymentError("Underwriting is not complete for this application.")
    status = caller_workflow_state.get("status")
    allowed_statuses = caller_workflow_state.get("allowed_statuses")
    if status is not None and allowed_statuses is not None and status not in allowed_statuses:
        raise PaymentError("This application is not open for payment.")


def _payment_product_fields(product):
    if product is None:
        return {}
    if hasattr(product, "version_number") and hasattr(product, "product"):
        return {"product": product.product}
    if hasattr(product, "product_versions"):
        return {"product": product}
    if hasattr(product, "category"):
        return {"legacy_product": product}
    return {}


def _payment_application_fields(application):
    if application is None:
        return {}, None, None
    if hasattr(application, "premium_calculation"):
        return {"dynamic_application": application}, None, application.id
    return {"application": application}, application.id, None


def _derive_payment_context(application, context, direct):
    kind = context.get("application_kind")
    if not kind:
        return None, None, None, None
    if context.get("owner_id") is None:
        context["owner_id"] = getattr(application, "customer_id", None)
    context["check_duplicate_premium"] = True
    if kind == "legacy":
        quotation = getattr(application, "quotation", None)
        if quotation is None:
            raise PaymentError("The accepted quotation is unavailable.")
        product = getattr(quotation, "product", None) if direct else None
        insurer = getattr(quotation, "insurer", None)
        amount = getattr(quotation, "premium", None)
        context_currency = "KES"
        context["allowed_statuses"] = {"submitted", "under_review", "more_info", "approved"}
        context["insurer_id"] = str(getattr(insurer, "id", "") or "") if direct else None
    elif kind == "dynamic":
        calculation = getattr(application, "premium_calculation", None)
        premium = getattr(calculation, "final_premium", None)
        if premium is None or Decimal(str(premium)) <= 0:
            raise PaymentError("The accepted quotation has no final premium.")
        product = (
            getattr(application, "product_version", None) or getattr(calculation, "product_version", None)
            if direct
            else None
        )
        insurer = getattr(application, "insurer", None) if direct else None
        amount = premium
        context_currency = "KES" if direct else str(getattr(calculation, "currency", "") or "").upper()
        if direct and context_currency != "KES":
            raise PaymentError("Direct insurer payments require a KES quotation.")
        context["allowed_statuses"] = {"submitted", "under_review", "approved"}
        context["insurer_id"] = str(getattr(application, "insurer_id", "") or "") if direct else None
    else:
        raise PaymentError("Unsupported payment application type.")
    context.setdefault("status", getattr(application, "status", None))
    context["amount"] = amount
    context["currency"] = context_currency
    return product, insurer, amount, context_currency


def _check_application_owner(context, actor):
    owner_id = context.get("owner_id")
    if owner_id is not None and str(owner_id) != str(getattr(actor, "id", "")):
        raise PaymentError("You can only pay for your own application.")


def _ensure_no_paid_premium(context, application):
    if not context.get("check_duplicate_premium") or application is None:
        return
    _, application_id, dynamic_application_id = _payment_application_fields(application)
    filters = {"purpose": Payment.Purpose.PREMIUM, "status": Payment.Status.SUCCEEDED}
    if application_id:
        filters["application_id"] = application_id
    elif dynamic_application_id:
        filters["dynamic_application_id"] = dynamic_application_id
    else:
        return
    if Payment.objects.filter(**filters).exists():
        raise PaymentError("This application has already been paid.")


def _validate_direct_destination(method, setting):
    destination = direct_destination_metadata(setting)["destination"]
    if method == InsurerPaymentSetting.Method.MPESA:
        if not (destination.get("paybill") or "").strip():
            raise PaymentError("M-Pesa paybill destination is not configured for this insurer.")
    elif method == InsurerPaymentSetting.Method.CARD:
        if not (destination.get("checkout_url") or "").strip():
            raise PaymentError("Card checkout destination is not configured for this insurer.")
    return destination


def _direct_destination_value(method, setting):
    destination = _validate_direct_destination(method, setting)
    if method == InsurerPaymentSetting.Method.MPESA:
        return (destination.get("paybill") or "").strip()
    if method == InsurerPaymentSetting.Method.CARD:
        return (destination.get("checkout_url") or "").strip()
    return ""


def initiate_payment(
    application,
    product,
    insurer,
    method,
    amount,
    currency,
    idempotency_key,
    caller_workflow_state,
    actor,
):
    if actor is None or not getattr(actor, "is_authenticated", True):
        raise PaymentError("An authenticated actor is required.")
    context = dict(caller_workflow_state or {})
    derived_direct = bool(context.get("direct", False))
    derived_product, derived_insurer, derived_amount, derived_currency = _derive_payment_context(
        application, context, derived_direct
    )
    if context.get("application_kind"):
        product = derived_product
        insurer = derived_insurer
        amount = derived_amount
        currency = derived_currency
        direct = derived_direct
    else:
        direct = bool(insurer) and bool(context.get("direct", True))
    _check_application_owner(context, actor)
    _workflow_state_allows(context)
    if amount is None:
        raise PaymentError("A payment amount is required.")
    amount = Decimal(str(amount))
    if amount <= 0:
        raise PaymentError("The accepted premium must be greater than zero.")
    currency = str(currency or "").upper()
    state_amount = context.get("amount")
    state_currency = context.get("currency")
    state_insurer_id = context.get("insurer_id")
    if state_amount is not None and Decimal(str(state_amount)) != amount:
        raise PaymentError("The payment amount does not match the accepted quotation.")
    if state_currency is not None and str(state_currency).upper() != currency:
        raise PaymentError("The payment currency does not match the accepted quotation.")
    if state_insurer_id is not None and str(state_insurer_id) != str(getattr(insurer, "id", "") or ""):
        raise PaymentError("The payment insurer does not match the accepted quotation.")

    application_fields, application_id, dynamic_application_id = _payment_application_fields(application)
    _ensure_no_paid_premium(context, application)
    product_fields = _payment_product_fields(product)

    setting = None
    if direct:
        setting = resolve_direct_setting(insurer, method)
        if not setting_destination_complete(setting):
            raise PaymentError("The insurer payment destination is incomplete.")
        if currency != setting.currency:
            raise PaymentError("The accepted quotation currency does not match the insurer setting.")
        if method in {InsurerPaymentSetting.Method.MPESA, InsurerPaymentSetting.Method.CARD}:
            _validate_direct_destination(method, setting)
        _check_direct_gateway(method)
    elif currency != "KES":
        raise PaymentError("Only KES payments are supported.")

    if idempotency_key:
        existing = _direct_existing_payment(
            actor,
            idempotency_key,
            setting,
            application if application_id else None,
            application if dynamic_application_id else None,
            method,
        )
        if existing:
            expected_product = next(iter(product_fields.values()), None)
            expected_product_id = getattr(expected_product, "id", None)
            actual_product_id = existing.product_id or existing.legacy_product_id
            if expected_product_id and actual_product_id != expected_product_id:
                raise PaymentError("This idempotency key has already been used for a different product.")
            return existing, False

    metadata = direct_destination_metadata(setting) if setting else {}
    payment = Payment.objects.create(
        user=actor,
        insurer=insurer if direct else None,
        payment_setting=setting,
        purpose=Payment.Purpose.PREMIUM,
        **application_fields,
        **product_fields,
        destination_snapshot=metadata.get("destination", {}),
        amount=amount,
        currency=currency,
        method=method,
        status=Payment.Status.PENDING,
        idempotency_key=idempotency_key or None,
        phone=normalize_phone(context.get("phone") or ""),
        provider=method,
        metadata=metadata,
    )
    if not (direct and method == Payment.Method.BANK):
        _apply_gateway(
            payment,
            actor,
            method,
            context.get("phone") or "",
            metadata=metadata,
            setting=setting,
            direct=direct,
        )
    return payment, True


def _redact_evidence(value):
    if isinstance(value, dict):
        redacted = {}
        for key, item in value.items():
            if SECRET_FIELD_PATTERN.search(str(key)):
                redacted[key] = "[redacted]"
            else:
                redacted[key] = _redact_evidence(item)
        return redacted
    if isinstance(value, list):
        return [_redact_evidence(item) for item in value]
    if isinstance(value, str):
        return validate_public_text(value, field="evidence")
    return value


def record_provider_reference(payment, reference, evidence=None):
    redacted = _redact_evidence(evidence or {})
    payment.provider_reference = reference or payment.provider_reference
    payment.provider_evidence = {**(payment.provider_evidence or {}), **redacted}
    payment.save(update_fields=["provider_reference", "provider_evidence"])
    return payment


def authenticate_callback(provider, request):
    if provider == Payment.Method.MPESA:
        body = request.data or {}
        stk = body.get("Body", {}).get("stkCallback", {}) if isinstance(body, dict) else {}
        checkout_id = stk.get("CheckoutRequestID", "")
        payment = Payment.objects.filter(checkout_request_id=checkout_id).select_related("payment_setting").first()
        allowed = {str(value) for value in (settings.M_PESA_ALLOWED_IPS or []) if value}
        if payment and payment.payment_setting:
            allowed.update(str(value) for value in (payment.payment_setting.callback_ip_allowlist or []) if value)
        peers = {request.META.get("REMOTE_ADDR", "")}
        if settings.M_PESA_TRUST_FORWARDED_FOR:
            forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
            if forwarded:
                peers.add(forwarded.split(",")[0].strip())
        return bool(allowed and (peers & allowed))
    if provider == Payment.Method.CARD:
        expected = settings.FLW_WEBHOOK_HASH
        provided = request.headers.get("verif-hash", "")
        return bool(expected and provided and hmac.compare_digest(provided, expected))
    return False


def handle_callback(provider, request):
    if not authenticate_callback(provider, request):
        raise PaymentError("Callback authentication failed.")
    if provider == Payment.Method.MPESA:
        return handle_stk_callback(request.data)
    if provider == Payment.Method.CARD:
        from apps.integrations.models import WebhookEvent

        payload = request.data or {}
        tx_ref = (payload.get("data") or {}).get("tx_ref") or payload.get("tx_ref")
        if not tx_ref:
            return {"status": "ignored", "applied": False}
        event, created = WebhookEvent.objects.get_or_create(
            provider="flutterwave",
            event_id=f"card:{tx_ref}",
            defaults={
                "event_type": "card_webhook",
                "payload": payload,
                "signature_valid": True,
            },
        )
        if not created and event.processed:
            return {"status": "already_processed", "applied": False}
        payment = Payment.objects.filter(reference=tx_ref, method=Payment.Method.CARD).first()
        if not payment:
            event.error = "Unknown card reference."
            event.save(update_fields=["error"])
            return {"status": "unknown", "applied": False}
        try:
            verify_card_payment(payment.id)
            event.processed = True
        except (PaymentError, GatewayError, GatewayNotConfigured) as exc:
            event.error = str(exc)
        event.processed_at = timezone.now()
        event.save()
        return {"status": "accepted", "applied": event.processed}
    raise PaymentError("Unsupported callback provider.")


def reconcile_payment(payment, reference, source):
    payment.reconciliation_reference = str(reference or "")[:120]
    payment.reconciliation_source = str(source or "")[:60]
    payment.reconciled_at = timezone.now()
    payment.save(update_fields=["reconciliation_reference", "reconciliation_source", "reconciled_at"])
    return payment


def verified_payment_evidence(payment):
    if payment.status != Payment.Status.SUCCEEDED or not payment.verified_at:
        return {}
    return {
        "payment_id": str(payment.id),
        "reference": payment.reference,
        "receipt_number": payment.receipt_number,
        "amount": str(payment.amount),
        "currency": payment.currency,
        "provider_reference": payment.provider_reference,
        "confirmation_source": payment.confirmation_source,
        "reconciliation_reference": payment.reconciliation_reference,
        "reconciliation_source": payment.reconciliation_source,
        "reconciled_at": payment.reconciled_at.isoformat() if payment.reconciled_at else None,
        "provider_evidence": payment.provider_evidence or {},
    }


def accept_insurer_payment(payment, actor, evidence=None):
    if payment.status != Payment.Status.SUCCEEDED:
        raise PaymentError("Only successful provider-confirmed payments can be accepted by the insurer.")
    if not verified_payment_evidence(payment):
        raise PaymentError("Verified payment evidence is required before insurer acceptance.")
    if not (payment.provider_evidence or {}):
        raise PaymentError("Provider evidence is required before insurer acceptance.")
    payment.verified_at = payment.verified_at or timezone.now()
    payment.verified_by = actor
    payment.confirmation_source = "insurer_acceptance"
    payment.reconciliation_reference = (payment.reconciliation_reference or payment.provider_reference)[:120]
    payment.reconciliation_source = "insurer_acceptance"
    payment.reconciled_at = payment.reconciled_at or timezone.now()
    redacted = _redact_evidence(evidence or {})
    payment.provider_evidence = {**(payment.provider_evidence or {}), **redacted}
    payment.save(
        update_fields=[
            "verified_at",
            "verified_by",
            "confirmation_source",
            "reconciliation_reference",
            "reconciliation_source",
            "reconciled_at",
            "provider_evidence",
        ]
    )
    return payment


def _check_direct_gateway(method):
    if method == Payment.Method.MPESA and not MpesaDarajaClient().configured:
        raise PaymentError("The M-Pesa gateway is not configured for direct payments.")
    if method == Payment.Method.CARD and not FlutterwaveCardGateway().configured:
        raise PaymentError("The card gateway is not configured for direct payments.")


def _direct_existing_payment(
    user, idempotency_key, setting, application=None, dynamic_application=None, method=None
):
    if not idempotency_key:
        return None
    existing = Payment.objects.filter(idempotency_key=idempotency_key).first()
    if not existing:
        return None
    if existing.user_id != user.id:
        raise PaymentError("This idempotency key has already been used.")
    expected = {
        "insurer_id": setting.insurer_id if setting else None,
        "payment_setting_id": setting.pk if setting else None,
        "method": setting.method if setting else method,
        "application_id": application.id if application else None,
        "dynamic_application_id": dynamic_application.id if dynamic_application else None,
    }
    actual = {
        "insurer_id": existing.insurer_id,
        "payment_setting_id": existing.payment_setting_id,
        "method": existing.method,
        "application_id": existing.application_id,
        "dynamic_application_id": existing.dynamic_application_id,
    }
    direct = bool(setting)
    metadata_direct = bool((existing.metadata or {}).get("direct_to_insurer"))
    if actual != expected or metadata_direct != direct:
        raise PaymentError("This idempotency key has already been used for a different payment.")
    return existing


def _create_direct_payment(user, setting, application, dynamic_application, amount, currency, phone, idempotency_key):
    existing = _direct_existing_payment(user, idempotency_key, setting, application, dynamic_application)
    if existing:
        return existing, False
    payment = Payment.objects.create(
        user=user,
        insurer=setting.insurer,
        payment_setting=setting,
        purpose=Payment.Purpose.PREMIUM,
        application=application,
        dynamic_application=dynamic_application,
        product=dynamic_application.product if dynamic_application else None,
        legacy_product=application.quotation.product if application else None,
        destination_snapshot=direct_destination_metadata(setting)["destination"],
        amount=amount,
        currency=currency,
        method=setting.method,
        status=Payment.Status.PENDING,
        idempotency_key=idempotency_key or None,
        phone=normalize_phone(phone) if phone else "",
        provider=setting.method,
        metadata=direct_destination_metadata(setting),
    )
    return payment, True


def initiate_direct_premium_payment(user, application, method, phone="", idempotency_key=None):
    return initiate_payment(
        application,
        None,
        None,
        method,
        None,
        None,
        idempotency_key,
        {
            "application_kind": "legacy",
            "direct": True,
            "owner_id": getattr(application, "customer_id", None),
            "phone": phone,
        },
        user,
    )


def initiate_direct_dynamic_premium_payment(user, application, method, phone="", idempotency_key=None):
    return initiate_payment(
        application,
        None,
        None,
        method,
        None,
        None,
        idempotency_key,
        {
            "application_kind": "dynamic",
            "direct": True,
            "owner_id": getattr(application, "customer_id", None),
            "phone": phone,
        },
        user,
    )


def initiate_premium_payment(user, application, method, phone="", idempotency_key=None):
    return initiate_payment(
        application,
        None,
        None,
        method,
        None,
        None,
        idempotency_key,
        {
            "application_kind": "legacy",
            "direct": False,
            "owner_id": getattr(application, "customer_id", None),
            "phone": phone,
        },
        user,
    )


def initiate_dynamic_premium_payment(user, application, method, phone="", idempotency_key=None):
    return initiate_payment(
        application,
        None,
        None,
        method,
        None,
        None,
        idempotency_key,
        {
            "application_kind": "dynamic",
            "direct": False,
            "owner_id": getattr(application, "customer_id", None),
            "phone": phone,
        },
        user,
    )


def _apply_gateway(payment, user, method, phone="", metadata=None, setting=None, direct=False):
    amount = payment.amount
    base_metadata = dict(metadata or {})
    destination = (base_metadata.get("destination") or {})
    insurer = (
        payment.insurer
        or getattr(getattr(payment.application, "quotation", None), "insurer", None)
        or getattr(payment.dynamic_application, "insurer", None)
        or getattr(payment.policy, "insurer", None)
        or getattr(getattr(payment.claim, "policy", None), "insurer", None)
    )
    if method == Payment.Method.MPESA:
        if setting is None and insurer is not None:
            try:
                setting = resolve_direct_setting(insurer, method)
            except PaymentError:
                setting = None
        paybill = _direct_destination_value(method, setting) if setting else ""
        if not paybill:
            raise PaymentError("M-Pesa paybill destination is not configured for this insurer.")
        client = MpesaDarajaClient()
        if client.configured:
            try:
                result = client.stk_push(
                    normalize_phone(phone),
                    int(amount),
                    payment.reference,
                    "Insurance premium",
                    paybill=paybill,
                )
                payment.status = Payment.Status.PROCESSING
                payment.checkout_request_id = result.get("CheckoutRequestID", "")
                payment.merchant_reference = result.get("MerchantRequestID", "")
                payment.metadata = {**base_metadata, "gateway": "daraja", "response": result}
                payment.save(update_fields=["status", "checkout_request_id", "merchant_reference", "metadata"])
            except (GatewayError, GatewayNotConfigured) as exc:
                payment.status = Payment.Status.FAILED
                payment.failure_reason = str(exc)[:255]
                payment.save(update_fields=["status", "failure_reason"])
                raise PaymentError(str(exc))
        elif not direct:
            payment.metadata = {
                **base_metadata,
                "gateway_configured": False,
                "instructions": (
                    "M-Pesa credentials are not configured. This payment is pending and must be "
                    "reconciled by authorised provider staff once funds are received."
                ),
                "paybill": paybill,
            }
            payment.save(update_fields=["metadata"])
    elif method == Payment.Method.BANK:
        payment.metadata = {
            **base_metadata,
            "gateway_configured": False,
            "instructions": (
                "Record the bank transfer reference after paying to the insurer collection account. "
                "An authorised staff member must verify the payment before the policy is issued."
            ),
        }
        payment.save(update_fields=["metadata"])
    elif method == Payment.Method.CARD:
        gateway = FlutterwaveCardGateway()
        if not gateway.configured:
            payment.status = Payment.Status.FAILED
            payment.failure_reason = "Card gateway is not configured. Use M-Pesa or bank transfer."
            payment.save(update_fields=["status", "failure_reason"])
            raise PaymentError(payment.failure_reason)
        if setting is None and insurer is not None:
            try:
                setting = resolve_direct_setting(insurer, method)
            except PaymentError:
                setting = None
        redirect_url = (
            _direct_destination_value(method, setting)
            if setting
            else (destination.get("checkout_url") or "").strip()
        )
        if not redirect_url:
            raise PaymentError("Card checkout destination is not configured for this insurer.")
        allowed_hosts = None
        if setting:
            allowed_hosts = []
            if setting.callback_url_hint:
                allowed_hosts.append(urlparse(setting.callback_url_hint).hostname)
            allowed_hosts.extend(host for host in settings.ALLOWED_HOSTS if host and host != "*")
            if not allowed_hosts and setting.allowlist_documented:
                allowed_hosts = [urlparse(redirect_url).hostname]
        try:
            link = gateway.initiate(
                amount=amount,
                currency=payment.currency,
                tx_ref=payment.reference,
                redirect_url=redirect_url,
                allowed_hosts=allowed_hosts,
                email=user.email,
                name=user.full_name,
                phone=normalize_phone(phone) if phone else "",
            )
            payment.status = Payment.Status.PROCESSING
            payment.metadata = {
                **base_metadata,
                "gateway": "flutterwave",
                "checkout_link": link,
                "tx_ref": payment.reference,
            }
            payment.save(update_fields=["status", "metadata"])
        except (GatewayError, GatewayNotConfigured) as exc:
            payment.status = Payment.Status.FAILED
            payment.failure_reason = str(exc)[:255]
            payment.save(update_fields=["status", "failure_reason"])
            raise PaymentError(str(exc))
    return payment


@transaction.atomic
def complete_payment(
    payment_id,
    provider_reference="",
    raw=None,
    actor=None,
    confirmation_source=None,
    reconciliation_reference=None,
    reconciliation_source=None,
):
    payment = Payment.objects.select_for_update().get(pk=payment_id)
    if payment.status == Payment.Status.SUCCEEDED:
        return payment
    if payment.status not in {Payment.Status.PENDING, Payment.Status.PROCESSING}:
        raise PaymentError("Only pending or processing payments can be completed.")
    payment.status = Payment.Status.SUCCEEDED
    payment.provider_reference = provider_reference or payment.provider_reference
    payment.verified_at = timezone.now()
    payment.verified_by = actor
    payment.receipt_number = payment.receipt_number or generate_reference("RCPT", 8)
    source = confirmation_source or ("manual_review" if actor else "provider_confirmation")
    payment.confirmation_source = source[:40]
    payment.reconciliation_reference = (reconciliation_reference or payment.provider_reference)[:120]
    payment.reconciliation_source = (reconciliation_source or source)[:60]
    payment.reconciled_at = payment.verified_at
    if raw:
        payment.provider_evidence = {**(payment.provider_evidence or {}), **raw}
    payment.save(
        update_fields=[
            "status",
            "provider_reference",
            "verified_at",
            "verified_by",
            "receipt_number",
            "confirmation_source",
            "reconciliation_reference",
            "reconciliation_source",
            "reconciled_at",
            "provider_evidence",
        ]
    )
    # Double-entry ledger: verified payment is received funds. Post only once
    # per successful transition so retries/callbacks do not double-post.
    if payment.purpose == Payment.Purpose.PREMIUM:
        from apps.finance.services import post_journal_entry

        post_journal_entry(
            reference=f"PAY-{payment.reference}",
            description=f"Premium payment received for {payment.reference}",
            lines=[
                {"account": "1000", "direction": "debit", "amount": payment.amount, "reference": payment.reference},
                {
                    "account": "2000",
                    "direction": "credit",
                    "amount": payment.amount,
                    "reference": payment.reference,
                },
            ],
            currency=payment.currency,
            posted_by=actor,
            payment=payment,
        )
    Transaction.objects.create(
        payment=payment,
        type=Transaction.Type.CHARGE,
        amount=payment.amount,
        status=Transaction.Status.SUCCEEDED,
        reference=payment.provider_reference or payment.reference,
        raw_response=raw or {},
    )
    notify(
        payment.user,
        "Payment received",
        f"Payment {payment.reference} of {payment.amount} {payment.currency} was confirmed. Receipt {payment.receipt_number}.",
        "payment",
        f"/customer/payments/{payment.id}",
    )
    return payment


@transaction.atomic
def fail_payment(payment_id, reason=""):
    payment = Payment.objects.select_for_update().get(pk=payment_id)
    if payment.status == Payment.Status.SUCCEEDED:
        raise PaymentError("A successful payment cannot be failed.")
    if payment.status == Payment.Status.FAILED:
        return payment
    if payment.status not in {Payment.Status.PENDING, Payment.Status.PROCESSING}:
        raise PaymentError("Only pending or processing payments can be failed.")
    payment.status = Payment.Status.FAILED
    payment.failure_reason = reason[:255]
    payment.save(update_fields=["status", "failure_reason"])
    Transaction.objects.create(
        payment=payment,
        type=Transaction.Type.CHARGE,
        amount=payment.amount,
        status=Transaction.Status.FAILED,
        reference=payment.provider_reference,
        raw_response={"reason": reason},
    )
    notify(payment.user, "Payment failed", f"Payment {payment.reference} failed: {reason}", "payment")
    return payment


@transaction.atomic
def create_refund(payment, amount, reason, actor, idempotency_key=None):
    from django.db.models import Sum

    if idempotency_key:
        existing = Refund.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            if existing.payment_id != payment.id:
                raise PaymentError("This idempotency key has already been used.")
            return existing
    if payment.status != Payment.Status.SUCCEEDED:
        raise PaymentError("Only successful payments can be refunded.")
    refunded = payment.refunds.filter(status=Refund.Status.COMPLETED).aggregate(total=Sum("amount"))["total"] or Decimal("0")
    if refunded + amount > payment.amount:
        raise PaymentError("Refund amount exceeds the remaining refundable balance.")
    refund = Refund.objects.create(
        payment=payment,
        amount=amount,
        reason=reason,
        status=Refund.Status.COMPLETED,
        reference=generate_reference("REF", 8),
        idempotency_key=idempotency_key or None,
        processed_by=actor,
        completed_at=timezone.now(),
    )
    # Double-entry ledger: reverse the premium receipt when refunded.
    if payment.purpose == Payment.Purpose.PREMIUM:
        from apps.finance.services import post_journal_entry

        post_journal_entry(
            reference=f"REFUND-{refund.reference}",
            description=f"Premium refund {refund.reference} for {payment.reference}",
            lines=[
                {"account": "2000", "direction": "debit", "amount": amount, "reference": refund.reference},
                {"account": "1000", "direction": "credit", "amount": amount, "reference": refund.reference},
            ],
            currency=payment.currency,
            posted_by=actor,
            payment=payment,
        )
    Transaction.objects.create(
        payment=payment,
        type=Transaction.Type.REFUND,
        amount=-amount,
        status=Transaction.Status.SUCCEEDED,
        reference=refund.reference,
        raw_response={"reason": reason},
    )
    if refunded + amount >= payment.amount:
        payment.status = Payment.Status.REFUNDED
        payment.save(update_fields=["status"])
    notify(payment.user, "Refund processed", f"A refund of {amount} was processed for {payment.reference}.", "payment")
    return refund


def gateway_status():
    client = MpesaDarajaClient()
    card = FlutterwaveCardGateway()
    return {
        "mpesa_configured": client.configured,
        "mpesa_env": client.env,
        "card_configured": card.configured,
        "bank_manual": True,
    }


def _metadata_item(items, name):
    for item in items or []:
        if isinstance(item, dict) and item.get("Name") == name:
            return item.get("Value")
    return None


def handle_stk_callback(payload):
    """Process an M-Pesa STK push callback. Idempotent via WebhookEvent.

    The authoritative confirmation is the Daraja STK query: the callback alone
    is never trusted to mark a payment successful.
    """
    from apps.integrations.models import WebhookEvent

    body = payload.get("Body", {}) if isinstance(payload, dict) else {}
    stk = body.get("stkCallback", {})
    checkout_id = stk.get("CheckoutRequestID", "")
    result_code = stk.get("ResultCode")
    metadata_items = stk.get("CallbackMetadata", {}).get("Item", []) if isinstance(stk.get("CallbackMetadata"), dict) else []
    callback_amount = _metadata_item(metadata_items, "Amount")
    event_id = f"{checkout_id}:{result_code}:{callback_amount}"

    event, created = WebhookEvent.objects.get_or_create(
        provider="mpesa",
        event_id=event_id,
        defaults={"event_type": "stk_callback", "payload": payload},
    )
    if not created and event.processed:
        return {"result_code": 0, "result_desc": "Already processed", "applied": False}

    client = MpesaDarajaClient()
    if not client.configured:
        event.error = "M-Pesa gateway not configured; callback logged but not applied."
        event.save(update_fields=["error"])
        return {"result_code": 0, "result_desc": "Logged for manual reconciliation", "applied": False}

    payment = Payment.objects.filter(checkout_request_id=checkout_id).first()
    if not payment:
        event.error = "Unknown checkout request id."
        event.save(update_fields=["error"])
        return {"result_code": 0, "result_desc": "Unknown payment", "applied": False}

    if callback_amount is not None and Decimal(str(callback_amount)) != payment.amount:
        event.error = "Callback amount does not match the initiated payment."
        event.save(update_fields=["error"])
        return {"result_code": 0, "result_desc": "Amount mismatch", "applied": False}

    try:
        query = client.query(checkout_id)
    except GatewayError as exc:
        event.error = str(exc)
        event.save(update_fields=["error"])
        return {"result_code": 0, "result_desc": "Pending verification", "applied": False}

    query_amount = query.get("Amount")
    if query_amount is not None and Decimal(str(query_amount)) != payment.amount:
        event.error = "Verified gateway amount does not match the initiated payment."
        event.save(update_fields=["error"])
        return {"result_code": 0, "result_desc": "Amount mismatch", "applied": False}

    receipt = _metadata_item(metadata_items, "MpesaReceiptNumber") or query.get("MpesaReceiptNumber", "")
    try:
        if str(query.get("ResultCode")) == "0":
            complete_payment(
                payment.id,
                provider_reference=receipt,
                raw={"callback": payload, "query": query},
                confirmation_source="daraja_query",
                reconciliation_reference=receipt,
                reconciliation_source="daraja_query",
            )
        else:
            fail_payment(payment.id, stk.get("ResultDesc", "Payment failed"))
        event.processed = True
    except PaymentError as exc:
        event.error = str(exc)

    event.processed_at = timezone.now()
    event.save()
    return {"result_code": 0, "result_desc": "Accepted", "applied": True}


@transaction.atomic
def verify_card_payment(payment_id):
    """Authoritatively confirm a card payment via Flutterwave."""
    payment = Payment.objects.select_for_update().get(pk=payment_id)
    gateway = FlutterwaveCardGateway()
    if not gateway.configured:
        return payment
    tx_ref = (payment.metadata or {}).get("tx_ref") or payment.reference
    result = gateway.verify(tx_ref)
    data = result.get("data") or {}
    status = data.get("status")
    amount = data.get("amount")
    currency = data.get("currency")
    if status == "successful":
        if amount is None or Decimal(str(amount)) != payment.amount:
            raise PaymentError("Verified gateway amount does not match the initiated payment.")
        if currency and str(currency).upper() != payment.currency.upper():
            raise PaymentError("Verified gateway currency does not match the initiated payment.")
        complete_payment(
            payment.id,
            provider_reference=data.get("flw_ref", ""),
            raw=result,
            confirmation_source="flutterwave_verify",
            reconciliation_reference=data.get("flw_ref", ""),
            reconciliation_source="flutterwave_verify",
        )
    elif status in {"failed", "cancelled"}:
        fail_payment(payment.id, data.get("processor_response", "Card payment failed"))
    return payment
