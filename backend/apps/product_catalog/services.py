from datetime import date
from decimal import Decimal

from django.db.models import Exists, Max, OuterRef, Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.services import log_action
from apps.insurance.models import InsurerCategoryAuthorisation, Organization

from .models import ProductModerationEvent, ProductVersion

TRANSITIONS = {
    "submit": {
        "from": {"draft", "information_required", "rejected", "withdrawn"},
        "to": "submitted",
        "actor": "insurer",
    },
    "start_review": {"from": {"submitted"}, "to": "under_review", "actor": "moderator"},
    "request_information": {
        "from": {"submitted", "under_review"},
        "to": "information_required",
        "actor": "moderator",
    },
    "approve": {"from": {"submitted", "under_review"}, "to": "approved", "actor": "moderator"},
    "publish": {"from": {"approved"}, "to": "published", "actor": "moderator"},
    "reject": {
        "from": {"submitted", "under_review", "information_required", "approved"},
        "to": "rejected",
        "actor": "moderator",
    },
    "suspend": {"from": {"published"}, "to": "suspended", "actor": "moderator"},
    "expire": {"from": {"published", "approved"}, "to": "expired", "actor": "moderator"},
    "withdraw": {
        "from": {"draft", "submitted", "information_required", "rejected", "approved", "suspended"},
        "to": "withdrawn",
        "actor": "insurer",
    },
}


