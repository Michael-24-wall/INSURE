from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.services import log_action
from apps.common.utils import client_ip
from apps.customer_attribution.models import CustomerAttribution
from apps.product_catalog.models import ProductVersion
from apps.product_catalog.services import public_products_queryset

from .engine import calculate_premium, evaluate_eligibility
from .models import (
    ConfigurationStatus,
    DynamicApplication,
    DynamicQuotation,
    EligibilityRuleSet,
    PremiumCalculation,
    PricingConfiguration,
    QuotationEvent,
    QuestionnaireSchema,
    SensitiveDataConsent,
    SensitiveQuotationAnswer,
)
from .schemas import validate_answer_set

CONFIG_TRANSITIONS = {
    "submit": {ConfigurationStatus.DRAFT, ConfigurationStatus.REJECTED, ConfigurationStatus.INACTIVE},
    "start_review": {ConfigurationStatus.SUBMITTED},
    "approve": {ConfigurationStatus.UNDER_REVIEW},
    "request_information": {ConfigurationStatus.UNDER_REVIEW},
    "reject": {ConfigurationStatus.SUBMITTED, ConfigurationStatus.UNDER_REVIEW},
    "deactivate": {ConfigurationStatus.APPROVED},
}

QUOTATION_REVIEWABLE_STATUSES = {
    DynamicQuotation.Status.PENDING_REVIEW,
    DynamicQuotation.Status.UNDER_REVIEW,
    DynamicQuotation.Status.QUOTED,
}


def record_event(quotation, action, actor=None, from_status="", to_status="", reason="", metadata=None, request=None):
    event = QuotationEvent.objects.create(
        quotation=quotation,
        actor=actor,
        action=action,
        from_status=from_status,
        to_status=to_status,
        reason=reason,
        metadata=metadata or {},
    )
    log_action(
        actor,
        f"DYNAMIC_QUOTATION_{action.upper()}",
        entity=quotation,
        changes={
            "from_status": from_status,
            "to_status": to_status,
            "reason": reason,
            "event_id": str(event.pk),
        },
        request=request,
    )
    return event


def active_config(model, product):
    specific = (
        model.objects.filter(
            status=ConfigurationStatus.APPROVED,
            insurer=product.insurer,
            product=product,
            category_profile=product.category_profile,
        )
        .order_by("-version")
        .first()
    )
    if specific:
        return specific
    return (
        model.objects.filter(
            status=ConfigurationStatus.APPROVED,
            insurer__isnull=True,
            product__isnull=True,
            category_profile=product.category_profile,
        )
        .order_by("-version")
        .first()
    )


def transition_configuration(config, action, actor, reason="", request=None):
    if action not in CONFIG_TRANSITIONS:
        raise ValidationError("Unsupported configuration action")
    if config.status not in CONFIG_TRANSITIONS[action]:
        raise ValidationError("This configuration cannot perform that action")
    if action in {"reject", "request_information"} and not reason:
        raise ValidationError("A reason is required")

    from_status = config.status
    now = timezone.now()
    config.status = {
        "submit": ConfigurationStatus.SUBMITTED,
        "start_review": ConfigurationStatus.UNDER_REVIEW,
        "approve": ConfigurationStatus.APPROVED,
        "request_information": ConfigurationStatus.SUBMITTED,
        "reject": ConfigurationStatus.REJECTED,
        "deactivate": ConfigurationStatus.INACTIVE,
    }[action]
    if action == "submit":
        config.submitted_at = now
        config.submitted_by = actor
    elif action == "start_review":
        config.reviewed_at = now
        config.reviewed_by = actor
    elif action == "approve":
        config.approved_at = now
        config.approved_by = actor
        config.rejection_reason = ""
        config.rejected_at = None
        config.rejected_by = None
    elif action == "reject":
        config.rejected_at = now
        config.rejected_by = actor
        config.rejection_reason = reason
    elif action == "request_information":
        config.rejection_reason = reason
    config.updated_by = actor
    config.save()
    log_action(
        actor,
        f"DYNAMIC_CONFIGURATION_{action.upper()}",
        entity=config,
        changes={
            "from_status": from_status,
            "to_status": config.status,
            "reason": reason,
            "version": config.version,
        },
        request=request,
    )
    return config


def public_product(product):
    if not public_products_queryset().filter(pk=product.pk).exists():
        raise ValidationError("This product is not available for quotation")
    return product


def public_snapshot(snapshot):
    safe = dict(snapshot or {})
    product = dict(safe.get("product", {}))
    product.pop("pricing_configuration_reference", None)
    product.pop("underwriting_configuration_reference", None)
    safe["product"] = product
    return safe


