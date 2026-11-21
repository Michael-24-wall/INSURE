from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.audit.services import log_action
from apps.notifications.services import notify
from apps.product_catalog.services import public_products_queryset

from .engine import evaluate
from .models import (
    AssessmentStatus,
    ConfigurationStatus,
    Decision,
    UnderwritingAssessment,
    UnderwritingAuthority,
    UnderwritingCondition,
    UnderwritingDocumentRequirement,
    UnderwritingEvent,
    UnderwritingRuleSet,
)
from .permissions import authority_for, broker_can_view

CONFIG_TRANSITIONS = {
    "submit": {ConfigurationStatus.DRAFT, ConfigurationStatus.REJECTED, ConfigurationStatus.INACTIVE},
    "start_review": {ConfigurationStatus.SUBMITTED},
    "approve": {ConfigurationStatus.UNDER_REVIEW},
    "request_information": {ConfigurationStatus.UNDER_REVIEW},
    "reject": {ConfigurationStatus.SUBMITTED, ConfigurationStatus.UNDER_REVIEW},
    "deactivate": {ConfigurationStatus.APPROVED},
}

ASSESSMENT_TRANSITIONS = {
    "start_review": {
        AssessmentStatus.NOT_STARTED,
        AssessmentStatus.SUBMITTED,
        AssessmentStatus.PENDING_INFORMATION,
    },
    "under_review": {AssessmentStatus.INITIAL_REVIEW},
    "request_information": {
        AssessmentStatus.SUBMITTED,
        AssessmentStatus.INITIAL_REVIEW,
        AssessmentStatus.UNDERWRITING_REVIEW,
        AssessmentStatus.REFERRED,
    },
    "provide_information": {
        AssessmentStatus.PENDING_INFORMATION,
        AssessmentStatus.ADDITIONAL_INFORMATION_REQUIRED,
    },
    "refer": {AssessmentStatus.INITIAL_REVIEW, AssessmentStatus.UNDERWRITING_REVIEW},
    "withdraw": {
        AssessmentStatus.NOT_STARTED,
        AssessmentStatus.SUBMITTED,
        AssessmentStatus.PENDING_INFORMATION,
        AssessmentStatus.INITIAL_REVIEW,
        AssessmentStatus.UNDERWRITING_REVIEW,
        AssessmentStatus.REFERRED,
        AssessmentStatus.ADDITIONAL_INFORMATION_REQUIRED,
    },
    "expire": {
        AssessmentStatus.NOT_STARTED,
        AssessmentStatus.SUBMITTED,
        AssessmentStatus.PENDING_INFORMATION,
        AssessmentStatus.INITIAL_REVIEW,
        AssessmentStatus.UNDERWRITING_REVIEW,
        AssessmentStatus.REFERRED,
        AssessmentStatus.ADDITIONAL_INFORMATION_REQUIRED,
    },
}

NOTIFICATION_TEXT = {
    "assign": ("Underwriting assignment", "An underwriting assessment has been assigned to you."),
    "refer": ("Underwriting referral", "An underwriting assessment has been referred."),
    "request_information": ("Underwriting information request", "An underwriting assessment requires additional information."),
    "approve": ("Underwriting decision available", "An underwriting decision is available for your application."),
    "decline": ("Underwriting decision available", "An underwriting decision is available for your application."),
    "external_assessment": ("External assessment required", "An underwriting assessment requires an external assessment."),
    "expire": ("Underwriting assessment expired", "An underwriting assessment has expired."),
    "upcoming_expiry": ("Underwriting assessment expiring", "An underwriting assessment is nearing expiry."),
}


def _notify(assessment, action, recipients=None):
    title, message = NOTIFICATION_TEXT.get(action, ("Underwriting update", "An underwriting assessment has been updated."))
    users = list(recipients or [])
    if assessment.customer_id:
        users.append(assessment.customer)
    if assessment.assigned_to_id and action in {"assign", "refer", "request_information"}:
        users.append(assessment.assigned_to)
    seen = set()
    for user in users:
        if user and user.id not in seen:
            seen.add(user.id)
            notify(user, title, message, category="application", link=f"/app/underwriting/{assessment.id}")


