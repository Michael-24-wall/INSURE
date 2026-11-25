from datetime import timedelta
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.application_workflows.models import WorkflowStatus
from apps.common.category_workflows import CATEGORY_DOCUMENT_FIELDS, CLAIM_TYPES, STABLE_CODES
from apps.common.tests_utils import add_member, auth_client, make_insurer, make_org, make_user
from apps.dynamic_quotation.models import (
    ConfigurationStatus,
    DynamicApplication,
    DynamicQuotation,
    EligibilityRuleSet,
    PricingConfiguration,
    QuestionnaireSchema,
)
from apps.insurance.models import InsurerCategoryAuthorisation
from apps.organizations.models import Membership
from apps.policy_issuance.models import MultilinePolicy
from apps.product_catalog.models import CategoryConfiguration, CategoryProfile, InsuranceProduct, RequiredDocument


def all_stable_codes():
    return list(STABLE_CODES)


def category_auth_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def make_category_stack(label="Cat", category_code="motor", index=1):
    org = make_org(f"{label} Insurer {index}")
    insurer = make_insurer(org, f"{label} Insurer {index}")
    provider = make_user(f"{label.lower()}.provider.{category_code}.{index}@example.com", role="provider_admin")
    add_member(provider, org, role=Membership.Role.ADMIN)
    reviewer = make_user(f"{label.lower()}.reviewer.{category_code}.{index}@example.com", role="provider_staff")
    add_member(reviewer, org, role=Membership.Role.UNDERWRITER)
    customer = make_user(f"{label.lower()}.customer.{category_code}.{index}@example.com", role="customer")
    admin = make_user(f"{label.lower()}.admin.{category_code}.{index}@example.com", role="admin")
    return {
        "org": org,
        "insurer": insurer,
        "provider": provider,
        "reviewer": reviewer,
        "customer": customer,
        "admin": admin,
        "provider_client": category_auth_client(provider),
        "reviewer_client": category_auth_client(reviewer),
        "customer_client": category_auth_client(customer),
        "admin_client": category_auth_client(admin),
        "profile": CategoryProfile.objects.get(stable_code=category_code),
    }


def authorize_category(insurer, profile):
    InsurerCategoryAuthorisation.objects.update_or_create(
        insurer=insurer,
        category=profile.category,
        defaults={"status": InsurerCategoryAuthorisation.Status.APPROVED, "effective_from": timezone.now().date()},
    )


def active_configuration(profile):
    return CategoryConfiguration.objects.get(
        category_profile=profile, schema_version=1, status=CategoryConfiguration.Status.ACTIVE
    )


def product_field_values(category_code):
    profile = CategoryProfile.objects.get(stable_code=category_code)
    values = {}
    for definition in active_configuration(profile).data.get("product_configuration_fields", []):
        if not definition.get("required"):
            continue
        key = definition["key"]
        field_type = definition.get("type")
        options = definition.get("options") or []
        if field_type == "select":
            values[key] = options[0]
        elif field_type == "multiselect":
            values[key] = [options[0]]
        elif field_type == "boolean":
            values[key] = True
        elif field_type in {"number", "decimal"}:
            values[key] = 1
        else:
            values[key] = f"test-{key}"
    return values


def create_published_product(stack, category_code, code=None):
    profile = stack["profile"]
    insurer = stack["insurer"]
    authorize_category(insurer, profile)
    code = code or f"{category_code.upper()}-{insurer.id.hex[:8].upper()}"
    response = stack["provider_client"].post(
        "/api/v1/catalog/products/",
        {
            "insurer": str(insurer.id),
            "category_profile": str(profile.id),
            "name": f"{profile.display_name} Test Product",
            "code": code,
            "description": f"Test product for {category_code}",
            "target_customer_type": "all",
            "product_features": ["Category test feature"],
            "terms_and_conditions": "Test terms",
            "pricing_configuration_reference": f"pricing-{code.lower()}",
            "underwriting_configuration_reference": f"uw-{code.lower()}",
        },
        format="json",
    )
    assert response.status_code == status.HTTP_201_CREATED, response.data
    product = InsuranceProduct.objects.get(id=response.data["id"])
    config = active_configuration(profile)
    cfg_response = stack["provider_client"].post(
        f"/api/v1/catalog/products/{product.id}/configuration/",
        {
            "product": str(product.id),
            "category_configuration": str(config.id),
            "values": product_field_values(category_code),
            "schema_version": 1,
        },
        format="json",
    )
    assert cfg_response.status_code == status.HTTP_201_CREATED, cfg_response.data
    for key in CATEGORY_DOCUMENT_FIELDS[category_code]:
        doc_response = stack["provider_client"].post(
            f"/api/v1/catalog/products/{product.id}/documents/",
            {"product": str(product.id), "name": key, "description": f"Required {key}", "is_mandatory": True},
            format="json",
        )
        assert doc_response.status_code == status.HTTP_201_CREATED, doc_response.data
    for action, client in [
        ("submit", stack["provider_client"]),
        ("start-review", stack["admin_client"]),
        ("approve", stack["admin_client"]),
        ("publish", stack["admin_client"]),
    ]:
        resp = client.post(f"/api/v1/catalog/products/{product.id}/{action}/")
        assert resp.status_code == status.HTTP_200_OK, resp.data
    product.refresh_from_db()
    return product