def resolve_attribution_snapshot(customer, insurer):
    attribution = (
        CustomerAttribution.objects.filter(
            customer=customer,
            insurer=insurer,
            status=CustomerAttribution.Status.ACTIVE,
            consent_granted=True,
        )
        .select_related("broker", "referral")
        .first()
    )
    if not attribution:
        return {
            "source": "direct",
            "consent_granted": False,
            "attribution_reference": "",
            "broker_id": "",
            "broker_display_name": "",
            "referral_reference": "",
        }
    return {
        "source": "broker_referral",
        "consent_granted": True,
        "attribution_reference": attribution.reference,
        "broker_id": str(attribution.broker_id),
        "broker_display_name": attribution.broker.display_name,
        "referral_reference": attribution.referral.reference if attribution.referral else "",
        "consent_version": attribution.consent_version,
    }


def product_version_for(product):
    version = ProductVersion.objects.filter(product=product).order_by("-version_number").first()
    if not version:
        raise ValidationError("The published product has no version snapshot")
    return version


@transaction.atomic
def build_quotation(
    customer,
    product,
    questionnaire_schema,
    answers,
    sensitive_answers,
    customer_type,
    consent,
    request=None,
):
    public_product(product)
    product_version = product_version_for(product)

    if questionnaire_schema.status != ConfigurationStatus.APPROVED:
        raise ValidationError("The selected questionnaire is not approved for use")
    if questionnaire_schema.category_profile_id != product.category_profile_id:
        raise ValidationError("The selected questionnaire does not match the product category")
    if questionnaire_schema.product_id and questionnaire_schema.product_id != product.id:
        raise ValidationError("The selected questionnaire does not match this product")
    if questionnaire_schema.insurer_id and questionnaire_schema.insurer_id != product.insurer_id:
        raise ValidationError("The selected questionnaire does not match this insurer")

    validated = validate_answer_set(
        questionnaire_schema.definition,
        answers,
        sensitive_answers=sensitive_answers,
        customer_type=customer_type,
        consent=consent,
    )
    clean_answers = validated["answers"]
    clean_sensitive = validated["sensitive_answers"]

    eligibility_config = active_config(EligibilityRuleSet, product)
    if eligibility_config:
        eligibility = evaluate_eligibility(eligibility_config.definition, clean_answers, customer_type)
    else:
        eligibility = {
            "result": DynamicQuotation.EligibilityResult.INSURER_REVIEW,
            "reasons": ["No insurer eligibility rules are configured."],
        }

    pricing_config = active_config(PricingConfiguration, product)
    calculation = None
    message = ""
    currency = ""
    pricing_status = DynamicQuotation.PricingStatus.INSURER_REVIEW
    if eligibility["result"] == DynamicQuotation.EligibilityResult.NOT_ELIGIBLE:
        status = DynamicQuotation.Status.DECLINED
        pricing_status = DynamicQuotation.PricingStatus.UNAVAILABLE
        message = eligibility["reasons"][0] if eligibility["reasons"] else "The insurer did not offer this quotation."
    elif eligibility["result"] == DynamicQuotation.EligibilityResult.REQUIRES_INFORMATION:
        status = DynamicQuotation.Status.PENDING_REVIEW
        message = eligibility["reasons"][0]
    elif not pricing_config or eligibility["result"] != DynamicQuotation.EligibilityResult.ELIGIBLE:
        status = DynamicQuotation.Status.PENDING_REVIEW
        message = "Quotation requires insurer assessment."
    else:
        calculation, failure_message = calculate_premium(pricing_config.strategy, pricing_config.definition, clean_answers)
        if calculation:
            currency = calculation["currency"]
            pricing_status = DynamicQuotation.PricingStatus.CALCULATED
            status = DynamicQuotation.Status.QUOTED
        else:
            status = DynamicQuotation.Status.PENDING_REVIEW
            message = failure_message or "Quotation requires insurer assessment."

    if consent:
        consent_snapshot = {
            "version": consent.get("version", ""),
            "purpose": consent.get("purpose", ""),
            "method": consent.get("method", ""),
            "data_categories": consent.get("data_categories", []),
        }
    else:
        consent_snapshot = {}

    quotation = DynamicQuotation.objects.create(
        customer=customer,
        category_profile=product.category_profile,
        insurer=product.insurer,
        product=product,
        product_version=product_version,
        questionnaire_schema=questionnaire_schema,
        pricing_configuration=pricing_config,
        eligibility_rule_set=eligibility_config,
        status=status,
        customer_type=customer_type,
        currency=currency,
        questionnaire_snapshot={
            "id": str(questionnaire_schema.pk),
            "version": questionnaire_schema.version,
            "status": questionnaire_schema.status,
            "definition": questionnaire_schema.definition,
        },
        product_snapshot=product_version.snapshot,
        answers=clean_answers,
        eligibility_result=eligibility["result"],
        eligibility_reasons=eligibility["reasons"],
        pricing_status=pricing_status,
        message=message,
        attribution_snapshot=resolve_attribution_snapshot(customer, product.insurer),
        consent_snapshot=consent_snapshot,
        submitted_at=timezone.now(),
    )

    if consent:
        consent_record = SensitiveDataConsent.objects.create(
            quotation=quotation,
            customer=customer,
            purpose=consent["purpose"],
            text=consent["text"],
            version=consent["version"],
            method=consent["method"],
            data_categories=consent.get("data_categories", []),
            granted_at=timezone.now(),
        )
        for key, value in clean_sensitive.items():
            SensitiveQuotationAnswer.objects.create(
                quotation=quotation,
                consent=consent_record,
                question_key=key,
                answer={"value": value},
            )

    if calculation:
        PremiumCalculation.objects.create(
            quotation=quotation,
            insurer=product.insurer,
            product_version=product_version,
            pricing_configuration=pricing_config,
            strategy=pricing_config.strategy,
            strategy_version=pricing_config.version,
            calculation_method=calculation["calculation_method"],
            currency=calculation["currency"],
            input_values={key: str(value) for key, value in calculation["input_values"].items()},
            base_premium=calculation["base_premium"],
            taxes=calculation["taxes"],
            fees=calculation["fees"],
            discounts=calculation["discounts"],
            loadings=calculation["loadings"],
            final_premium=calculation["final_premium"],
            calculated_at=timezone.now(),
        )
        validity_days = pricing_config.definition.get("validity_days")
        if validity_days:
            quotation.expires_at = timezone.now() + timedelta(days=validity_days)
            quotation.save(update_fields=["expires_at", "updated_at"])

    record_event(
        quotation,
        "submitted",
        actor=customer,
        from_status="",
        to_status=quotation.status,
        metadata={
            "schema_version": questionnaire_schema.version,
            "product_version": product_version.version_number,
            "answer_count": len(clean_answers),
            "sensitive_answer_count": len(clean_sensitive),
        },
        request=request,
    )
    return quotation


