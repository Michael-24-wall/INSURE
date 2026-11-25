import json

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from rest_framework.exceptions import ValidationError

from apps.application_workflows.services import create_application_from_quotation
from apps.audit.services import log_action
from apps.common.category_workflows import CATEGORY_WORKFLOWS
from apps.dynamic_quotation.models import (
    ConfigurationStatus,
    DynamicQuotation,
    PricingConfiguration,
    QuestionnaireSchema,
)
from apps.dynamic_quotation.services import active_config, build_quotation
from apps.product_catalog.services import public_products_queryset

from .models import MultilinePolicy
from .renewal_models import MultilineRenewalCase


SENSITIVE_CONTEXT_KEYS = frozenset(
    {
        "answers",
        "sensitive_answers",
        "sensitive",
        "consent",
        "id_number",
        "national_id",
        "passport_number",
        "drivers_license",
        "license_number",
        "date_of_birth",
        "dob",
        "email",
        "email_address",
        "phone",
        "phone_number",
        "address",
        "physical_address",
        "full_name",
        "first_name",
        "last_name",
        "medical_history",
        "diagnosis",
        "medication",
        "biometric",
        "fingerprint",
        "bank_account",
        "account_number",
        "password",
        "secret",
        "token",
        "api_key",
        "customer_id",
        "insurer_id",
    }
)

SENSITIVE_CONTEXT_TOKENS = (
    "diagnos",
    "medical",
    "medication",
    "id_number",
    "national_id",
    "passport",
    "date_of_birth",
    "bank_account",
    "password",
    "secret",
    "api_key",
    "access_token",
    "phone",
    "email",
    "address",
)


def _snapshot(value):
    return json.loads(json.dumps(value, default=str, sort_keys=True))


def _sanitize_mapping(mapping):
    result = {}
    for raw_key, value in mapping.items():
        key = str(raw_key)
        normalized = key.strip().lower().replace("-", "_")
        if normalized in SENSITIVE_CONTEXT_KEYS or any(token in normalized for token in SENSITIVE_CONTEXT_TOKENS):
            continue
        result[key] = _sanitize_value(value)
    return result


def _sanitize_value(value):
    if isinstance(value, dict):
        return _sanitize_mapping(value)
    if isinstance(value, (list, tuple)):
        return [_sanitize_value(item) for item in value]
    return value


def sanitize_context_snapshot(value):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValidationError({"context_snapshot": "The renewal context must be a JSON object."})
    return _sanitize_mapping(value)


def renewal_workflow_metadata(category_code):
    workflow = CATEGORY_WORKFLOWS.get(category_code)
    if workflow is None:
        raise ValidationError({"category_code": f"Unsupported category code: {category_code}."})
    return _snapshot(
        {
            "category_code": workflow.stable_code,
            "legacy_slug": workflow.legacy_slug,
            "questionnaire_group": workflow.questionnaire_group,
            "application_group": workflow.application_group,
            "default_renewal_mode": workflow.default_renewal_mode,
            "allowed_renewal_modes": list(workflow.renewal_modes),
            "claim_types": list(workflow.claim_types),
            "sensitive_data": workflow.sensitive_data,
            "underwriting_focus": workflow.underwriting_focus,
            "required_documents": list(workflow.required_documents),
        }
    )


def source_policy_snapshot(policy):
    return _snapshot(
        {
            "policy_number": policy.policy_number,
            "reference": policy.reference,
            "workflow_reference": policy.workflow.reference,
            "application_reference": policy.application.reference,
            "category_code": policy.category_code,
            "category_profile_code": policy.category_profile.stable_code,
            "product_code": policy.product.code,
            "product_version": policy.product_version.version_number,
            "insurer_id": str(policy.insurer_id),
            "start_date": policy.start_date.isoformat(),
            "end_date": policy.end_date.isoformat(),
            "premium": str(policy.premium),
            "currency": policy.currency,
            "status": policy.status,
            "issued_at": policy.issued_at.isoformat(),
            "renewal_workflow": renewal_workflow_metadata(policy.category_code),
        }
    )


