import json
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import CustomerProfile
from apps.application_workflows.categories import get_application_schema
from apps.application_workflows.models import ApplicationIssuanceHandoff, ApplicationWorkflow, WorkflowStatus
from apps.application_workflows.services import issuance_readiness, transition_status
from apps.common.models import is_platform_admin
from apps.payments.models import Payment

from .document import build_multiline_policy_document
from .models import MultilinePolicy


CERTIFICATE_EXCLUDED_KEYS = {"id_number", "date_of_birth", "email", "phone", "address"}


def _snapshot(value):
    return json.loads(json.dumps(value, default=str, sort_keys=True))


def _money(value):
    try:
        return Decimal(str(value).replace(",", ""))
    except (InvalidOperation, TypeError, ValueError):
        return None


def _sensitive_keys(schema):
    keys = set()
    for section in schema.get("sections", []):
        for definition in section.get("fields", []):
            if definition.get("sensitive") or definition.get("key") in CERTIFICATE_EXCLUDED_KEYS:
                keys.add(definition.get("key"))
    for group in schema.get("repeatable_groups", []):
        for definition in group.get("fields", []):
            if definition.get("sensitive"):
                keys.add(definition.get("key"))
    return keys


def _schedule_snapshot(workflow):
    try:
        data = workflow.category_data.data or {}
    except Exception:
        data = {}
    schema = get_application_schema(workflow.category_code, workflow.application_schema_version)
    sensitive = _sensitive_keys(schema)
    result = {key: _snapshot(value) for key, value in data.items() if key not in sensitive}
    for group in schema.get("repeatable_groups", []):
        key = group["key"]
        items = data.get(key)
        if not isinstance(items, list):
            continue
        group_sensitive = set()
        for definition in group.get("fields", []):
            if definition.get("sensitive") or definition.get("key") in CERTIFICATE_EXCLUDED_KEYS:
                group_sensitive.add(definition.get("key"))
        result[key] = [
            {item_key: _snapshot(item_value) for item_key, item_value in item.items() if item_key not in group_sensitive}
            for item in items
            if isinstance(item, dict)
        ]
    return _snapshot(result)


def _conditions_snapshot(case):
    if not case:
        return []
    return _snapshot(
        [
            {
                "id": str(condition.id),
                "title": condition.title,
                "kind": condition.kind,
                "status": condition.status,
                "description": condition.description,
            }
            for condition in case.conditions.all()
        ]
    )


def _premium_details(workflow):
    calculation = workflow.application.premium_calculation
    if not calculation:
        raise ValidationError({"premium": "The accepted quotation has no final premium calculation"})
    currency = (workflow.quotation_snapshot or {}).get("currency") or calculation.currency
    if calculation.currency != currency:
        raise ValidationError({"premium": "The premium currency does not match the accepted quotation"})
    premium = _money(calculation.final_premium)
    if premium is None or premium <= 0:
        raise ValidationError({"premium": "The final premium must be greater than zero"})
    return calculation, premium, currency


def _sum_insured(case):
    if not case:
        return None
    sources = [case.assessment_summary or {}, (case.input_snapshot or {}).get("answers") or {}]
    for source in sources:
        for key in ("exposure_amount", "sum_insured", "sum_insured_amount"):
            if key in source:
                value = _money(source.get(key))
                if value is not None and value > 0:
                    return value
    return None


def _freshness_blockers(workflow):
    blockers = []
    product = workflow.application.product
    if not product.is_published:
        blockers.append({"field": "product", "reason": "The product is no longer published and active"})
    quotation = workflow.application.quotation
    if quotation.expires_at and quotation.expires_at <= timezone.now():
        blockers.append({"field": "quotation", "reason": "The accepted quotation has expired"})
    return blockers