def _parse_money(value, field):
    if isinstance(value, bool) or isinstance(value, float):
        raise ValidationError(f"{field} must be a decimal string or integer")
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError(f"{field} must be a valid decimal value")
    if not amount.is_finite() or amount <= 0:
        raise ValidationError(f"{field} must be greater than zero")
    return amount.quantize(Decimal("0.01"))


def submit_manual_premium(quotation, actor, final_premium, currency, notes="", request=None):
    if quotation.status not in QUOTATION_REVIEWABLE_STATUSES:
        raise ValidationError("This quotation can no longer be priced")
    amount = _parse_money(final_premium, "final_premium")
    if not isinstance(currency, str) or len(currency.strip()) != 3 or not currency.isupper():
        raise ValidationError("currency must be a three-letter uppercase code")
    from_status = quotation.status
    pricing = PremiumCalculation.objects.filter(quotation=quotation).first()
    if pricing:
        pricing.strategy = "manual_assessment"
        pricing.calculation_method = "manual"
        pricing.currency = currency
        pricing.base_premium = amount
        pricing.final_premium = amount
        pricing.taxes = Decimal("0")
        pricing.fees = Decimal("0")
        pricing.discounts = Decimal("0")
        pricing.loadings = Decimal("0")
        pricing.notes = notes
        pricing.calculated_by = actor
        pricing.calculated_at = timezone.now()
        pricing.save()
    else:
        PremiumCalculation.objects.create(
            quotation=quotation,
            insurer=quotation.insurer,
            product_version=quotation.product_version,
            pricing_configuration=quotation.pricing_configuration,
            strategy="manual_assessment",
            strategy_version=quotation.pricing_configuration.version if quotation.pricing_configuration else 1,
            calculation_method="manual",
            currency=currency,
            input_values={},
            base_premium=amount,
            final_premium=amount,
            notes=notes,
            calculated_by=actor,
            calculated_at=timezone.now(),
        )
    quotation.status = DynamicQuotation.Status.QUOTED
    quotation.pricing_status = DynamicQuotation.PricingStatus.MANUAL
    quotation.currency = currency
    quotation.message = "Manual insurer quotation."
    quotation.reviewed_at = timezone.now()
    quotation.reviewed_by = actor
    quotation.review_notes = notes
    quotation.save()
    record_event(
        quotation,
        "manual_premium_submitted",
        actor=actor,
        from_status=from_status,
        to_status=quotation.status,
        reason=notes,
        metadata={"currency": currency},
        request=request,
    )
    return quotation


