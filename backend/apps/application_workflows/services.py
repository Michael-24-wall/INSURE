from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.audit.services import log_action
from apps.common.models import is_platform_admin
from apps.notifications.services import notify
from apps.organizations.permissions import membership_for

from .categories import APPLICATION_SCHEMA_VERSION, get_application_schema, validate_application_data
from .models import (
    ApplicationCategoryData,
    ApplicationDecision,
    ApplicationDocument,
    ApplicationDocumentRequirement,
    ApplicationIssuanceHandoff,
    ApplicationNote,
    ApplicationWorkflow,
    ApplicationWorkflowEvent,
    WorkflowStatus,
)

ALLOWED_TRANSITIONS = {
    "submit": ({WorkflowStatus.DRAFT}, WorkflowStatus.SUBMITTED),
    "start_validation": ({WorkflowStatus.SUBMITTED}, WorkflowStatus.VALIDATION_PENDING),
    "require_documents": (
        {
            WorkflowStatus.DRAFT,
            WorkflowStatus.SUBMITTED,
            WorkflowStatus.VALIDATION_PENDING,
            WorkflowStatus.UNDERWRITING_REVIEW,
            WorkflowStatus.INFORMATION_REQUIRED,
            WorkflowStatus.PENDING_INSURER_DECISION,
        },
        WorkflowStatus.DOCUMENTS_REQUIRED,
    ),
    "documents_submitted": (
        {WorkflowStatus.DOCUMENTS_REQUIRED, WorkflowStatus.DOCUMENTS_UNDER_REVIEW},
        WorkflowStatus.DOCUMENTS_SUBMITTED,
    ),
    "review_documents": ({WorkflowStatus.DOCUMENTS_SUBMITTED}, WorkflowStatus.DOCUMENTS_UNDER_REVIEW),
    "documents_verified": ({WorkflowStatus.DOCUMENTS_UNDER_REVIEW}, WorkflowStatus.UNDERWRITING_REVIEW),
    "require_information": (
        {
            WorkflowStatus.VALIDATION_PENDING,
            WorkflowStatus.UNDERWRITING_REVIEW,
            WorkflowStatus.PENDING_INSURER_DECISION,
        },
        WorkflowStatus.INFORMATION_REQUIRED,
    ),
    "information_submitted": ({WorkflowStatus.INFORMATION_REQUIRED}, WorkflowStatus.SUBMITTED),
    "start_underwriting": (
        {
            WorkflowStatus.SUBMITTED,
            WorkflowStatus.VALIDATION_PENDING,
            WorkflowStatus.DOCUMENTS_UNDER_REVIEW,
            WorkflowStatus.UNDERWRITING_REVIEW,
        },
        WorkflowStatus.UNDERWRITING_REVIEW,
    ),
    "send_decision": ({WorkflowStatus.UNDERWRITING_REVIEW}, WorkflowStatus.PENDING_INSURER_DECISION),
    "approve": (
        {WorkflowStatus.UNDERWRITING_REVIEW, WorkflowStatus.PENDING_INSURER_DECISION},
        WorkflowStatus.APPROVED,
    ),
    "approve_with_conditions": (
        {WorkflowStatus.UNDERWRITING_REVIEW, WorkflowStatus.PENDING_INSURER_DECISION},
        WorkflowStatus.APPROVED_WITH_CONDITIONS,
    ),
    "decline": (
        {WorkflowStatus.UNDERWRITING_REVIEW, WorkflowStatus.PENDING_INSURER_DECISION},
        WorkflowStatus.DECLINED,
    ),
    "withdraw": (
        {
            WorkflowStatus.DRAFT,
            WorkflowStatus.SUBMITTED,
            WorkflowStatus.VALIDATION_PENDING,
            WorkflowStatus.DOCUMENTS_REQUIRED,
            WorkflowStatus.DOCUMENTS_SUBMITTED,
            WorkflowStatus.DOCUMENTS_UNDER_REVIEW,
            WorkflowStatus.INFORMATION_REQUIRED,
            WorkflowStatus.UNDERWRITING_REVIEW,
            WorkflowStatus.PENDING_INSURER_DECISION,
        },
        WorkflowStatus.WITHDRAWN,
    ),
    "expire": (
        {
            WorkflowStatus.DRAFT,
            WorkflowStatus.SUBMITTED,
            WorkflowStatus.VALIDATION_PENDING,
            WorkflowStatus.DOCUMENTS_REQUIRED,
            WorkflowStatus.DOCUMENTS_SUBMITTED,
            WorkflowStatus.DOCUMENTS_UNDER_REVIEW,
            WorkflowStatus.INFORMATION_REQUIRED,
            WorkflowStatus.UNDERWRITING_REVIEW,
            WorkflowStatus.PENDING_INSURER_DECISION,
        },
        WorkflowStatus.EXPIRED,
    ),
    "ready_for_issuance": (
        {WorkflowStatus.APPROVED, WorkflowStatus.APPROVED_WITH_CONDITIONS},
        WorkflowStatus.READY_FOR_POLICY_ISSUANCE,
    ),
    "policy_issued": ({WorkflowStatus.READY_FOR_POLICY_ISSUANCE}, WorkflowStatus.POLICY_ISSUED),
}


