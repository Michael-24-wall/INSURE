import hashlib

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.audit.services import log_action
from apps.broker_network.models import InsurerBrokerAppointment
from apps.broker_network.services import assert_broker_can_operate, expire_due_appointments
from apps.notifications.services import notify
from apps.organizations.models import Organization

from .models import (
    AttributionChangeRequest,
    AttributionHistory,
    BrokerReferralCode,
    CustomerAttribution,
    CustomerReferral,
    REFERRAL_CONSENT_VERSION,
    ReferralValidationAttempt,
)


GENERIC_REFERRAL_ERROR = "Referral information is invalid or no longer active."


def hash_identifier(value):
    raw = f"{settings.SECRET_KEY}:{value or ''}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def record_validation_attempt(request, raw_code, reason, endpoint="registration"):
    value = raw_code or ""
    ip = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip() if request else ""
    ip = ip or (request.META.get("REMOTE_ADDR", "") if request else "")
    return ReferralValidationAttempt.objects.create(
        code_fingerprint=hash_identifier(value.strip().lower()),
        reason=str(reason)[:60],
        endpoint=endpoint[:80],
    )


def _fail_referral(request, raw_code, reason, endpoint):
    record_validation_attempt(request, raw_code, reason, endpoint)
    raise ValidationError(GENERIC_REFERRAL_ERROR)


def validate_referral_code(raw_code, insurer=None, request=None, endpoint="registration"):
    code_value = str(raw_code or "").strip()
    if not code_value:
        _fail_referral(request, code_value, "missing_code", endpoint)

    try:
        code = BrokerReferralCode.objects.select_related(
            "broker", "broker__user", "insurer", "insurer__organization"
        ).get(code=code_value)
    except BrokerReferralCode.DoesNotExist:
        _fail_referral(request, code_value, "not_found", endpoint)

    if not code.is_usable:
        _fail_referral(request, code_value, "code_inactive", endpoint)
    if insurer is not None and str(insurer.id if hasattr(insurer, "id") else insurer) != str(code.insurer_id):
        _fail_referral(request, code_value, "insurer_mismatch", endpoint)

    try:
        assert_broker_can_operate(code.broker)
    except (PermissionDenied, ValidationError):
        _fail_referral(request, code_value, "broker_ineligible", endpoint)

    if not code.insurer.is_active or code.insurer.organization.status != Organization.Status.VERIFIED:
        _fail_referral(request, code_value, "insurer_ineligible", endpoint)

    expire_due_appointments()
    appointment = next(
        (
            item
            for item in InsurerBrokerAppointment.objects.filter(
                broker=code.broker,
                insurer=code.insurer,
                status=InsurerBrokerAppointment.Status.ACTIVE,
            )
            if item.can_create_referrals
        ),
        None,
    )
    if appointment is None:
        _fail_referral(request, code_value, "appointment_ineligible", endpoint)

    return code, appointment


@transaction.atomic
def create_broker_referral_code(broker, insurer, actor, label="", expires_at=None):
    assert_broker_can_operate(broker)
    if not insurer.is_active or insurer.organization.status != Organization.Status.VERIFIED:
        raise ValidationError("This insurer is not available for broker referrals.")
    if expires_at and expires_at <= timezone.now():
        raise ValidationError("Referral code expiry must be in the future.")

    appointment = next(
        (
            item
            for item in InsurerBrokerAppointment.objects.filter(
                broker=broker,
                insurer=insurer,
                status=InsurerBrokerAppointment.Status.ACTIVE,
            )
            if item.can_create_referrals
        ),
        None,
    )
    if appointment is None:
        raise PermissionDenied("An active appointment with this insurer is required to create referrals.")
    if BrokerReferralCode.objects.filter(
        broker=broker, insurer=insurer, status=BrokerReferralCode.Status.ACTIVE
    ).exists():
        raise ValidationError("An active referral code already exists for this insurer. Rotate or disable it first.")

    code = BrokerReferralCode.objects.create(
        broker=broker,
        insurer=insurer,
        label=label or "",
        expires_at=expires_at,
        created_by=actor,
    )
    log_action(actor, "BROKER_REFERRAL_CODE_CREATED", entity=code, changes={"insurer": str(insurer.id)})
    return code


@transaction.atomic
def rotate_referral_code(code, actor):
    code.code = f"REF-{hash_identifier(f'{code.id}:{timezone.now().timestamp()}')[:24].upper()}"
    code.status = BrokerReferralCode.Status.ACTIVE
    if code.expires_at and code.expires_at <= timezone.now():
        code.expires_at = None
    code.save(update_fields=["code", "status", "expires_at", "updated_at"])
    log_action(actor, "BROKER_REFERRAL_CODE_ROTATED", entity=code)
    return code


@transaction.atomic
def set_referral_code_status(code, status_value, actor):
    code.status = status_value
    code.save(update_fields=["status", "updated_at"])
    log_action(actor, "BROKER_REFERRAL_CODE_STATUS_CHANGED", entity=code, changes={"status": status_value})
    return code