def resolve_renewal_mode(category_code, renewal_mode):
    workflow = CATEGORY_WORKFLOWS.get(category_code)
    if workflow is None:
        raise ValidationError({"category_code": f"Unsupported category code: {category_code}."})
    if not renewal_mode:
        return workflow.default_renewal_mode
    if renewal_mode not in workflow.renewal_modes:
        allowed = ", ".join(workflow.renewal_modes)
        raise ValidationError({"renewal_mode": f"Invalid renewal mode for {category_code}. Allowed modes: {allowed}."})
    return renewal_mode


def assert_renewable_source_policy(policy):
    if policy.status not in {MultilinePolicy.Status.ACTIVE, MultilinePolicy.Status.EXPIRED}:
        raise ValidationError({"source_policy": "Only active or expired multiline policies can be renewed."})


@transaction.atomic
def create_renewal_case(
    source_policy,
    created_by=None,
    renewal_mode=None,
    due_date=None,
    requested_start_date=None,
    requested_end_date=None,
    notes="",
    context_snapshot=None,
):
    assert_renewable_source_policy(source_policy)
    mode = resolve_renewal_mode(source_policy.category_code, renewal_mode)
    if requested_start_date and requested_end_date and requested_end_date <= requested_start_date:
        raise ValidationError({"requested_end_date": "The requested end date must be after the requested start date."})
    existing = (
        MultilineRenewalCase.objects.filter(source_policy=source_policy)
        .exclude(status__in=[MultilineRenewalCase.Status.COMPLETED, MultilineRenewalCase.Status.CLOSED])
        .exists()
    )
    if existing:
        raise ValidationError({"source_policy": "An active multiline renewal case already exists for this policy."})
    try:
        with transaction.atomic():
            return MultilineRenewalCase.objects.create(
                source_policy=source_policy,
                customer=source_policy.customer,
                insurer=source_policy.insurer,
                category_profile=source_policy.category_profile,
                category_code=source_policy.category_code,
                renewal_mode=mode,
                status=MultilineRenewalCase.Status.NEW,
                due_date=due_date,
                requested_start_date=requested_start_date,
                requested_end_date=requested_end_date,
                notes=notes or "",
                context_snapshot=_snapshot(sanitize_context_snapshot(context_snapshot or {})),
                source_snapshot=source_policy_snapshot(source_policy),
                created_by=created_by,
            )
    except IntegrityError:
        raise ValidationError({"source_policy": "An active multiline renewal case already exists for this policy."})


def renewal_configuration(source_policy):
    product = source_policy.product
    problems = []
    if not public_products_queryset().filter(pk=product.pk).exists():
        problems.append("The source product is not published and configured for renewal.")
    if product.insurer_id != source_policy.insurer_id:
        problems.append("The source product does not belong to the policy insurer.")
    if product.category_profile_id != source_policy.category_profile_id:
        problems.append("The source product does not match the policy category profile.")
    if source_policy.category_profile.stable_code != source_policy.category_code:
        problems.append("The policy category code does not match its category profile.")

    quotation = source_policy.application.quotation
    schema = quotation.questionnaire_schema
    if (
        schema.status != ConfigurationStatus.APPROVED
        or schema.category_profile_id != source_policy.category_profile_id
        or (schema.insurer_id and schema.insurer_id != source_policy.insurer_id)
        or (schema.product_id and schema.product_id != product.pk)
    ):
        schema = active_config(QuestionnaireSchema, product)
    if schema is None:
        problems.append("No approved questionnaire is configured for this product.")

    pricing = active_config(PricingConfiguration, product)
    if pricing is None:
        problems.append("No approved pricing configuration is available for this product.")
    if problems:
        raise ValidationError({"configuration": problems})
    return product, schema, quotation, pricing


def _sensitive_question_keys(definition):
    keys = set()
    for group in (definition or {}).get("groups", []):
        for question in group.get("questions", []):
            if question.get("sensitive"):
                keys.add(question.get("key"))
            if question.get("type") == "repeating_section":
                for nested in question.get("questions", []):
                    if nested.get("sensitive"):
                        keys.add(nested.get("key"))
    return keys


def _renewal_answers(quotation, schema):
    answers = dict(quotation.answers or {})
    sensitive_keys = _sensitive_question_keys(schema.definition)
    return {key: value for key, value in answers.items() if key not in sensitive_keys}