NOTIFICATION_TEXT = {
    "submit": ("Application submitted", "Your insurance application has been submitted."),
    "start_validation": ("Application validation started", "Your application is being validated."),
    "require_documents": ("Documents required", "Additional documents are required for your application."),
    "documents_submitted": ("Documents submitted", "Your application documents were submitted for review."),
    "documents_verified": ("Documents verified", "Your application documents have been verified."),
    "require_information": ("Information required", "Additional information is required for your application."),
    "start_underwriting": ("Underwriting started", "Your application is in underwriting review."),
    "send_decision": ("Decision pending", "Your application is awaiting an insurer decision."),
    "approve": ("Application approved", "Your application has been approved."),
    "approve_with_conditions": ("Application approved with conditions", "Your application has been approved with conditions."),
    "decline": ("Application declined", "A decision has been recorded for your application."),
    "withdraw": ("Application withdrawn", "Your application has been withdrawn."),
    "expire": ("Application expired", "Your application has expired."),
    "ready_for_issuance": ("Ready for policy issuance", "Your application is ready for the policy issuance handoff."),
    "policy_issued": ("Policy issued", "Your policy has been issued and is available in your policies."),
}


def _validation_error(error):
    if hasattr(error, "message_dict") and error.message_dict:
        return ValidationError(error.message_dict)
    return ValidationError(getattr(error, "messages", [str(error)]))


def record_event(workflow, action, actor=None, from_status="", to_status="", reason="", metadata=None, request=None):
    event = ApplicationWorkflowEvent.objects.create(
        workflow=workflow,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        from_status=from_status,
        to_status=to_status,
        reason=reason,
        metadata=metadata or {},
    )
    log_action(
        actor,
        "APPLICATION_WORKFLOW_EVENT",
        entity=workflow,
        changes={"action": action, "from_status": from_status, "to_status": to_status, "event_id": str(event.id)},
        request=request,
    )
    return event


def _notify_workflow(workflow, action, recipients=None):
    title, message = NOTIFICATION_TEXT.get(action, ("Application updated", "Your application has been updated."))
    users = list(recipients or [])
    if workflow.customer_id:
        users.append(workflow.customer)
    if workflow.assigned_to_id and action in {"require_documents", "require_information", "start_underwriting"}:
        users.append(workflow.assigned_to)
    seen = set()
    for user in users:
        if user and user.id not in seen:
            seen.add(user.id)
            notify(user, title, message, category="application", link=f"/app/applications/{workflow.id}")


def _attribution_for(quotation):
    from apps.customer_attribution.models import CustomerAttribution

    attribution = (
        CustomerAttribution.objects.filter(
            customer=quotation.customer,
            insurer=quotation.insurer,
            status=CustomerAttribution.Status.ACTIVE,
            consent_granted=True,
        )
        .order_by("-created_at")
        .first()
    )
    snapshot = dict(quotation.attribution_snapshot or {})
    consent = dict(quotation.consent_snapshot or {})
    if attribution:
        snapshot.update(
            {
                "attribution_id": str(attribution.id),
                "attribution_reference": attribution.reference,
                "broker_id": str(attribution.broker_id),
                "broker_name": attribution.broker.display_name,
                "consent_granted": attribution.consent_granted,
                "consent_version": attribution.consent_version,
                "consent_at": attribution.consent_at.isoformat() if attribution.consent_at else None,
            }
        )
    snapshot["quotation_consent"] = consent
    return attribution, snapshot