def _consent_fields(consent):
    return {
        "consent_granted": bool(consent.get("granted")),
        "consent_method": consent.get("method", "digital_registration"),
        "consent_text": consent.get("text", ""),
        "consent_reference": consent.get("reference", ""),
        "consent_at": timezone.now() if consent.get("granted") else None,
    }


def create_customer_referral(customer, raw_code, consent, request=None, insurer=None, endpoint="registration"):
    code, appointment = validate_referral_code(raw_code, insurer=insurer, request=request, endpoint=endpoint)
    if not consent.get("granted"):
        _fail_referral(request, raw_code, "consent_not_granted", endpoint)
    return _create_customer_referral(customer, code, appointment, _consent_fields(consent))


@transaction.atomic
def _create_customer_referral(customer, code, appointment, fields):
    referral = CustomerReferral.objects.create(
        code=code,
        code_value=code.code,
        broker=code.broker,
        insurer=code.insurer,
        appointment=appointment,
        customer=customer,
        source=CustomerReferral.Source.REFERRAL_CODE,
        status=CustomerReferral.Status.ACTIVE,
        **fields,
    )
    attribution = CustomerAttribution.objects.create(
        customer=customer,
        broker=code.broker,
        insurer=code.insurer,
        referral=referral,
        source=CustomerAttribution.Source.REFERRAL_CODE,
        status=CustomerAttribution.Status.ACTIVE,
        consent_version=REFERRAL_CONSENT_VERSION,
        attributed_by_process="public_customer_registration",
        reason="Customer confirmed broker association during registration.",
        **{key: value for key, value in fields.items() if key != "consent_reference"},
    )
    code.last_used_at = timezone.now()
    code.save(update_fields=["last_used_at", "updated_at"])

    log_action(
        customer,
        "CUSTOMER_ATTRIBUTION_CREATED",
        entity=attribution,
        changes={
            "broker": str(code.broker_id),
            "insurer": str(code.insurer_id),
            "referral": str(referral.reference),
            "source": attribution.source,
        },
    )
    notify(
        customer,
        "Broker association recorded",
        f"{code.broker.display_name} is associated with your registration for {code.insurer.display_name}.",
        "account",
        "/app",
    )
    notify(
        code.broker.user,
        "New customer referral",
        f"Customer {customer.full_name} registered with your referral for {code.insurer.display_name}.",
        "system",
        "/broker/referrals",
    )
    return referral, attribution


def create_pending_referral_for_change(customer, raw_code, request=None):
    code, appointment = validate_referral_code(
        raw_code, request=request, endpoint="attribution-change-request"
    )
    return _create_pending_referral(customer, code, appointment)


@transaction.atomic
def _create_pending_referral(customer, code, appointment):
    referral = CustomerReferral.objects.create(
        code=code,
        code_value=code.code,
        broker=code.broker,
        insurer=code.insurer,
        appointment=appointment,
        customer=customer,
        source=CustomerReferral.Source.CHANGE_REQUEST,
        status=CustomerReferral.Status.PENDING_REVIEW,
        notes="Pending outcome of customer attribution change request.",
    )
    log_action(customer, "CUSTOMER_REFERRAL_CHANGE_PENDING", entity=referral)
    return referral


def _attribution_history(attribution, actor, from_status, reason=""):
    AttributionHistory.objects.create(
        attribution=attribution,
        from_status=from_status,
        to_status=attribution.status,
        changed_by=actor,
        reason=reason,
    )