@transaction.atomic
def start_renewal(case, actor, request=None, answers=None, sensitive_answers=None, consent=None):
    case = (
        MultilineRenewalCase.objects.select_for_update()
        .select_related(
            "source_policy__application__quotation",
            "source_policy__product",
            "source_policy__category_profile",
        )
        .get(pk=case.pk)
    )
    if case.status not in {
        MultilineRenewalCase.Status.NEW,
        MultilineRenewalCase.Status.CONTACTED,
        MultilineRenewalCase.Status.IN_PROGRESS,
    }:
        raise ValidationError({"status": f"Cannot start a renewal from {case.status} status."})
    if case.renewal_workflow_id:
        raise ValidationError({"renewal_workflow": "This renewal workflow has already been started."})

    product, schema, source_quotation, _pricing = renewal_configuration(case.source_policy)
    renewal_answers = _renewal_answers(source_quotation, schema)
    if answers:
        renewal_answers.update(answers)
    try:
        quotation = build_quotation(
            customer=case.source_policy.customer,
            product=product,
            questionnaire_schema=schema,
            answers=renewal_answers,
            sensitive_answers=sensitive_answers or {},
            customer_type=source_quotation.customer_type,
            consent=consent,
            request=request,
        )
        if quotation.status != DynamicQuotation.Status.QUOTED:
            raise ValidationError(
                {"renewal": "The configured pricing did not produce a quotation; the renewal was not started."}
            )
        workflow = create_application_from_quotation(
            quotation,
            actor,
            notes=f"Renewal of {case.source_policy.policy_number}",
            request=request,
        )
    except DjangoValidationError as exc:
        raise ValidationError(exc.messages)

    if workflow.pk == case.source_policy.workflow_id:
        raise ValidationError({"renewal_workflow": "The original application workflow cannot be reused."})
    if MultilineRenewalCase.objects.filter(renewal_workflow=workflow).exclude(pk=case.pk).exists():
        raise ValidationError({"renewal_workflow": "This workflow is already linked to another renewal case."})

    context = dict(case.context_snapshot or {})
    context.update(
        {
            "renewal_started": True,
            "renewal_quotation_reference": quotation.reference,
            "renewal_application_reference": workflow.application.reference,
            "renewal_workflow_reference": workflow.reference,
        }
    )
    case.renewal_workflow = workflow
    case.status = MultilineRenewalCase.Status.IN_PROGRESS
    case.context_snapshot = _snapshot(sanitize_context_snapshot(context))
    case.save(update_fields=["renewal_workflow", "status", "context_snapshot", "updated_at"])
    log_action(
        actor,
        "multiline_renewal_case.started",
        case,
        changes={
            "workflow_reference": workflow.reference,
            "quotation_reference": quotation.reference,
            "renewal_mode": case.renewal_mode,
        },
        request=request,
    )
    return case


def validate_completion(case, renewed_policy):
    if case.status not in {MultilineRenewalCase.Status.IN_PROGRESS, MultilineRenewalCase.Status.QUOTE_SENT}:
        raise ValidationError({"status": f"Cannot complete a renewal from {case.status} status."})
    if not case.renewal_workflow_id:
        raise ValidationError({"renewed_policy": "Start the renewal workflow before completing this case."})
    if renewed_policy is None:
        raise ValidationError({"renewed_policy": "Choose the policy issued for this renewal."})
    if renewed_policy.pk == case.source_policy_id:
        raise ValidationError({"renewed_policy": "The original policy cannot complete its own renewal."})
    if renewed_policy.workflow_id != case.renewal_workflow_id:
        raise ValidationError({"renewed_policy": "The policy was not issued for this renewal workflow."})
    if renewed_policy.application_id != case.renewal_workflow.application_id:
        raise ValidationError({"renewed_policy": "The policy application does not match this renewal workflow."})
    if renewed_policy.status != MultilinePolicy.Status.ACTIVE:
        raise ValidationError({"renewed_policy": "Only an issued, active policy can complete a renewal."})
    if not renewed_policy.issued_at or renewed_policy.end_date <= renewed_policy.start_date:
        raise ValidationError({"renewed_policy": "The renewal policy is not a valid issued policy."})
    if (
        renewed_policy.customer_id != case.customer_id
        or renewed_policy.insurer_id != case.insurer_id
        or renewed_policy.category_profile_id != case.category_profile_id
        or renewed_policy.category_code != case.category_code
    ):
        raise ValidationError({"renewed_policy": "The renewal policy does not match this case customer, insurer or category."})