def validate_application_creation(quotation):
    from apps.dynamic_quotation.models import DynamicQuotation
    from apps.insurance.models import InsurerCategoryAuthorisation
    from apps.product_catalog.models import InsuranceProduct

    if quotation.status != DynamicQuotation.Status.QUOTED:
        raise ValidationError("Only quoted requests can become applications")
    if quotation.expires_at and quotation.expires_at <= timezone.now():
        raise ValidationError("Expired quotations cannot become applications")
    product = quotation.product
    if product.status != InsuranceProduct.Status.PUBLISHED or not product.is_active:
        raise ValidationError("The selected product is not published and active")
    if not product.category_profile.active:
        raise ValidationError("The selected insurance category is not active")
    authorised = InsurerCategoryAuthorisation.objects.filter(
        insurer=quotation.insurer,
        category=product.category_profile.category,
        status=InsurerCategoryAuthorisation.Status.APPROVED,
    ).first()
    if not authorised or not authorised.is_valid:
        raise ValidationError("The insurer is not currently authorised for this insurance category")
    return quotation


@transaction.atomic
def ensure_workflow(application, actor=None, request=None):
    existing = ApplicationWorkflow.objects.filter(application=application).first()
    if existing:
        return existing
    quotation = application.quotation
    attribution, attribution_snapshot = _attribution_for(quotation)
    product = application.product
    workflow = ApplicationWorkflow.objects.create(
        application=application,
        category_profile=product.category_profile,
        category_code=product.category_profile.stable_code,
        status=WorkflowStatus.DRAFT,
        application_schema_version=APPLICATION_SCHEMA_VERSION,
        quotation_schema_version=quotation.questionnaire_schema.version,
        product_version_number=application.product_version.version_number,
        product_snapshot=dict(quotation.product_snapshot or {}),
        quotation_snapshot={
            "reference": quotation.reference,
            "answers": dict(quotation.answers or {}),
            "questionnaire_snapshot": dict(quotation.questionnaire_snapshot or {}),
            "eligibility_result": quotation.eligibility_result,
            "pricing_status": quotation.pricing_status,
            "currency": quotation.currency,
        },
        attribution_snapshot=attribution_snapshot,
        attribution=attribution,
        submitted_at=application.submitted_at,
    )
    ApplicationCategoryData.objects.create(
        workflow=workflow,
        schema_code=workflow.category_code,
        schema_version=workflow.application_schema_version,
        data={},
    )
    generate_document_requirements(workflow, actor=actor, request=request)
    record_event(
        workflow,
        "created",
        actor=actor,
        from_status="",
        to_status=workflow.status,
        metadata={
            "application_reference": application.reference,
            "quotation_reference": quotation.reference,
            "underwriting_reference": workflow.underwriting_reference,
        },
        request=request,
    )
    return workflow


@transaction.atomic
def create_application_from_quotation(quotation, actor, notes="", request=None):
    from apps.dynamic_quotation.services import convert_to_application

    validate_application_creation(quotation)
    application = convert_to_application(quotation, actor, notes=notes, request=request)
    workflow = ensure_workflow(application, actor=actor, request=request)
    _notify_workflow(workflow, "submit")
    return workflow


def transition_status(workflow, action, actor=None, reason="", metadata=None, request=None):
    if action not in ALLOWED_TRANSITIONS:
        raise ValidationError("Unsupported application workflow action")
    sources, target = ALLOWED_TRANSITIONS[action]
    if workflow.status not in sources:
        raise ValidationError("This application cannot perform that action at its current stage")
    from_status = workflow.status
    workflow.status = target
    workflow.last_transition_at = timezone.now()
    if action == "submit":
        workflow.submitted_at = timezone.now()
        workflow.application.submitted_at = workflow.submitted_at
        workflow.application.save(update_fields=["submitted_at", "updated_at"])
    workflow.save()
    record_event(
        workflow,
        action,
        actor=actor,
        from_status=from_status,
        to_status=target,
        reason=reason,
        metadata=metadata,
        request=request,
    )
    _notify_workflow(workflow, action)
    return workflow


def _form_data(workflow):
    try:
        return workflow.category_data
    except ApplicationCategoryData.DoesNotExist:
        return ApplicationCategoryData.objects.create(
            workflow=workflow,
            schema_code=workflow.category_code,
            schema_version=workflow.application_schema_version,
            data={},
        )


