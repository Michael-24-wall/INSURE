import re
import uuid

from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone
from django.utils.text import slugify
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.audit.services import log_action
from apps.broker_network.models import BrokerProfile, InsurerBrokerAppointment
from apps.broker_network.services import assert_broker_can_operate
from apps.insurance.marketplace import active_deals, published_products
from apps.product_catalog.services import public_products_queryset

from .models import (
    BrokerContent,
    BrokerContentModerationEvent,
    BrokerContentVersion,
    ContentEnquiry,
    ContentReport,
    ContentTakedown,
    CustomerFollowedPublisher,
    CustomerSavedContent,
)

PROHIBITED_CLAIM_PATTERNS = [
    (re.compile(r"\bguarantee(?:d|s|ing)?\b", re.I), "guaranteed outcome claim"),
    (re.compile(r"\b100\s*%(?:\s*(?:coverage|covered|safe|secure|risk[- ]?free))?\b", re.I), "100% claim"),
    (re.compile(r"\bno exclusions\b", re.I), "no exclusions claim"),
    (re.compile(r"\bcheapest\b", re.I), "cheapest claim"),
    (re.compile(r"\bbest\b", re.I), "best claim"),
    (re.compile(r"\blicensed\b", re.I), "licensed claim"),
    (re.compile(r"\bauthori[sz]ed\b", re.I), "authorised claim"),
    (re.compile(r"\bregulator[- ]?(?:endorsed|approved)\b", re.I), "regulator endorsement claim"),
]

MATERIAL_FIELDS = (
    "title",
    "summary",
    "body",
    "content_type",
    "insurer",
    "product",
    "deal",
    "catalog_product",
    "effective_from",
    "effective_to",
)

TRANSITIONS = {
    "submit": {"from": {"draft", "information_required", "rejected", "withdrawn"}, "to": "submitted"},
    "withdraw": {
        "from": {
            "draft",
            "submitted",
            "under_review",
            "information_required",
            "rejected",
            "approved",
            "published",
            "suspended",
        },
        "to": "withdrawn",
    },
    "start_review": {"from": {"submitted"}, "to": "under_review"},
    "request_information": {"from": {"submitted", "under_review"}, "to": "information_required"},
    "approve": {"from": {"submitted", "under_review"}, "to": "approved"},
    "publish": {"from": {"approved"}, "to": "published"},
    "reject": {
        "from": {"submitted", "under_review", "information_required", "approved"},
        "to": "rejected",
    },
    "suspend": {"from": {"published"}, "to": "suspended"},
    "expire": {"from": {"published", "approved"}, "to": "expired"},
    "take_down": {"from": {"published", "approved", "suspended", "under_review"}, "to": "taken_down"},
    "restore": {"from": {"taken_down", "suspended"}, "to": "published"},
}


def generate_content_slug(title):
    base = slugify(title)[:180] or "broker-content"
    return f"{base}-{uuid.uuid4().hex[:10]}"


def assess_content_risk(title, summary, body):
    text = f"{title or ''}\n{summary or ''}\n{body or ''}"
    reasons = [label for pattern, label in PROHIBITED_CLAIM_PATTERNS if pattern.search(text)]
    return (bool(reasons), reasons)


def validate_content_text(title, summary, body):
    if not isinstance(title, str) or len(title.strip()) < 5:
        raise ValidationError("Title must be at least 5 characters long.")
    if not isinstance(summary, str) or len(summary.strip()) < 10:
        raise ValidationError("Summary must be at least 10 characters long.")
    if not isinstance(body, str) or len(body.strip()) < 20:
        raise ValidationError("Body must be at least 20 characters long.")
    if len(title) > 180 or len(summary) > 2000 or len(body) > 30000:
        raise ValidationError("Content exceeds the maximum allowed length.")


def validate_content_dates(effective_from, effective_to):
    if effective_from and effective_to and effective_to < effective_from:
        raise ValidationError("effective_to cannot be earlier than effective_from.")