def _decision_snapshot(workflow, case):
    decision = workflow.decisions.order_by("-created_at").first()
    snapshot = {
        "workflow_decision": decision.outcome if decision else "",
        "workflow_decision_reference": str(decision.id) if decision else "",
        "workflow_decision_at": decision.decided_at if decision else None,
        "workflow_decision_by": decision.decided_by_id and str(decision.decided_by_id) or "",
        "underwriting_decision": case.decision if case else "",
        "underwriting_reference": case.reference if case else "",
        "underwriting_decided_at": case.decided_at if case else None,
        "underwriting_decided_by": case.decided_by_id and str(case.decided_by_id) or "",
        "authority_role": case.authority_role if case else "",
    }
    return _snapshot(snapshot), decision


def _kyc_snapshot(customer):
    profile = CustomerProfile.objects.filter(user=customer).first()
    snapshot = _snapshot(
        {
            "required": settings.KYC_REQUIRED_FOR_POLICY_ISSUANCE,
            "status": profile.kyc_status if profile else "unverified",
            "verified_at": profile.kyc_submitted_at if profile else None,
        }
    )
    if settings.KYC_REQUIRED_FOR_POLICY_ISSUANCE and (not profile or profile.kyc_status != "verified"):
        raise ValidationError({"kyc": "Customer identity verification is required before issuance"})
    return snapshot


def _payment_for_issuance(workflow, premium, currency, actor):
    if is_platform_admin(actor):
        return None, _snapshot({"gate": "platform_administrator_bypass", "actor": str(actor.id)})
    payment = (
        Payment.objects.filter(
            dynamic_application=workflow.application,
            purpose=Payment.Purpose.PREMIUM,
            status=Payment.Status.SUCCEEDED,
            verified_at__isnull=False,
        )
        .order_by("-verified_at")
        .first()
    )
    if not payment:
        raise ValidationError({"payment": "A verified premium payment is required before issuance"})
    if payment.amount != premium:
        raise ValidationError({"payment": "The verified premium payment does not match the accepted premium"})
    if payment.currency != currency:
        raise ValidationError({"payment": "The verified premium payment currency does not match the quotation"})
    return payment, _snapshot(
        {
            "gate": "verified_payment",
            "id": str(payment.id),
            "reference": payment.reference,
            "receipt_number": payment.receipt_number,
            "verified_at": payment.verified_at,
            "amount": payment.amount,
            "currency": payment.currency,
        }
    )