def update_application_details(workflow, data, actor=None, request=None):
    category_data = _form_data(workflow)
    try:
        validate_application_data(category_data.schema_code, category_data.schema_version, data)
    except DjangoValidationError as error:
        raise _validation_error(error)
    schema = get_application_schema(category_data.schema_code, category_data.schema_version)
    required_keys = [
        definition["key"]
        for definition in schema["sections"]
        for definition in definition["fields"]
        if definition.get("required")
    ]
    present = [key for key in required_keys if data.get(key) not in (None, "", [], {})]
    category_data.data = data
    category_data.completeness = {
        "required_fields": len(required_keys),
        "completed_fields": len(present),
        "complete": len(present) == len(required_keys),
    }
    category_data.updated_by = actor if getattr(actor, "is_authenticated", False) else None
    category_data.save()
    record_event(workflow, "details_updated", actor=actor, from_status=workflow.status, to_status=workflow.status, request=request)
    return category_data


def generate_document_requirements(workflow, actor=None, request=None):
    application = workflow.application
    schema = get_application_schema(workflow.category_code)
    created = []
    product_schema_version = application.product.version
    product_documents = application.product.required_documents.all()
    for item in product_documents:
        requirement, made = ApplicationDocumentRequirement.objects.get_or_create(
            workflow=workflow,
            key=f"product:{item.id}",
            defaults={
                "document_type": item.name,
                "label": item.name,
                "instructions": item.description,
                "required": bool(item.is_mandatory),
                "source": ApplicationDocumentRequirement.Source.PRODUCT_CATALOG,
                "source_reference": str(item.id),
                "product_schema_version": product_schema_version,
                "requested_by": actor if getattr(actor, "is_authenticated", False) else None,
            },
        )
        if made:
            created.append(requirement)

    case = workflow.underwriting_case
    if case:
        for item in (case.recommendation or {}).get("required_documents", []):
            key = str(item.get("key") or item.get("document_type") or "underwriting")
            requirement, made = ApplicationDocumentRequirement.objects.get_or_create(
                workflow=workflow,
                key=f"underwriting:{key}",
                defaults={
                    "document_type": item.get("document_type", key),
                    "label": item.get("label", key.replace("_", " ").title()),
                    "instructions": item.get("instructions", ""),
                    "required": bool(item.get("required", True)),
                    "sensitivity": (
                        ApplicationDocumentRequirement.Sensitivity.SENSITIVE
                        if item.get("sensitive")
                        else ApplicationDocumentRequirement.Sensitivity.STANDARD
                    ),
                    "source": ApplicationDocumentRequirement.Source.UNDERWRITING,
                    "source_reference": key,
                    "product_schema_version": product_schema_version,
                    "requested_by": actor if getattr(actor, "is_authenticated", False) else None,
                },
            )
            if made:
                created.append(requirement)

    configured_types = {item.document_type.lower() for item in workflow.document_requirements.all()}
    for item in schema["documents"]:
        if item["document_type"].lower() in configured_types:
            continue
        requirement, made = ApplicationDocumentRequirement.objects.get_or_create(
            workflow=workflow,
            key=f"category:{item['key']}",
            defaults={
                "document_type": item["document_type"],
                "label": item["label"],
                "instructions": item.get("instructions", ""),
                "required": False,
                "source": ApplicationDocumentRequirement.Source.CATEGORY_STRUCTURE,
                "source_reference": item["key"],
                "product_schema_version": workflow.application_schema_version,
                "requested_by": actor if getattr(actor, "is_authenticated", False) else None,
            },
        )
        if made:
            created.append(requirement)
    if created:
        record_event(
            workflow,
            "document_requirements_generated",
            actor=actor,
            from_status=workflow.status,
            to_status=workflow.status,
            metadata={"count": len(created)},
            request=request,
        )
    return created


def required_document_blockers(workflow):
    blockers = []
    for requirement in workflow.document_requirements.filter(required=True).exclude(
        status__in=[
            ApplicationDocumentRequirement.Status.VERIFIED,
            ApplicationDocumentRequirement.Status.WAIVED,
        ]
    ):
        blockers.append(
            {
                "requirement_id": str(requirement.id),
                "document_type": requirement.document_type,
                "label": requirement.label,
                "status": requirement.status,
            }
        )
    return blockers


def _form_blockers(workflow):
    try:
        completeness = workflow.category_data.completeness or {}
    except ApplicationCategoryData.DoesNotExist:
        return [{"field": "form", "reason": "Application details have not been saved"}]
    if completeness.get("complete"):
        return []
    return [{"field": "form", "reason": "Required application details are incomplete"}]