def validate_link_context(values, broker):
    insurer = values.get("insurer")
    product = values.get("product")
    deal = values.get("deal")
    catalog_product = values.get("catalog_product")
    linked = [item for item in (product, deal, catalog_product) if item is not None]
    if len(linked) > 1:
        raise ValidationError("Only one linked offer can be assigned to content.")

    if product is not None and not published_products().filter(pk=product.pk).exists():
        raise ValidationError("Linked product is not publicly available.")
    if deal is not None and not active_deals().filter(pk=deal.pk).exists():
        raise ValidationError("Linked deal is not publicly available.")
    if catalog_product is not None and not public_products_queryset().filter(pk=catalog_product.pk).exists():
        raise ValidationError("Linked catalog product is not publicly available.")

    if insurer is None:
        insurer = next((item.insurer for item in linked if getattr(item, "insurer_id", None)), None)
    for item in linked:
        item_insurer = getattr(item, "insurer_id", None)
        if item_insurer and insurer and item_insurer != insurer.pk:
            raise ValidationError("Linked offer must belong to the selected insurer.")

    if insurer is None and not linked:
        return False, None

    eligible = False
    if insurer is not None:
        today = timezone.localdate()
        for appointment in InsurerBrokerAppointment.objects.filter(
            broker=broker,
            insurer=insurer,
            status=InsurerBrokerAppointment.Status.ACTIVE,
        ):
            if appointment.expires_at and appointment.expires_at < today:
                continue
            if appointment.effective_from and appointment.effective_from > today:
                continue
            if appointment.can_create_referrals:
                eligible = True
                break
    if not eligible:
        return True, insurer
    return False, insurer


def build_content_snapshot(content):
    return {
        "title": content.title,
        "summary": content.summary,
        "body": content.body,
        "content_type": content.content_type,
        "status": content.status,
        "insurer_id": str(content.insurer_id) if content.insurer_id else None,
        "product_id": str(content.product_id) if content.product_id else None,
        "deal_id": str(content.deal_id) if content.deal_id else None,
        "catalog_product_id": str(content.catalog_product_id) if content.catalog_product_id else None,
        "effective_from": content.effective_from.isoformat() if content.effective_from else None,
        "effective_to": content.effective_to.isoformat() if content.effective_to else None,
        "risk_level": content.risk_level,
        "risk_reasons": content.risk_reasons,
        "version": content.version,
    }


def record_content_version(content, actor=None, change_summary=""):
    next_version = (content.versions.aggregate(Max("version_number"))["version_number__max"] or 0) + 1
    version = BrokerContentVersion.objects.create(
        content=content,
        version_number=next_version,
        status=content.status,
        snapshot=build_content_snapshot(content),
        change_summary=change_summary,
        actor=actor,
        published_at=content.published_at,
    )
    if content.version < next_version:
        content.version = next_version
        content.save(update_fields=["version", "updated_at"])
    return version


def record_content_event(content, action, actor, from_status="", to_status="", reason="", request=None):
    event = BrokerContentModerationEvent.objects.create(
        content=content,
        action=action,
        from_status=from_status,
        to_status=to_status or content.status,
        reason=reason,
        actor=actor,
    )
    log_action(
        actor,
        f"broker_content.{action}",
        entity=content,
        changes={"from_status": from_status, "to_status": to_status or content.status, "reason": reason},
        request=request,
    )
    return event


def public_content_queryset():
    today = timezone.localdate()
    return (
        BrokerContent.objects.filter(
            status=BrokerContent.Status.PUBLISHED,
            is_active=True,
            taken_down_at__isnull=True,
            broker__status=BrokerProfile.Status.VERIFIED,
            broker__user__is_active=True,
        )
        .filter(Q(effective_from__isnull=True) | Q(effective_from__lte=today))
        .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=today))
        .filter(Q(broker__license_expiry_date__isnull=True) | Q(broker__license_expiry_date__gte=today))
        .filter(Q(product__isnull=True) | Q(product__pk__in=published_products().values("pk")))
        .filter(Q(deal__isnull=True) | Q(deal__pk__in=active_deals().values("pk")))
        .filter(
            Q(catalog_product__isnull=True)
            | Q(catalog_product__pk__in=public_products_queryset().values("pk"))
        )
        .select_related(
            "broker",
            "broker__organization",
            "insurer",
            "insurer__organization",
            "product",
            "deal",
            "catalog_product",
        )
    )