@transaction.atomic
def issue_policy(workflow, actor, start_date, end_date, provider_reference="", request=None):
    from apps.dynamic_quotation.services import public_snapshot

    workflow = (
        ApplicationWorkflow.objects.select_for_update()
        .select_related("application", "application__quotation", "application__product", "application__insurer")
        .get(pk=workflow.pk)
    )
    if MultilinePolicy.objects.filter(workflow=workflow).exists():
        raise ValidationError({"policy": "A policy has already been issued for this application"})
    if not start_date or not end_date or end_date <= start_date:
        raise ValidationError({"end_date": "The policy end date must be after the start date"})

    blockers = []
    readiness = issuance_readiness(workflow)
    blockers.extend(readiness.get("blockers", []))
    blockers.extend(_freshness_blockers(workflow))
    handoff = ApplicationIssuanceHandoff.objects.filter(workflow=workflow).first()
    if not handoff or handoff.status != ApplicationIssuanceHandoff.Status.READY:
        blockers.append({"field": "handoff", "reason": "The issuance handoff is not ready"})
    if workflow.status != WorkflowStatus.READY_FOR_POLICY_ISSUANCE:
        blockers.append({"field": "status", "reason": "The application is not ready for policy issuance"})
    case = workflow.underwriting_case
    decision_snapshot, decision = _decision_snapshot(workflow, case)
    if not case or case.decision not in {"approved", "approved_with_conditions"}:
        blockers.append({"field": "underwriting", "reason": "No final approval decision is recorded"})
    if not decision or decision.outcome not in {
        "approved",
        "approved_with_conditions",
    }:
        blockers.append({"field": "application_decision", "reason": "No application approval decision is recorded"})
    if not case or not case.decided_at or not case.authority_role:
        blockers.append({"field": "authority", "reason": "The decision authority is not recorded"})
    if blockers:
        raise ValidationError({"blockers": blockers})

    calculation, premium, currency = _premium_details(workflow)
    payment, payment_snapshot = _payment_for_issuance(workflow, premium, currency, actor)
    kyc_snapshot = _kyc_snapshot(workflow.customer)
    sum_insured = _sum_insured(case)
    conditions = _conditions_snapshot(case)
    schedule = _schedule_snapshot(workflow)
    issued_at = timezone.now()

    policy = MultilinePolicy.objects.create(
        workflow=workflow,
        application=workflow.application,
        handoff=handoff,
        customer=workflow.customer,
        insurer=workflow.application.insurer,
        product=workflow.application.product,
        product_version=workflow.application.product_version,
        category_profile=workflow.category_profile,
        category_code=workflow.category_code,
        premium_calculation=calculation,
        payment=payment,
        start_date=start_date,
        end_date=end_date,
        premium=premium,
        currency=currency,
        sum_insured=sum_insured,
        status=MultilinePolicy.Status.ACTIVE,
        issued_at=issued_at,
        issued_by=actor,
        provider_reference=provider_reference,
        product_snapshot=_snapshot(public_snapshot(workflow.product_snapshot or workflow.application.quotation.product_snapshot or {})),
        schedule_snapshot=schedule,
        conditions_snapshot=conditions,
        premium_snapshot=_snapshot(
            {
                "id": str(calculation.id),
                "strategy": calculation.strategy,
                "strategy_version": calculation.strategy_version,
                "calculation_method": calculation.calculation_method,
                "currency": calculation.currency,
                "base_premium": calculation.base_premium,
                "taxes": calculation.taxes,
                "fees": calculation.fees,
                "discounts": calculation.discounts,
                "loadings": calculation.loadings,
                "final_premium": calculation.final_premium,
                "calculated_at": calculation.calculated_at,
            }
        ),
        issuance_snapshot=_snapshot(
            {
                "workflow_reference": workflow.reference,
                "application_reference": workflow.application.reference,
                "quotation_reference": workflow.application.quotation.reference,
                "underwriting_reference": case.reference,
                "application_schema_version": workflow.application_schema_version,
                "quotation_schema_version": workflow.quotation_schema_version,
                "product_version_number": workflow.product_version_number,
                "readiness": readiness,
                "decision": decision_snapshot,
                "kyc": kyc_snapshot,
                "payment": payment_snapshot,
                "issued_by": str(actor.id),
                "issued_at": issued_at,
                "finance_posting": "deferred_pending_approved_option_a_mapping",
            }
        ),
    )
    policy.certificate.save(f"{policy.policy_number}.pdf", ContentFile(build_multiline_policy_document(policy)), save=True)

    handoff.status = ApplicationIssuanceHandoff.Status.ISSUED
    handoff.external_reference = provider_reference or policy.policy_number
    handoff.notes = f"Policy issued as {policy.policy_number}"
    handoff.reviewed_by = actor
    handoff.reviewed_at = issued_at
    handoff.save(
        update_fields=["status", "external_reference", "notes", "reviewed_by", "reviewed_at", "updated_at"]
    )
    workflow.policy_issuance_verified = True
    workflow.save(update_fields=["policy_issuance_verified", "updated_at"])
    transition_status(workflow, "policy_issued", actor=actor, request=request)
    return policy


def scoped_policies(user):
    from apps.common.scoping import user_insurer_ids

    queryset = MultilinePolicy.objects.select_related(
        "customer", "insurer", "product", "category_profile", "product_version", "workflow"
    ).order_by("-issued_at")
    if is_platform_admin(user):
        return queryset
    if user.role == "customer":
        return queryset.filter(customer=user)
    return queryset.filter(insurer_id__in=user_insurer_ids(user))


def assert_policy_access(user, policy):
    if not (is_platform_admin(user) or policy.customer_id == user.id):
        from apps.common.scoping import user_insurer_ids

        if policy.insurer_id not in user_insurer_ids(user):
            raise PermissionDenied("Not allowed to access this policy")