@transaction.atomic
def submit_application(workflow, actor=None, request=None):
    form_blockers = _form_blockers(workflow)
    if form_blockers:
        raise ValidationError({"incomplete_details": form_blockers})
    missing_documents = required_document_blockers(workflow)
    if missing_documents:
        if workflow.status != WorkflowStatus.DOCUMENTS_REQUIRED:
            transition_status(workflow, "require_documents", actor=actor, reason="Required documents are missing", request=request)
        record_event(
            workflow,
            "submission_blocked",
            actor=actor,
            from_status=workflow.status,
            to_status=workflow.status,
            reason="Required documents are missing",
            metadata={"missing_documents": missing_documents},
            request=request,
        )
        return workflow
    if workflow.status == WorkflowStatus.DRAFT:
        transition_status(workflow, "submit", actor=actor, request=request)
    if workflow.status == WorkflowStatus.SUBMITTED:
        transition_status(workflow, "start_validation", actor=actor, request=request)
    ensure_underwriting_case(workflow, actor=actor, request=request)
    if workflow.status in {
        WorkflowStatus.VALIDATION_PENDING,
        WorkflowStatus.DOCUMENTS_UNDER_REVIEW,
        WorkflowStatus.UNDERWRITING_REVIEW,
    }:
        transition_status(workflow, "start_underwriting", actor=actor, request=request)
    generate_document_requirements(workflow, actor=actor, request=request)
    return workflow


def ensure_underwriting_case(workflow, actor=None, request=None):
    from apps.underwriting.services import create_assessment

    case = workflow.underwriting_case
    if case:
        workflow.underwriting_reference = case.reference
        workflow.save(update_fields=["underwriting_reference", "updated_at"])
        return case
    case = create_assessment(workflow.application, actor=actor, request=request)
    workflow.underwriting_reference = case.reference
    workflow.save(update_fields=["underwriting_reference", "updated_at"])
    generate_document_requirements(workflow, actor=actor, request=request)
    return case


@transaction.atomic
def request_documents(workflow, items, actor, due_at=None, request=None):
    if not items:
        raise ValidationError("At least one document request is required")
    created = []
    for item in items:
        key = str(item.get("key") or item.get("document_type"))[:80]
        if not key or not item.get("document_type"):
            raise ValidationError("Document requests require a key and document type")
        requirement, _ = ApplicationDocumentRequirement.objects.update_or_create(
            workflow=workflow,
            key=f"manual:{key}",
            defaults={
                "document_type": item["document_type"],
                "label": item.get("label", key.replace("_", " ").title()),
                "instructions": item.get("instructions", ""),
                "required": bool(item.get("required", True)),
                "sensitivity": (
                    ApplicationDocumentRequirement.Sensitivity.SENSITIVE
                    if item.get("sensitive")
                    else ApplicationDocumentRequirement.Sensitivity.STANDARD
                ),
                "source": ApplicationDocumentRequirement.Source.MANUAL,
                "source_reference": key,
                "status": ApplicationDocumentRequirement.Status.REQUESTED,
                "due_at": due_at,
                "requested_by": actor,
            },
        )
        created.append(requirement)
    if workflow.status != WorkflowStatus.DOCUMENTS_REQUIRED:
        transition_status(workflow, "require_documents", actor=actor, request=request)
    return created


@transaction.atomic
def submit_document(workflow, requirement, uploaded_file, actor, request=None):
    if requirement.workflow_id != workflow.id:
        raise ValidationError("The document requirement does not belong to this application")
    version = (
        ApplicationDocument.objects.filter(workflow=workflow, document_type=requirement.document_type).aggregate(
            max_version=Max("version")
        )["max_version"]
        or 0
    ) + 1
    ApplicationDocument.objects.filter(
        workflow=workflow,
        document_type=requirement.document_type,
        is_current=True,
    ).update(is_current=False, verification_status=ApplicationDocument.VerificationStatus.REPLACED)
    document = ApplicationDocument.objects.create(
        workflow=workflow,
        requirement=requirement,
        uploaded_by=actor if getattr(actor, "is_authenticated", False) else None,
        document_type=requirement.document_type,
        file=uploaded_file,
        original_name=getattr(uploaded_file, "name", "document"),
        content_type=getattr(uploaded_file, "content_type", "") or "",
        size=getattr(uploaded_file, "size", 0) or 0,
        sensitivity=requirement.sensitivity,
        version=version,
        metadata={"requirement_key": requirement.key, "source": requirement.source},
    )
    requirement.submitted_document = document
    requirement.status = ApplicationDocumentRequirement.Status.SUBMITTED
    requirement.submitted_at = timezone.now()
    requirement.reviewer_note = ""
    requirement.save(
        update_fields=["submitted_document", "status", "submitted_at", "reviewer_note", "updated_at"]
    )
    record_event(
        workflow,
        "document_submitted",
        actor=actor,
        from_status=workflow.status,
        to_status=workflow.status,
        metadata={"document_id": str(document.id), "requirement_id": str(requirement.id), "version": version},
        request=request,
    )
    _link_underwriting_document(requirement, document, actor, request=request)
    if workflow.status in {WorkflowStatus.DOCUMENTS_REQUIRED, WorkflowStatus.DOCUMENTS_UNDER_REVIEW}:
        transition_status(workflow, "documents_submitted", actor=actor, request=request)
    return document