def assert_public_content(content):
    if not content or not public_content_queryset().filter(pk=content.pk).exists():
        raise ValidationError("Content is not publicly available.")


def assert_content_owner(broker, content):
    if content.broker_id != broker.pk:
        raise PermissionDenied("Only the owning broker can manage this content.")


@transaction.atomic
def create_content(broker, actor, values, request=None):
    assert_broker_can_operate(broker)
    validate_content_text(values.get("title"), values.get("summary"), values.get("body"))
    validate_content_dates(values.get("effective_from"), values.get("effective_to"))
    high_risk, reasons = assess_content_risk(values.get("title"), values.get("summary"), values.get("body"))
    needs_review, insurer = validate_link_context(values, broker)
    if needs_review:
        high_risk = True
        reasons = list(reasons) + ["offer-linked content requires an active appointment"]
    values = dict(values)
    values.pop("internal_notes", None)
    values.pop("insurer", None)
    status = BrokerContent.Status.UNDER_REVIEW if high_risk else BrokerContent.Status.PUBLISHED
    now = timezone.now()
    content = BrokerContent.objects.create(
        broker=broker,
        slug=generate_content_slug(values.get("title", "")),
        status=status,
        is_active=status == BrokerContent.Status.PUBLISHED,
        risk_level=BrokerContent.RiskLevel.HIGH if high_risk else BrokerContent.RiskLevel.LOW,
        risk_reasons=reasons,
        insurer=insurer,
        published_at=now if status == BrokerContent.Status.PUBLISHED else None,
        created_by=actor,
        updated_by=actor,
        **values,
    )
    record_content_version(content, actor=actor, change_summary="Content created")
    record_content_event(
        content,
        "created",
        actor,
        to_status=content.status,
        reason="High-risk content requires review" if high_risk else "Content created",
        request=request,
    )
    return content


@transaction.atomic
def update_content(content, broker, actor, values, request=None):
    assert_broker_can_operate(broker)
    assert_content_owner(broker, content)
    values = dict(values)
    values.pop("internal_notes", None)
    material = any(
        field in values and _identity(_field_value(content, field)) != _identity(values[field])
        for field in MATERIAL_FIELDS
    )
    for field, value in values.items():
        setattr(content, field, value)
    validate_content_text(content.title, content.summary, content.body)
    validate_content_dates(content.effective_from, content.effective_to)

    from_status = content.status
    reasons = []
    if material:
        high_risk, reasons = assess_content_risk(content.title, content.summary, content.body)
        needs_review, insurer = validate_link_context(
            {
                "insurer": content.insurer,
                "product": content.product,
                "deal": content.deal,
                "catalog_product": content.catalog_product,
            },
            broker,
        )
        if needs_review:
            high_risk = True
            reasons = list(reasons) + ["offer-linked content requires an active appointment"]
        content.insurer = insurer
        content.risk_level = BrokerContent.RiskLevel.HIGH if high_risk else BrokerContent.RiskLevel.LOW
        content.risk_reasons = reasons
        if from_status in {BrokerContent.Status.PUBLISHED, BrokerContent.Status.APPROVED}:
            content.status = BrokerContent.Status.UNDER_REVIEW
            content.is_active = False
    content.updated_by = actor
    content.save()
    record_content_version(
        content,
        actor=actor,
        change_summary="Material content updated" if material else "Content metadata updated",
    )
    record_content_event(
        content,
        "material_edit" if material else "updated",
        actor,
        from_status=from_status,
        to_status=content.status,
        reason=("Material edit returned content to review" if content.status != from_status else "Content updated"),
        request=request,
    )
    return content


def _identity(value):
    return value.pk if hasattr(value, "pk") else value


def _field_value(content, field):
    if field in {"insurer", "product", "deal", "catalog_product"}:
        return getattr(content, f"{field}_id", None)
    value = getattr(content, field, None)
    return _identity(value)