def _json_value(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    if hasattr(value, "pk"):
        return str(value.pk)
    return value


def _model_values(queryset, fields):
    return [{field: _json_value(row.get(field)) for field in fields} for row in queryset.values()]


def build_product_snapshot(product):
    configuration = product.configurations.order_by("-version").first()
    today = timezone.now().date()
    return {
        "product": {
            "id": str(product.pk),
            "name": product.name,
            "code": product.code,
            "description": product.description,
            "target_customer_type": product.target_customer_type,
            "product_features": product.product_features,
            "terms_and_conditions": product.terms_and_conditions,
            "pricing_configuration_reference": product.pricing_configuration_reference,
            "underwriting_configuration_reference": product.underwriting_configuration_reference,
            "effective_from": _json_value(product.effective_from),
            "effective_to": _json_value(product.effective_to),
            "status": product.status,
            "version": product.version,
            "is_active": product.is_active,
            "approved_at": _json_value(product.approved_at),
            "published_at": _json_value(product.published_at),
        },
        "insurer": {
            "id": str(product.insurer_id),
            "display_name": product.insurer.display_name,
            "organization_id": str(product.insurer.organization_id),
        },
        "category": {
            "id": str(product.category_profile_id),
            "stable_code": product.category_profile.stable_code,
            "display_name": product.category_profile.display_name,
            "category_id": str(product.category_profile.category_id),
        },
        "configuration": {
            "schema_version": configuration.schema_version if configuration else None,
            "values": configuration.values if configuration else {},
        },
        "coverage_groups": _model_values(
            product.coverage_groups.all(),
            ["name", "description", "display_order", "is_optional_package", "effective_from", "effective_to"],
        ),
        "coverage_items": _model_values(
            product.coverage_items.all(),
            [
                "name",
                "description",
                "coverage_type",
                "coverage_limit",
                "currency",
                "deductible_or_excess",
                "waiting_period_days",
                "eligibility_conditions",
                "exclusions",
                "is_mandatory",
                "display_order",
            ],
        ),
        "coverage_packages": [
            {
                "name": package.name,
                "description": package.description,
                "coverage_items": [str(item_id) for item_id in package.coverage_items.values_list("id", flat=True)],
            }
            for package in product.coverage_packages.all()
        ],
        "exclusions": _model_values(product.exclusions.all(), ["title", "description", "applies_to"]),
        "eligibility": _model_values(
            product.eligibility_requirements.all(),
            ["label", "description", "requirement_type", "is_mandatory"],
        ),
        "required_documents": _model_values(
            product.required_documents.all(), ["name", "description", "is_mandatory"]
        ),
        "add_ons": _model_values(
            product.add_ons.all(),
            ["name", "description", "coverage_summary", "pricing_configuration_reference"],
        ),
        "snapshot_date": today.isoformat(),
    }


def record_product_version(product, actor=None, change_summary="", approval_reference="", published_at=None):
    next_version = (product.versions.aggregate(Max("version_number"))["version_number__max"] or 0) + 1
    version = ProductVersion.objects.create(
        product=product,
        version_number=next_version,
        status=product.status,
        snapshot=build_product_snapshot(product),
        change_summary=change_summary,
        approval_reference=approval_reference,
        actor=actor,
        published_at=published_at or product.published_at,
    )
    if product.version < next_version:
        product.version = next_version
        product.save(update_fields=["version"])
    return version


def record_moderation_event(product, action, actor, from_status="", to_status="", reason="", request=None):
    event = ProductModerationEvent.objects.create(
        product=product,
        action=action,
        from_status=from_status,
        to_status=to_status or product.status,
        reason=reason,
        actor=actor,
    )
    log_action(
        actor,
        f"catalog.product.{action}",
        entity=product,
        changes={"from_status": from_status, "to_status": to_status or product.status, "reason": reason},
        request=request,
    )
    return event


def mark_material_change(product, actor=None, summary="Product definition updated", request=None):
    from_status = product.status
    record_product_version(product, actor=actor, change_summary=summary)
    if from_status in {
        product.Status.APPROVED,
        product.Status.PUBLISHED,
        product.Status.SUSPENDED,
        product.Status.EXPIRED,
    }:
        product.status = product.Status.UNDER_REVIEW
        product.is_active = False
        product.rejection_reason = ""
        product.save()
    record_moderation_event(
        product,
        "material_change",
        actor,
        from_status=from_status,
        to_status=product.status,
        reason=summary,
        request=request,
    )
    return product


def transition_product(product, action, actor=None, reason="", request=None):
    rule = TRANSITIONS.get(action)
    if not rule:
        raise ValidationError(f"Unsupported moderation action: {action}")
    from_status = product.status
    if from_status not in rule["from"]:
        raise ValidationError(f"Cannot {action} a product in {from_status} status")
    if rule["actor"] == "moderator" and reason and action in {"reject", "request_information"}:
        product.rejection_reason = reason

    product.status = rule["to"]
    now = timezone.now()
    if action == "submit":
        product.submitted_at = now
        product.rejection_reason = ""
        product.is_active = False
    elif action == "start_review":
        product.reviewed_at = now
    elif action == "approve":
        product.reviewed_at = now
        product.approved_at = now
        product.approved_by = actor
        product.rejection_reason = ""
    elif action == "publish":
        product.published_at = now
        product.is_active = True
        product.rejection_reason = ""
        if product.effective_from is None:
            product.effective_from = now.date()
    elif action in {"reject", "request_information"}:
        product.is_active = False
    elif action in {"suspend", "expire", "withdraw"}:
        product.is_active = False
    product.save()
    record_product_version(product, actor=actor, change_summary=reason or f"Status changed to {product.status}")
    record_moderation_event(
        product,
        action,
        actor,
        from_status=from_status,
        to_status=product.status,
        reason=reason,
        request=request,
    )
    return product


def public_products_queryset():
    from .models import InsuranceProduct

    today = timezone.now().date()
    authorised = InsurerCategoryAuthorisation.objects.filter(
        insurer=OuterRef("insurer"),
        category=OuterRef("category_profile__category"),
        status=InsurerCategoryAuthorisation.Status.APPROVED,
    ).filter(Q(effective_from__isnull=True) | Q(effective_from__lte=today))
    authorised = authorised.filter(Q(expires_at__isnull=True) | Q(expires_at__gte=today))
    return (
        InsuranceProduct.objects.filter(
            status=InsuranceProduct.Status.PUBLISHED,
            is_active=True,
            category_profile__active=True,
            category_profile__publication_available=True,
            insurer__is_active=True,
            insurer__organization__status=Organization.Status.VERIFIED,
        )
        .filter(Q(effective_from__isnull=True) | Q(effective_from__lte=today))
        .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=today))
        .filter(Q(insurer__license_expiry_date__isnull=True) | Q(insurer__license_expiry_date__gte=today))
        .annotate(has_valid_authorisation=Exists(authorised))
        .filter(has_valid_authorisation=True)
        .select_related("insurer", "insurer__organization", "category_profile", "category_profile__category")
    )