def _link_underwriting_document(requirement, document, actor, request=None):
    if requirement.source != ApplicationDocumentRequirement.Source.UNDERWRITING:
        return None
    case = requirement.workflow.underwriting_case
    if not case:
        return None
    from apps.dynamic_quotation.models import QuotationDocument
    from apps.underwriting.models import UnderwritingDocumentRequirement
    from apps.underwriting.services import submit_document_requirement

    legacy_requirement = UnderwritingDocumentRequirement.objects.filter(
        assessment=case,
        key=requirement.source_reference,
    ).first()
    if not legacy_requirement:
        return None
    legacy_document = QuotationDocument.objects.create(
        quotation=case.quotation,
        uploaded_by=actor if getattr(actor, "is_authenticated", False) else None,
        document_type=requirement.document_type,
        file=document.file.name,
        original_name=document.original_name,
        content_type=document.content_type,
        size=document.size,
        sensitivity=(
            QuotationDocument.Sensitivity.SENSITIVE
            if requirement.sensitivity == ApplicationDocumentRequirement.Sensitivity.SENSITIVE
            else QuotationDocument.Sensitivity.STANDARD
        ),
    )
    try:
        return submit_document_requirement(legacy_requirement, legacy_document, actor, request=request)
    except (PermissionDenied, ValidationError):
        return None


@transaction.atomic
def review_document(workflow, document, verified, note, actor, request=None):
    note = (note or "").strip()
    if not verified and not note:
        raise ValidationError({"note": "A reason is required when rejecting a document."})
    if document.workflow_id != workflow.id:
        raise ValidationError("The document does not belong to this application")
    document.verification_status = (
        ApplicationDocument.VerificationStatus.VERIFIED
        if verified
        else ApplicationDocument.VerificationStatus.REJECTED
    )
    document.verified_by = actor
    document.verified_at = timezone.now()
    document.reviewer_note = note
    document.save(
        update_fields=["verification_status", "verified_by", "verified_at", "reviewer_note", "updated_at"]
    )
    requirement = document.requirement
    if requirement:
        requirement.status = (
            ApplicationDocumentRequirement.Status.VERIFIED
            if verified
            else ApplicationDocumentRequirement.Status.REJECTED
        )
        requirement.reviewed_by = actor
        requirement.reviewed_at = timezone.now()
        requirement.reviewer_note = note
        requirement.save(
            update_fields=["status", "reviewed_by", "reviewed_at", "reviewer_note", "updated_at"]
        )
        _review_underwriting_document(requirement, verified, actor, note, request=request)
    if workflow.status == WorkflowStatus.DOCUMENTS_SUBMITTED:
        transition_status(workflow, "review_documents", actor=actor, request=request)
    if not required_document_blockers(workflow) and workflow.status == WorkflowStatus.DOCUMENTS_UNDER_REVIEW:
        workflow.documents_reviewed_at = timezone.now()
        workflow.save(update_fields=["documents_reviewed_at", "updated_at"])
        transition_status(workflow, "documents_verified", actor=actor, request=request)
    return document


def _review_underwriting_document(requirement, verified, actor, note, request=None):
    if requirement.source != ApplicationDocumentRequirement.Source.UNDERWRITING:
        return None
    case = requirement.workflow.underwriting_case
    if not case:
        return None
    from apps.underwriting.models import UnderwritingDocumentRequirement
    from apps.underwriting.services import review_document_requirement

    legacy_requirement = UnderwritingDocumentRequirement.objects.filter(
        assessment=case,
        key=requirement.source_reference,
    ).first()
    if not legacy_requirement or not legacy_requirement.submitted_document:
        return None
    return review_document_requirement(legacy_requirement, verified, actor, note=note, request=request)