@transaction.atomic
def submit_content(content, broker, actor, request=None):
    assert_broker_can_operate(broker)
    assert_content_owner(broker, content)
    rule = TRANSITIONS["submit"]
    if content.status not in rule["from"]:
        raise ValidationError(f"Cannot submit content in {content.status} status.")
    from_status = content.status
    high_risk, reasons = assess_content_risk(content.title, content.summary, content.body)
    needs_review, insurer = validate_link_context(
        {
            "insurer": content.insurer,
            "product": content.product,
            "deal": content.deal,
            "catalog_product": content.catalog_product,
        },
        broker,
    )
    if needs_review:
        high_risk = True
        reasons = list(reasons) + ["offer-linked content requires an active appointment"]
    content.insurer = insurer
    content.risk_level = BrokerContent.RiskLevel.HIGH if high_risk else BrokerContent.RiskLevel.LOW
    content.risk_reasons = reasons
    content.status = BrokerContent.Status.UNDER_REVIEW if high_risk else rule["to"]
    content.is_active = False
    content.submitted_at = timezone.now()
    content.rejection_reason = ""
    content.save()
    record_content_version(content, actor=actor, change_summary="Content submitted")
    record_content_event(content, "submit", actor, from_status=from_status, request=request)
    return content


@transaction.atomic
def withdraw_content(content, broker, actor, request=None):
    assert_broker_can_operate(broker)
    assert_content_owner(broker, content)
    return transition_content(content, "withdraw", actor, request=request)


def assert_content_moderator(actor, content):
    from apps.common.models import is_platform_admin

    if not is_platform_admin(actor):
        raise PermissionDenied("Only platform moderators can perform this action.")
    if BrokerProfile.objects.filter(user=actor).exists() or content.broker.user_id == actor.id:
        raise PermissionDenied("Brokers cannot moderate their own content.")


@transaction.atomic
def transition_content(content, action, actor, reason="", report=None, request=None):
    rule = TRANSITIONS.get(action)
    if not rule:
        raise ValidationError(f"Unsupported content action: {action}")
    from_status = content.status
    if from_status not in rule["from"]:
        raise ValidationError(f"Cannot {action} content in {from_status} status.")
    if action in {"reject", "request_information", "take_down"} and not reason:
        raise ValidationError("A reason is required for this action.")
    if action in {"publish", "restore"} and not content.is_date_valid:
        raise ValidationError("Content cannot be published outside its effective date range.")
    if action in {"publish", "restore"} and content.is_offer_linked:
        needs_review, _ = validate_link_context(
            {
                "insurer": content.insurer,
                "product": content.product,
                "deal": content.deal,
                "catalog_product": content.catalog_product,
            },
            content.broker,
        )
        if needs_review:
            raise ValidationError("Linked content requires an active insurer appointment before publication.")

    now = timezone.now()
    content.status = rule["to"]
    content.is_active = action in {"publish", "restore"}
    if action == "submit":
        content.submitted_at = now
        content.rejection_reason = ""
    elif action == "start_review":
        content.reviewed_at = now
        content.reviewed_by = actor
    elif action == "request_information":
        content.reviewed_at = now
        content.reviewed_by = actor
        content.rejection_reason = reason
    elif action == "approve":
        content.reviewed_at = now
        content.reviewed_by = actor
        content.approved_at = now
        content.approved_by = actor
        content.rejection_reason = ""
    elif action == "publish":
        content.published_at = now
        content.rejection_reason = ""
    elif action == "reject":
        content.rejection_reason = reason
        content.reviewed_at = now
        content.reviewed_by = actor
    elif action == "suspend":
        content.rejection_reason = reason
    elif action == "expire":
        content.rejection_reason = reason or "Content expired"
    elif action == "take_down":
        content.taken_down_at = now
        content.rejection_reason = reason
        ContentTakedown.objects.create(
            content=content,
            report=report,
            reason=reason,
            actor=actor,
        )
        log_action(
            actor,
            "broker_content.takedown_created",
            entity=content,
            changes={"reason": reason, "report_id": str(report.pk) if report else None},
            request=request,
        )
    elif action == "restore":
        content.taken_down_at = None
        content.published_at = now
        content.rejection_reason = ""
    elif action == "withdraw":
        content.rejection_reason = reason
    content.save()
    record_content_version(content, actor=actor, change_summary=reason or f"Status changed to {content.status}")
    record_content_event(
        content,
        action,
        actor,
        from_status=from_status,
        to_status=content.status,
        reason=reason,
        request=request,
    )
    return content