def record_event(assessment, action, actor=None, from_status="", to_status="", metadata=None, request=None):
    event = UnderwritingEvent.objects.create(
        assessment=assessment,
        actor=actor,
        action=action,
        from_status=from_status,
        to_status=to_status,
        metadata=metadata or {},
    )
    log_action(
        actor,
        f"UNDERWRITING_{action.upper()}",
        entity=assessment,
        changes={"from_status": from_status, "to_status": to_status, "event_id": str(event.pk)},
        request=request,
    )
    return event


def next_version(model, insurer, product, category):
    queryset = model.objects.filter(category_profile=category)
    if insurer and product:
        queryset = queryset.filter(insurer=insurer, product=product)
    else:
        queryset = queryset.filter(insurer__isnull=True, product__isnull=True)
    return (queryset.aggregate(Max("version"))["version__max"] or 0) + 1


def active_rule_set(product):
    specific = (
        UnderwritingRuleSet.objects.filter(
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
        UnderwritingRuleSet.objects.filter(
            status=ConfigurationStatus.APPROVED,
            insurer__isnull=True,
            product__isnull=True,
            category_profile=product.category_profile,
        )
        .order_by("-version")
        .first()
    )


def transition_rule_set(rule_set, action, actor, request=None):
    if action not in CONFIG_TRANSITIONS or rule_set.status not in CONFIG_TRANSITIONS[action]:
        raise ValidationError("This underwriting rule set cannot perform that action")
    from_status = rule_set.status
    now = timezone.now()
    rule_set.status = {
        "submit": ConfigurationStatus.SUBMITTED,
        "start_review": ConfigurationStatus.UNDER_REVIEW,
        "approve": ConfigurationStatus.APPROVED,
        "request_information": ConfigurationStatus.SUBMITTED,
        "reject": ConfigurationStatus.REJECTED,
        "deactivate": ConfigurationStatus.INACTIVE,
    }[action]
    if action == "submit":
        rule_set.submitted_at = now
        rule_set.submitted_by = actor
    elif action == "start_review":
        rule_set.reviewed_at = now
        rule_set.reviewed_by = actor
    elif action == "approve":
        rule_set.approved_at = now
        rule_set.approved_by = actor
        rule_set.rejection_reason = ""
        rule_set.rejected_at = None
        rule_set.rejected_by = None
    elif action == "reject":
        rule_set.rejected_at = now
        rule_set.rejected_by = actor
    rule_set.updated_by = actor
    rule_set.save()
    log_action(
        actor,
        f"UNDERWRITING_RULE_SET_{action.upper()}",
        entity=rule_set,
        changes={"from_status": from_status, "to_status": rule_set.status, "version": rule_set.version},
        request=request,
    )
    return rule_set


def public_product_or_denied(product):
    if not public_products_queryset().filter(pk=product.pk).exists():
        raise ValidationError("This product is not available for underwriting")
    return product


@transaction.atomic
def create_assessment(application, actor=None, request=None):
    existing = UnderwritingAssessment.objects.filter(application=application).first()
    if existing:
        return existing
    if application.status not in {
        "submitted",
        "under_review",
        "information_required",
    }:
        raise ValidationError("Only submitted applications can enter underwriting")
    quotation = application.quotation
    from .models import UnderwritingAssessmentModule

    module = UnderwritingAssessmentModule.objects.filter(
        category_profile=application.product.category_profile,
        active=True,
    ).first()
    if not module:
        raise ValidationError("No active assessment module exists for this insurance category")
    rule_set = active_rule_set(application.product)
    case_validity_days = (rule_set.definition if rule_set else {}).get("case_validity_days")
    input_snapshot = {
        "answers": dict(quotation.answers or {}),
        "customer_type": quotation.customer_type,
        "eligibility_result": quotation.eligibility_result,
        "pricing_status": quotation.pricing_status,
        "submitted_at": quotation.submitted_at.isoformat() if quotation.submitted_at else None,
        "attribution_snapshot": dict(quotation.attribution_snapshot or {}),
        "consent_snapshot": dict(quotation.consent_snapshot or {}),
    }
    assessment = UnderwritingAssessment.objects.create(
        application=application,
        quotation=quotation,
        customer=application.customer,
        insurer=application.insurer,
        product=application.product,
        product_version=application.product_version,
        category_profile=application.product.category_profile,
        questionnaire_schema=quotation.questionnaire_schema,
        module=module,
        rule_set=rule_set,
        status=AssessmentStatus.SUBMITTED,
        input_snapshot=input_snapshot,
        product_snapshot=dict(quotation.product_snapshot or {}),
        questionnaire_snapshot=dict(quotation.questionnaire_snapshot or {}),
        module_snapshot=dict(module.definition or {}),
        rule_snapshot=dict(rule_set.definition or {}) if rule_set else {},
        sensitive_answer_count=quotation.sensitive_answers.count(),
        expires_at=timezone.now() + timedelta(days=case_validity_days) if case_validity_days else None,
    )
    record_event(
        assessment,
        "created",
        actor=actor,
        from_status="",
        to_status=assessment.status,
        metadata={"application_reference": application.reference, "quotation_reference": quotation.reference},
        request=request,
    )
    evaluate_assessment(assessment, actor=actor, request=request)
    assessment.refresh_from_db()
    return assessment


@transaction.atomic
def evaluate_assessment(assessment, actor=None, request=None):
    recommendation = evaluate(assessment)
    assessment.recommendation = recommendation
    assessment.assessment_summary = recommendation
    assessment.save(update_fields=["recommendation", "assessment_summary", "updated_at"])
    record_event(assessment, "assessed", actor=actor, from_status=assessment.status, to_status=assessment.status, metadata={"recommendations": recommendation["recommendations"]}, request=request)
    return assessment


@transaction.atomic
def assign_assessment(assessment, user, actor, reason="", request=None):
    from_status = assessment.status
    assessment.assigned_to = user
    assessment.assigned_by = actor
    assessment.assigned_at = timezone.now()
    assessment.assignment_reason = reason
    assessment.save(update_fields=["assigned_to", "assigned_by", "assigned_at", "assignment_reason", "updated_at"])
    record_event(assessment, "assigned", actor=actor, from_status=from_status, to_status=assessment.status, metadata={"assignee_id": str(user.id)}, request=request)
    _notify(assessment, "assign", recipients=[user])
    return assessment


@transaction.atomic
def unassign_assessment(assessment, actor, reason="", request=None):
    from_status = assessment.status
    assessment.assigned_to = None
    assessment.assigned_by = None
    assessment.assigned_at = None
    assessment.assignment_reason = reason
    assessment.save(update_fields=["assigned_to", "assigned_by", "assigned_at", "assignment_reason", "updated_at"])
    record_event(assessment, "unassigned", actor=actor, from_status=from_status, to_status=assessment.status, request=request)
    return assessment


def _application_status_for(status):
    return {
        AssessmentStatus.APPROVED: "approved",
        AssessmentStatus.APPROVED_WITH_CONDITIONS: "approved",
        AssessmentStatus.DECLINED: "rejected",
        AssessmentStatus.ADDITIONAL_INFORMATION_REQUIRED: "information_required",
        AssessmentStatus.WITHDRAWN: "withdrawn",
        AssessmentStatus.UNDERWRITING_REVIEW: "under_review",
    }.get(status)


def _sync_application(assessment, actor, request=None):
    target = _application_status_for(assessment.status)
    if not target or assessment.application.status == target:
        return
    from_status = assessment.application.status
    assessment.application.status = target
    assessment.application.save(update_fields=["status", "updated_at"])
    log_action(
        actor,
        "UNDERWRITING_APPLICATION_STATUS_SYNC",
        entity=assessment.application,
        changes={"from_status": from_status, "to_status": target, "assessment_id": str(assessment.id)},
        request=request,
    )


@transaction.atomic
def transition_assessment(assessment, action, actor, reason="", request=None):
    if action not in ASSESSMENT_TRANSITIONS:
        raise ValidationError("Unsupported underwriting action")
    if assessment.status not in ASSESSMENT_TRANSITIONS[action]:
        raise ValidationError("This assessment cannot perform that action")
    if action in {"request_information", "refer"} and not reason:
        raise ValidationError("A reason is required")
    from_status = assessment.status
    target = {
        "start_review": AssessmentStatus.INITIAL_REVIEW,
        "under_review": AssessmentStatus.UNDERWRITING_REVIEW,
        "request_information": AssessmentStatus.ADDITIONAL_INFORMATION_REQUIRED,
        "provide_information": AssessmentStatus.SUBMITTED,
        "refer": AssessmentStatus.REFERRED,
        "withdraw": AssessmentStatus.WITHDRAWN,
        "expire": AssessmentStatus.EXPIRED,
    }[action]
    assessment.status = target
    assessment.save(update_fields=["status", "updated_at"])
    record_event(assessment, action, actor=actor, from_status=from_status, to_status=target, request=request)
    _sync_application(assessment, actor, request=request)
    if action == "request_information":
        create_document_requirements(assessment, actor, request=request)
    if action in {"refer", "request_information", "withdraw", "expire"}:
        _notify(assessment, action)
    return assessment


@transaction.atomic
def create_document_requirements(assessment, actor, request=None):
    required = (assessment.recommendation or {}).get("required_documents") or []
    created = []
    for item in required:
        key = str(item.get("key") or item.get("document_type"))[:80]
        due_days = item.get("due_days")
        requirement, made = UnderwritingDocumentRequirement.objects.get_or_create(
            assessment=assessment,
            key=key,
            defaults={
                "document_type": item.get("document_type", key),
                "label": item.get("label", key.replace("_", " ").title()),
                "instructions": item.get("instructions", ""),
                "required": bool(item.get("required", True)),
                "sensitivity": (
                    UnderwritingDocumentRequirement.Sensitivity.SENSITIVE
                    if item.get("sensitive")
                    else UnderwritingDocumentRequirement.Sensitivity.STANDARD
                ),
                "due_at": timezone.now() + timedelta(days=due_days) if due_days else None,
                "requested_by": actor,
            },
        )
        if made:
            created.append(requirement)
    if created:
        record_event(
            assessment,
            "document_requirements_created",
            actor=actor,
            from_status=assessment.status,
            to_status=assessment.status,
            metadata={"count": len(created)},
            request=request,
        )
    return created


@transaction.atomic
def submit_document_requirement(requirement, document, actor, request=None):
    from apps.dynamic_quotation.permissions import assert_document_access

    assessment = requirement.assessment
    if document.quotation_id != assessment.quotation_id:
        raise ValidationError("The document does not belong to this underwriting case")
    is_customer = assessment.customer_id == actor.id
    is_broker = broker_can_view(actor, assessment)
    if not is_customer and not is_broker:
        assert_document_access(actor, document)
    if document.sensitivity == "sensitive":
        has_consent = assessment.quotation.consents.filter(
            withdrawn_at__isnull=True,
            granted_at__isnull=False,
        ).exists()
        if not has_consent:
            raise PermissionDenied("Sensitive documents require active customer consent")
    requirement.submitted_document = document
    requirement.submitted_at = timezone.now()
    requirement.status = UnderwritingDocumentRequirement.Status.SUBMITTED
    requirement.reviewer_note = ""
    requirement.save(update_fields=["submitted_document", "submitted_at", "status", "reviewer_note", "updated_at"])
    record_event(requirement.assessment, "document_submitted", actor=actor, from_status="requested", to_status="submitted", metadata={"requirement_id": str(requirement.id), "document_id": str(document.id)}, request=request)
    return requirement


@transaction.atomic
def review_document_requirement(requirement, verified, actor, note="", request=None):
    note = (note or "").strip()
    if requirement.status != UnderwritingDocumentRequirement.Status.SUBMITTED:
        raise ValidationError("Only submitted documents can be reviewed")
    if not verified and not note:
        raise ValidationError("A reviewer note is required when rejecting a document")
    requirement.status = (
        UnderwritingDocumentRequirement.Status.VERIFIED
        if verified
        else UnderwritingDocumentRequirement.Status.REJECTED
    )
    requirement.reviewed_by = actor
    requirement.reviewed_at = timezone.now()
    requirement.reviewer_note = note
    requirement.save(update_fields=["status", "reviewed_by", "reviewed_at", "reviewer_note", "updated_at"])
    record_event(requirement.assessment, "document_reviewed", actor=actor, from_status="submitted", to_status=requirement.status, metadata={"requirement_id": str(requirement.id)}, request=request)
    return requirement


def _amount_or_none(assessment):
    value = (assessment.assessment_summary or {}).get("exposure_amount")
    if value in (None, ""):
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError("The underwriting exposure amount is invalid")
    if not number.is_finite():
        raise ValidationError("The underwriting exposure amount is invalid")
    return number


@transaction.atomic
def record_decision(assessment, outcome, actor, reason="", notes="", conditions=None, request=None):
    if assessment.is_final:
        raise ValidationError("A final underwriting assessment cannot be decided again")
    if outcome not in Decision.values:
        raise ValidationError("Unsupported underwriting decision")
    if outcome == Decision.DECLINED and not reason:
        raise ValidationError("A reason is required when declining an assessment")
    if outcome == Decision.APPROVED_WITH_CONDITIONS and not conditions:
        raise ValidationError("Approval with conditions requires at least one condition")
    authority = authority_for(actor, assessment, outcome=outcome)
    amount = _amount_or_none(assessment)
    if authority.max_sum_insured is not None and (amount is None or amount > authority.max_sum_insured):
        raise ValidationError("This assessment exceeds your configured underwriting authority")

    from_status = assessment.status
    status = {
        Decision.APPROVED: AssessmentStatus.APPROVED,
        Decision.APPROVED_WITH_CONDITIONS: AssessmentStatus.APPROVED_WITH_CONDITIONS,
        Decision.DECLINED: AssessmentStatus.DECLINED,
        Decision.PENDING_EXTERNAL_ASSESSMENT: AssessmentStatus.REFERRED,
    }[outcome]
    assessment.status = status
    assessment.decision = outcome
    assessment.decision_reason = reason
    assessment.decision_notes = notes
    assessment.authority_role = authority.role
    assessment.decided_by = actor
    assessment.decided_at = timezone.now()
    assessment.save(
        update_fields=[
            "status",
            "decision",
            "decision_reason",
            "decision_notes",
            "authority_role",
            "decided_by",
            "decided_at",
            "updated_at",
        ]
    )
    for condition in conditions or []:
        due_days = condition.get("due_days")
        UnderwritingCondition.objects.create(
            assessment=assessment,
            kind=condition.get("kind", UnderwritingCondition.Kind.CONDITION),
            title=condition["title"],
            description=condition.get("description", ""),
            required_action=condition.get("required_action", ""),
            due_at=timezone.now() + timedelta(days=due_days) if due_days else None,
            created_by=actor,
        )
    record_event(
        assessment,
        "decided",
        actor=actor,
        from_status=from_status,
        to_status=status,
        metadata={"decision": outcome, "authority_role": authority.role},
        request=request,
    )
    _sync_application(assessment, actor, request=request)
    if outcome in {Decision.APPROVED, Decision.APPROVED_WITH_CONDITIONS}:
        _notify(assessment, "approve")
    elif outcome == Decision.DECLINED:
        _notify(assessment, "decline")
    elif outcome == Decision.PENDING_EXTERNAL_ASSESSMENT:
        _notify(assessment, "external_assessment")
    return assessment


@transaction.atomic
def update_condition(condition, action, actor, request=None):
    if action not in {"satisfy", "waive"}:
        raise ValidationError("Unsupported condition action")
    if condition.status != UnderwritingCondition.Status.PENDING:
        raise ValidationError("Only pending conditions can be updated")
    condition.status = (
        UnderwritingCondition.Status.SATISFIED if action == "satisfy" else UnderwritingCondition.Status.WAIVED
    )
    condition.reviewed_by = actor
    condition.reviewed_at = timezone.now()
    condition.save(update_fields=["status", "reviewed_by", "reviewed_at", "updated_at"])
    record_event(condition.assessment, f"condition_{action}", actor=actor, from_status="pending", to_status=condition.status, metadata={"condition_id": str(condition.id)}, request=request)
    return condition


@transaction.atomic
def expire_due_assessments(request=None):
    now = timezone.now()
    expired = UnderwritingAssessment.objects.filter(expires_at__lt=now).exclude(
        status__in={
            AssessmentStatus.APPROVED,
            AssessmentStatus.APPROVED_WITH_CONDITIONS,
            AssessmentStatus.DECLINED,
            AssessmentStatus.WITHDRAWN,
            AssessmentStatus.EXPIRED,
        }
    )
    count = 0
    for assessment in expired:
        from_status = assessment.status
        assessment.status = AssessmentStatus.EXPIRED
        assessment.save(update_fields=["status", "updated_at"])
        record_event(assessment, "expire", from_status=from_status, to_status=AssessmentStatus.EXPIRED, request=request)
        _notify(assessment, "expire")
        count += 1
    return count


def notify_upcoming_expiry(days=3):
    start = timezone.now()
    end = start + timedelta(days=days)
    count = 0
    for assessment in UnderwritingAssessment.objects.filter(expires_at__gte=start, expires_at__lte=end).exclude(status__in={"approved", "approved_with_conditions", "declined", "withdrawn", "expired"}):
        _notify(assessment, "upcoming_expiry")
        count += 1
    return count