@transaction.atomic
def request_information(workflow, actor, reason, request=None):
    if not reason:
        raise ValidationError("A reason is required when requesting information")
    case = workflow.underwriting_case
    if case:
        from apps.underwriting.services import transition_assessment

        transition_assessment(case, "request_information", actor, reason=reason, request=request)
    transition_status(workflow, "require_information", actor=actor, reason=reason, request=request)
    return workflow


@transaction.atomic
def submit_information(workflow, actor=None, reason="", request=None):
    blockers = _form_blockers(workflow)
    if blockers:
        raise ValidationError({"incomplete_details": blockers})
    case = workflow.underwriting_case
    if case:
        from apps.underwriting.services import transition_assessment

        transition_assessment(case, "provide_information", actor, reason=reason, request=request)
    transition_status(workflow, "information_submitted", actor=actor, reason=reason, request=request)
    return workflow


@transaction.atomic
def assign_application(workflow, target, actor, reason="", request=None):
    if target.id == workflow.assigned_to_id:
        return workflow
    case = workflow.underwriting_case
    if case:
        from apps.underwriting.services import assign_assessment

        assign_assessment(case, target, actor, reason=reason, request=request)
    workflow.assigned_to = target
    workflow.assigned_by = actor
    workflow.assigned_at = timezone.now()
    workflow.assignment_reason = reason
    workflow.save(update_fields=["assigned_to", "assigned_by", "assigned_at", "assignment_reason", "updated_at"])
    record_event(
        workflow,
        "assigned",
        actor=actor,
        from_status=workflow.status,
        to_status=workflow.status,
        reason=reason,
        metadata={"assignee_id": str(target.id)},
        request=request,
    )
    notify(target, "Application assigned", "An insurance application has been assigned to you.", category="application", link=f"/insurer/applications/{workflow.id}")
    return workflow


@transaction.atomic
def start_underwriting_review(workflow, actor, request=None):
    case = workflow.underwriting_case
    if case and case.status in {"not_started", "submitted"}:
        from apps.underwriting.services import transition_assessment

        transition_assessment(case, "start_review", actor, request=request)
    if workflow.status != WorkflowStatus.UNDERWRITING_REVIEW:
        transition_status(workflow, "start_underwriting", actor=actor, request=request)
    return workflow


@transaction.atomic
def send_for_decision(workflow, actor, request=None):
    if workflow.status != WorkflowStatus.UNDERWRITING_REVIEW:
        start_underwriting_review(workflow, actor, request=request)
    return transition_status(workflow, "send_decision", actor=actor, request=request)


def _pending_condition_blockers(case):
    if not case:
        return []
    return [
        {
            "condition_id": str(condition.id),
            "title": condition.title,
            "kind": condition.kind,
        }
        for condition in case.conditions.filter(status="pending")
    ]


def issuance_readiness(workflow):
    blockers = []
    blockers.extend(_form_blockers(workflow))
    blockers.extend(required_document_blockers(workflow))
    blockers.extend(_pending_condition_blockers(workflow.underwriting_case))
    case = workflow.underwriting_case
    if not case or case.decision not in {"approved", "approved_with_conditions"}:
        blockers.append({"field": "underwriting", "reason": "No final approval decision is recorded"})
    if workflow.status not in {
        WorkflowStatus.APPROVED,
        WorkflowStatus.APPROVED_WITH_CONDITIONS,
        WorkflowStatus.READY_FOR_POLICY_ISSUANCE,
    }:
        blockers.append({"field": "status", "reason": "The application is not in an approved state"})
    return {"ready": not blockers, "blockers": blockers}