@transaction.atomic
def create_report(content, reporter, reason, details="", request=None):
    assert_public_content(content)
    report, created = ContentReport.objects.get_or_create(
        content=content,
        reporter=reporter,
        defaults={"reason": reason, "details": details},
    )
    if created:
        log_action(
            reporter,
            "broker_content.report_created",
            entity=report,
            changes={
                "content_id": str(content.pk),
                "broker_id": str(content.broker_id),
                "reason": reason,
            },
            request=request,
        )
        record_content_analytics("content_report", content, request=request, user=reporter)
    return report, created


@transaction.atomic
def review_report(report, actor, action, notes="", request=None):
    if action not in {"review", "dismiss"}:
        raise ValidationError("Unsupported report action.")
    if report.status == ContentReport.Status.DISMISSED:
        raise ValidationError("Dismissed reports cannot be changed.")
    from_status = report.status
    report.status = (
        ContentReport.Status.UNDER_REVIEW if action == "review" else ContentReport.Status.DISMISSED
    )
    report.reviewed_by = actor
    report.reviewed_at = timezone.now()
    report.review_notes = notes
    report.save()
    log_action(
        actor,
        f"broker_content.report_{action}",
        entity=report,
        changes={
            "from_status": from_status,
            "to_status": report.status,
            "notes": notes,
            "content_id": str(report.content_id),
        },
        request=request,
    )
    return report


@transaction.atomic
def create_enquiry(customer, content, subject, message, request=None):
    assert_public_content(content)
    enquiry = ContentEnquiry.objects.create(
        customer=customer,
        content=content,
        broker=content.broker,
        insurer=content.insurer or content.linked_insurer,
        subject=subject,
        message=message,
    )
    log_action(
        customer,
        "broker_content.enquiry_created",
        entity=enquiry,
        changes={"content_id": str(content.pk), "broker_id": str(content.broker_id)},
        request=request,
    )
    record_content_analytics(
        "content_enquiry",
        content,
        request=request,
        user=customer,
        metadata={"has_subject": bool(subject)},
    )
    return enquiry


@transaction.atomic
def save_content(customer, content, request=None):
    assert_public_content(content)
    saved, created = CustomerSavedContent.objects.get_or_create(customer=customer, content=content)
    if created:
        record_content_analytics("content_save", content, request=request, user=customer)
    return saved, created


@transaction.atomic
def follow_publisher(customer, broker, request=None):
    if not BrokerContent.objects.filter(
        broker=broker,
        pk__in=public_content_queryset().values("pk"),
    ).exists():
        raise ValidationError("This publisher has no public content to follow.")
    followed, created = CustomerFollowedPublisher.objects.get_or_create(customer=customer, broker=broker)
    if created:
        record_content_analytics(
            "content_follow",
            BrokerContent.objects.filter(broker=broker, pk__in=public_content_queryset().values("pk")).first(),
            request=request,
            user=customer,
            metadata={"publisher_id": str(broker.pk)},
        )
    return followed, created


def record_content_analytics(event_type, content, request=None, user=None, metadata=None):
    from apps.analytics.services import record_marketplace_event

    if content is None:
        return None
    payload = {
        "content_id": str(content.pk),
        "content_slug": content.slug,
        "content_type": content.content_type,
    }
    payload.update(metadata or {})
    return record_marketplace_event(
        event_type,
        request=request,
        user=user,
        product=content.product,
        deal=content.deal,
        insurer=content.insurer or content.linked_insurer,
        target_type="broker_content",
        target_id=str(content.pk),
        publisher_type="broker",
        publisher_id=str(content.broker_id),
        metadata=payload,
    )