def mark_under_review(quotation, actor, request=None):
    if quotation.status not in {DynamicQuotation.Status.PENDING_REVIEW, DynamicQuotation.Status.UNDER_REVIEW}:
        raise ValidationError("Only pending quotations can move under review")
    from_status = quotation.status
    quotation.status = DynamicQuotation.Status.UNDER_REVIEW
    quotation.reviewed_at = timezone.now()
    quotation.reviewed_by = actor
    quotation.save()
    record_event(quotation, "review_started", actor=actor, from_status=from_status, to_status=quotation.status, request=request)
    return quotation


def decline_quotation(quotation, actor, reason, request=None):
    if quotation.status not in QUOTATION_REVIEWABLE_STATUSES:
        raise ValidationError("This quotation can no longer be declined")
    if not reason:
        raise ValidationError("A reason is required")
    from_status = quotation.status
    quotation.status = DynamicQuotation.Status.DECLINED
    quotation.declined_reason = reason
    quotation.reviewed_at = timezone.now()
    quotation.reviewed_by = actor
    quotation.save()
    record_event(
        quotation,
        "declined",
        actor=actor,
        from_status=from_status,
        to_status=quotation.status,
        reason=reason,
        request=request,
    )
    return quotation


def withdraw_quotation(quotation, actor, request=None):
    if quotation.status not in QUOTATION_REVIEWABLE_STATUSES:
        raise ValidationError("This quotation can no longer be withdrawn")
    from_status = quotation.status
    quotation.status = DynamicQuotation.Status.WITHDRAWN
    quotation.withdrawn_at = timezone.now()
    quotation.save()
    record_event(quotation, "withdrawn", actor=actor, from_status=from_status, to_status=quotation.status, request=request)
    return quotation


def convert_to_application(quotation, actor, notes="", request=None):
    if quotation.status != DynamicQuotation.Status.QUOTED:
        raise ValidationError("Only quoted requests can be converted to applications")
    if quotation.expires_at and quotation.expires_at <= timezone.now():
        raise ValidationError("Expired quotations cannot be converted to applications")
    if hasattr(quotation, "application"):
        raise ValidationError("This quotation has already been converted")
    application = DynamicApplication.objects.create(
        quotation=quotation,
        customer=quotation.customer,
        insurer=quotation.insurer,
        product=quotation.product,
        product_version=quotation.product_version,
        premium_calculation=quotation.premium_calculation,
        notes=notes,
        submitted_at=timezone.now(),
        status=DynamicApplication.Status.SUBMITTED,
    )
    from_status = quotation.status
    quotation.status = DynamicQuotation.Status.CONVERTED
    quotation.converted_at = timezone.now()
    quotation.converted_application = application
    quotation.save()
    record_event(
        quotation,
        "converted_to_application",
        actor=actor,
        from_status=from_status,
        to_status=quotation.status,
        metadata={"application_reference": application.reference},
        request=request,
    )
    return application


def expire_quotations():
    now = timezone.now()
    expired = DynamicQuotation.objects.filter(
        status__in=[DynamicQuotation.Status.PENDING_REVIEW, DynamicQuotation.Status.QUOTED],
        expires_at__lt=now,
    )
    count = 0
    for quotation in expired:
        from_status = quotation.status
        quotation.status = DynamicQuotation.Status.EXPIRED
        quotation.save(update_fields=["status", "updated_at"])
        record_event(quotation, "expired", from_status=from_status, to_status=quotation.status)
        count += 1
    return count


def quotation_definition(product):
    public_product(product)
    questionnaire = active_config(QuestionnaireSchema, product)
    pricing = active_config(PricingConfiguration, product)
    eligibility = active_config(EligibilityRuleSet, product)
    version = product_version_for(product)
    snapshot = public_snapshot(version.snapshot)
    requires_assessment = not pricing or pricing.strategy in {
        PricingConfiguration.Strategy.EXTERNAL_API,
        PricingConfiguration.Strategy.MANUAL_ASSESSMENT,
    }
    return {
        "product": {
            "id": str(product.pk),
            "name": product.name,
            "code": product.code,
            "description": product.description,
            "insurer": product.insurer.display_name,
            "category": product.category_profile.stable_code,
            "target_customer_type": product.target_customer_type,
        },
        "product_snapshot": snapshot,
        "questionnaire": (
            {
                "id": str(questionnaire.pk),
                "version": questionnaire.version,
                "definition": questionnaire.definition,
            }
            if questionnaire
            else None
        ),
        "quotation_availability": {
            "requires_insurer_assessment": requires_assessment,
            "eligibility_rules_configured": bool(eligibility),
            "message": "Quotation requires insurer assessment." if requires_assessment else "",
        },
    }


def client_context(request):
    return {"ip_address": client_ip(request)} if request else {}