@transaction.atomic
def record_application_decision(workflow, outcome, actor, reason="", notes="", conditions=None, request=None):
    from apps.underwriting.services import record_decision

    case = workflow.underwriting_case
    if not case:
        raise ValidationError("The application has no underwriting case")
    if outcome == ApplicationDecision.Outcome.DECLINED and not reason:
        raise ValidationError("A reason is required when declining an application")
    if outcome == ApplicationDecision.Outcome.APPROVED_WITH_CONDITIONS and not conditions:
        raise ValidationError("Approval with conditions requires at least one condition")
    assessment = record_decision(
        case,
        outcome,
        actor,
        reason=reason,
        notes=notes,
        conditions=conditions,
        request=request,
    )
    action = {
        ApplicationDecision.Outcome.APPROVED: "approve",
        ApplicationDecision.Outcome.APPROVED_WITH_CONDITIONS: "approve_with_conditions",
        ApplicationDecision.Outcome.DECLINED: "decline",
    }.get(outcome)
    if action and workflow.status in ALLOWED_TRANSITIONS[action][0]:
        transition_status(workflow, action, actor=actor, reason=reason, request=request)
    else:
        record_event(workflow, action or "decision_recorded", actor=actor, from_status=workflow.status, to_status=workflow.status, reason=reason, request=request)
    decision = ApplicationDecision.objects.create(
        workflow=workflow,
        outcome=outcome,
        reason=reason,
        notes=notes,
        conditions=conditions or [],
        authority_role=assessment.authority_role,
        decided_by=actor,
        decided_at=timezone.now(),
        decision_snapshot={
            "assessment_reference": assessment.reference,
            "assessment_status": assessment.status,
            "authority_role": assessment.authority_role,
        },
    )
    return decision


@transaction.atomic
def mark_ready_for_issuance(workflow, actor, request=None):
    readiness = issuance_readiness(workflow)
    if not readiness["ready"]:
        raise ValidationError({"blockers": readiness["blockers"]})
    if workflow.status != WorkflowStatus.READY_FOR_POLICY_ISSUANCE:
        transition_status(workflow, "ready_for_issuance", actor=actor, request=request)
    handoff, _ = ApplicationIssuanceHandoff.objects.update_or_create(
        workflow=workflow,
        defaults={
            "status": ApplicationIssuanceHandoff.Status.READY,
            "blockers": [],
            "requirements_snapshot": readiness,
            "created_by": actor,
            "reviewed_by": actor,
            "reviewed_at": timezone.now(),
        },
    )
    return handoff


@transaction.atomic
def withdraw_application(workflow, actor, request=None):
    case = workflow.underwriting_case
    if case and not case.is_final:
        from apps.underwriting.services import transition_assessment

        try:
            transition_assessment(case, "withdraw", actor, request=request)
        except ValidationError:
            pass
    return transition_status(workflow, "withdraw", actor=actor, request=request)


@transaction.atomic
def expire_application(workflow, actor=None, request=None):
    return transition_status(workflow, "expire", actor=actor, reason="Application expiry", request=request)


def expire_due_workflows(actor=None, request=None):
    count = 0
    workflows = ApplicationWorkflow.objects.filter(expires_at__lt=timezone.now()).exclude(
        status__in=[
            WorkflowStatus.DECLINED,
            WorkflowStatus.WITHDRAWN,
            WorkflowStatus.EXPIRED,
            WorkflowStatus.READY_FOR_POLICY_ISSUANCE,
            WorkflowStatus.POLICY_ISSUED,
        ]
    )
    for workflow in workflows:
        expire_application(workflow, actor=actor, request=request)
        count += 1
    return count


@transaction.atomic
def add_note(workflow, actor, body, visibility=ApplicationNote.Visibility.CUSTOMER, request=None):
    if not body:
        raise ValidationError("A note cannot be empty")
    note = ApplicationNote.objects.create(
        workflow=workflow,
        author=actor if getattr(actor, "is_authenticated", False) else None,
        visibility=visibility,
        body=body,
    )
    record_event(workflow, "note_added", actor=actor, from_status=workflow.status, to_status=workflow.status, metadata={"note_id": str(note.id)}, request=request)
    if visibility == ApplicationNote.Visibility.CUSTOMER and workflow.customer_id != actor.id:
        notify(workflow.customer, "Application note", "A new note was added to your application.", category="application", link=f"/app/applications/{workflow.id}")
    return note


def note_queryset_for(workflow, user):
    queryset = workflow.notes.all()
    if is_platform_admin(user) or workflow.customer_id == user.id:
        return queryset.exclude(visibility=ApplicationNote.Visibility.INSURER)
    membership = membership_for(user, workflow.insurer.organization_id) if workflow.insurer else None
    if membership:
        return queryset
    return queryset.filter(visibility__in=[ApplicationNote.Visibility.CUSTOMER, ApplicationNote.Visibility.BROKER])


def legacy_motor_queryset():
    from apps.insurance.models import Application

    return Application.objects.select_related(
        "customer", "vehicle", "quotation", "quotation__product", "quotation__insurer"
    )