def _normalise_definition_decimals(value):
    if isinstance(value, dict):
        return {
            key: str(item) if key in {"min", "max"} and isinstance(item, float) else _normalise_definition_decimals(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_normalise_definition_decimals(item) for item in value]
    return value


def platform_questionnaire(category_code):
    profile = CategoryProfile.objects.get(stable_code=category_code)
    schema = QuestionnaireSchema.objects.get(
        category_profile=profile, insurer__isnull=True, product__isnull=True, version=1, status="approved"
    )
    definition = _normalise_definition_decimals(schema.definition)
    if definition != schema.definition:
        schema.definition = definition
        schema.save(update_fields=["definition"])
    return schema


def _applies(question, customer_type):
    allowed = question.get("customer_types")
    return not allowed or customer_type in allowed or "all" in allowed


def _minimal_value(question):
    qtype = question["type"]
    validators = question.get("validators", {})
    if qtype in {"text", "textarea", "short_text", "long_text"}:
        min_len = validators.get("min_length", 1)
        return "x" * max(1, min_len)
    if qtype == "email":
        return "test@example.com"
    if qtype == "tel":
        return "0712345678"
    if qtype == "country":
        return "Kenya"
    if qtype == "address":
        return {"line1": "1 Test Street", "city": "Nairobi", "country": "Kenya"}
    if qtype in {"number", "decimal", "currency"}:
        minimum = validators.get("min", 1)
        return str(minimum) if isinstance(minimum, float) else minimum
    if qtype == "boolean":
        return True
    if qtype == "date":
        return "1990-01-01"
    if qtype == "date_range":
        return {"start": "2026-01-01", "end": "2026-01-10"}
    if qtype == "select":
        return question["options"][0]["value"]
    if qtype == "multiselect":
        min_items = validators.get("min_items", 1)
        return [opt["value"] for opt in question.get("options", [])[: max(1, min_items)]]
    if qtype == "json":
        return {"value": "test"}
    if qtype == "file_upload":
        return "uploaded-file-reference"
    if qtype == "repeating_section":
        if not question.get("required", False):
            return []
        nested = {}
        for child in question.get("questions", []):
            nested[child["key"]] = _minimal_value(child)
        return [nested]
    return "test"


def minimal_answers_for_definition(definition, customer_type="individual"):
    answers = {}
    sensitive_answers = {}
    for group in definition.get("groups", []):
        for question in group.get("questions", []):
            if not _applies(question, customer_type):
                continue
            if question.get("visible_when"):
                continue
            if question["type"] == "repeating_section" and not question.get("required", False):
                continue
            value = _minimal_value(question)
            target = sensitive_answers if question.get("sensitive") else answers
            target[question["key"]] = value
    return answers, sensitive_answers


def consent_for_definition(definition):
    consent = definition.get("consent")
    if not consent:
        return None
    return {
        "granted": True,
        "purpose": consent["purpose"],
        "text": consent["text"],
        "version": consent["version"],
        "method": "explicit_checkbox",
        "data_categories": list(consent.get("data_categories", [])),
    }


def create_approved_pricing(insurer, product, profile, provider, amount="1000.00"):
    pricing, _ = PricingConfiguration.objects.update_or_create(
        insurer=insurer,
        product=product,
        category_profile=profile,
        version=1,
        defaults={
            "status": ConfigurationStatus.APPROVED,
            "strategy": PricingConfiguration.Strategy.FIXED_PREMIUM,
            "definition": {
                "currency": "KES",
                "amount": str(Decimal(str(amount))),
                "validity_days": 30,
                "adjustments": [],
            },
            "created_by": provider,
            "updated_by": provider,
            "approved_by": provider,
            "approved_at": timezone.now(),
        },
    )
    return pricing


def create_approved_eligibility(insurer, product, profile, provider):
    eligibility, _ = EligibilityRuleSet.objects.update_or_create(
        insurer=insurer,
        product=product,
        category_profile=profile,
        version=1,
        defaults={
            "status": ConfigurationStatus.APPROVED,
            "definition": {
                "default_result": "eligible",
                "rules": [
                    {
                        "id": "applicant",
                        "field": "full_name",
                        "operator": "required",
                        "result": "eligible",
                        "reason": "Applicant supplied the required identification details.",
                    }
                ],
            },
            "created_by": provider,
            "updated_by": provider,
            "approved_by": provider,
            "approved_at": timezone.now(),
        },
    )
    return eligibility


def quote_product(client, product, schema, answers, sensitive_answers=None, consent=None):
    return client.post(
        "/api/v1/dynamic-quotation/quotations/",
        {
            "product": str(product.id),
            "questionnaire_schema": str(schema.id),
            "answers": answers,
            "sensitive_answers": sensitive_answers or {},
            "consent": consent,
        },
        format="json",
    )


def _application_value(definition, key):
    field_type = definition.get("type", "text")
    validators = definition.get("validators", {})
    if field_type == "boolean":
        return False
    if field_type == "date":
        return "1990-05-04"
    if field_type == "email":
        return "test@example.com"
    if field_type == "tel":
        return "0712345678"
    if field_type == "select":
        return definition["options"][0]
    if field_type in {"integer", "number"}:
        minimum = validators.get("min", 1)
        return minimum if minimum > 0 else 1
    return f"test-{key}"


def valid_application_payload(category_code):
    from apps.application_workflows.categories import APPLICATION_SCHEMAS

    schema = APPLICATION_SCHEMAS[category_code]
    payload = {}
    for section in schema["sections"]:
        for definition in section["fields"]:
            payload[definition["key"]] = _application_value(definition, definition["key"])
    for group in schema.get("repeatable_groups", []):
        payload[group["key"]] = [
            {definition["key"]: _application_value(definition, definition["key"]) for definition in group["fields"]}
            for _ in range(max(1, group.get("min_items", 0)))
        ]
    return payload


def create_category_policy(stack, category_code):
    from apps.common.tests_utils import create_multiline_policy

    profile = CategoryProfile.objects.get(stable_code=category_code)
    authorize_category(stack["insurer"], profile)
    policy = create_multiline_policy(
        stack["customer"],
        stack["insurer"],
        provider=stack["provider"],
        category_code=category_code,
    )
    for index, name in enumerate(CATEGORY_DOCUMENT_FIELDS[category_code]):
        RequiredDocument.objects.get_or_create(
            product=policy.product,
            name=name,
            defaults={
                "description": f"Required {name}",
                "is_mandatory": True,
                "display_order": index,
            },
        )
    return policy


def claim_type_for(category_code):
    from apps.claims.models import Claim

    configured = CLAIM_TYPES[category_code]
    allowed = set(Claim.Type.values)
    return next((value for value in configured if value in allowed), "other")


def create_claim_for_policy(client, policy, category_code, amount="1000.00"):
    response = client.post(
        "/api/v1/claims/",
        {
            "multiline_policy": str(policy.id),
            "claim_type": claim_type_for(category_code),
            "incident_date": (timezone.now().date() - timedelta(days=1)).isoformat(),
            "location": "Nairobi",
            "description": f"Covered loss under the {category_code} policy.",
            "amount_claimed": amount,
        },
        format="json",
    )
    if response.status_code == status.HTTP_201_CREATED and "multiline_policy" in response.data:
        response.data["multiline_policy"] = str(response.data["multiline_policy"])
    return response


def upload_claim_document(client, claim_id, filename="claim-evidence.pdf"):
    return client.post(
        f"/api/v1/claims/{claim_id}/documents/",
        {
            "document_type": "photo",
            "file": SimpleUploadedFile(filename, b"%PDF-1.4 claim evidence", content_type="application/pdf"),
        },
        format="multipart",
    )