@transaction.atomic
def review_change_request(change_request, actor, approved, notes=""):
    if change_request.status != AttributionChangeRequest.Status.PENDING:
        raise ValidationError("This change request has already been reviewed.")
    if not change_request.customer_confirmed:
        raise ValidationError("Customer confirmation is required before review.")

    attribution = change_request.attribution
    from_status = attribution.status
    replacement = None

    if approved:
        if change_request.action == AttributionChangeRequest.Action.REVOKE:
            attribution.status = CustomerAttribution.Status.REVOKED
            attribution.reviewed_by = actor
            attribution.reason = notes or "Customer-attributed broker relationship removed after review."
            attribution.save(update_fields=["status", "reviewed_by", "reason", "updated_at"])
        else:
            new_referral = change_request.new_referral
            if new_referral is None or new_referral.status != CustomerReferral.Status.PENDING_REVIEW:
                raise ValidationError("A valid pending replacement referral is required.")
            attribution.status = CustomerAttribution.Status.SUPERSEDED
            attribution.reviewed_by = actor
            attribution.reason = notes or "Superseded by approved customer change request."
            attribution.save(update_fields=["status", "reviewed_by", "reason", "updated_at"])
            new_referral.status = CustomerReferral.Status.ACTIVE
            new_referral.save(update_fields=["status", "updated_at"])
            replacement = CustomerAttribution.objects.create(
                customer=change_request.customer,
                broker=new_referral.broker,
                insurer=new_referral.insurer,
                referral=new_referral,
                source=CustomerAttribution.Source.CHANGE_REQUEST,
                status=CustomerAttribution.Status.ACTIVE,
                consent_granted=new_referral.consent_granted,
                consent_method=new_referral.consent_method,
                consent_text=new_referral.consent_text,
                consent_version=REFERRAL_CONSENT_VERSION,
                consent_at=new_referral.consent_at or timezone.now(),
                attributed_at=timezone.now(),
                attributed_by_process="customer_change_request_review",
                reason=notes or "Approved customer attribution change request.",
                reviewed_by=actor,
            )
            _attribution_history(replacement, actor, "", replacement.reason)
    else:
        if change_request.new_referral_id:
            new_referral = change_request.new_referral
            new_referral.status = CustomerReferral.Status.REJECTED
            new_referral.save(update_fields=["status", "updated_at"])

    _attribution_history(attribution, actor, from_status, notes or change_request.reason)

    change_request.status = (
        AttributionChangeRequest.Status.APPROVED if approved else AttributionChangeRequest.Status.REJECTED
    )
    change_request.reviewed_by = actor
    change_request.reviewed_at = timezone.now()
    change_request.review_notes = notes
    change_request.save(
        update_fields=["status", "reviewed_by", "reviewed_at", "review_notes", "updated_at"]
    )

    log_action(
        actor,
        "CUSTOMER_ATTRIBUTION_CHANGE_APPROVED" if approved else "CUSTOMER_ATTRIBUTION_CHANGE_REJECTED",
        entity=change_request,
        changes={
            "customer": str(change_request.customer_id),
            "action": change_request.action,
            "replacement": str(replacement.id) if replacement else None,
        },
    )
    notify(
        change_request.customer,
        "Broker attribution request reviewed",
        f"Your attribution change request {change_request.reference} was {change_request.status}.",
        "account",
        "/app",
    )
    return change_request


@transaction.atomic
def withdraw_change_request(change_request, actor):
    if change_request.status != AttributionChangeRequest.Status.PENDING:
        raise ValidationError("Only pending change requests can be withdrawn.")
    if change_request.customer_id != actor.id:
        raise PermissionDenied("Only the customer can withdraw this request.")
    change_request.status = AttributionChangeRequest.Status.WITHDRAWN
    change_request.save(update_fields=["status", "updated_at"])
    if change_request.new_referral_id:
        change_request.new_referral.status = CustomerReferral.Status.EXPIRED
        change_request.new_referral.save(update_fields=["status", "updated_at"])
    log_action(actor, "CUSTOMER_ATTRIBUTION_CHANGE_WITHDRAWN", entity=change_request)
    return change_request


def record_workflow_attribution(quotation_request=None, application=None):
    from .models import WorkflowAttribution

    if application is not None:
        customer = application.customer
        insurer = application.quotation.insurer
        lookup = {"application": application}
    elif quotation_request is not None:
        customer = quotation_request.customer
        insurer = quotation_request.insurer
        lookup = {"quotation_request": quotation_request}
    else:
        raise ValidationError("A quotation request or application is required.")

    attribution = (
        CustomerAttribution.objects.filter(
            customer=customer,
            insurer=insurer,
            status=CustomerAttribution.Status.ACTIVE,
        )
        .select_related("broker", "referral")
        .first()
        if insurer is not None
        else None
    )

    values = {
        "customer": customer,
        "insurer": insurer,
        "source": (
            WorkflowAttribution.Source.BROKER_REFERRAL if attribution else WorkflowAttribution.Source.DIRECT
        ),
        "referral_source": attribution.source if attribution else "direct",
        "referral": attribution.referral if attribution else None,
        "attribution": attribution,
        "broker": attribution.broker if attribution else None,
        "attributed_at": attribution.attributed_at if attribution else timezone.now(),
        "consent_reference": f"attribution:{attribution.reference}" if attribution else "",
    }
    record, _ = WorkflowAttribution.objects.update_or_create(defaults=values, **lookup)
    return record


def broker_referral_counts(broker):
    referrals = CustomerReferral.objects.filter(broker=broker)
    return {
        "referral_codes": BrokerReferralCode.objects.filter(broker=broker).count(),
        "active_codes": BrokerReferralCode.objects.filter(
            broker=broker, status=BrokerReferralCode.Status.ACTIVE
        ).count(),
        "total_referrals": referrals.count(),
        "active_referrals": referrals.filter(status=CustomerReferral.Status.ACTIVE).count(),
        "active_attributions": CustomerAttribution.objects.filter(
            broker=broker, status=CustomerAttribution.Status.ACTIVE
        ).count(),
        "pending_change_requests": AttributionChangeRequest.objects.filter(
            attribution__broker=broker, status=AttributionChangeRequest.Status.PENDING
        ).count(),
    }
