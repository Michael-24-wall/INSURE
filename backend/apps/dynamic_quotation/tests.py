from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.common.tests_utils import add_member, auth_client, make_insurer, make_org, make_user
from apps.insurance.models import InsurerCategoryAuthorisation
from apps.organizations.models import Membership
from apps.product_catalog.models import CategoryProfile, InsuranceProduct
from apps.dynamic_quotation.models import (
    DynamicApplication,
    DynamicQuotation,
    EligibilityRuleSet,
    PricingConfiguration,
    QuotationDocument,
    QuestionnaireSchema,
    SensitiveQuotationAnswer,
)
from apps.dynamic_quotation.schemas import (
    validate_answer_set,
    validate_eligibility_definition,
    validate_pricing_definition,
    validate_questionnaire_definition,
)


def results(response):
    data = response.data
    return data.get("results", data) if isinstance(data, dict) else data


QUESTIONNAIRE = {
    "title": "Test quotation questions",
    "version": 1,
    "groups": [
        {
            "key": "basics",
            "label": "Basics",
            "questions": [
                {"key": "full_name", "label": "Full name", "type": "text", "required": True},
                {"key": "email", "label": "Email", "type": "text", "required": True},
                {
                    "key": "age",
                    "label": "Age",
                    "type": "number",
                    "required": True,
                    "validators": {"min": 18, "max": 100},
                },
                {
                    "key": "coverage_type",
                    "label": "Coverage",
                    "type": "select",
                    "required": True,
                    "options": [
                        {"value": "comprehensive", "label": "Comprehensive"},
                        {"value": "third_party", "label": "Third party"},
                    ],
                },
            ],
        }
    ],
}

SENSITIVE_QUESTIONNAIRE = {
    "title": "Sensitive questions",
    "version": 1,
    "groups": [
        {
            "key": "health",
            "label": "Health",
            "questions": [
                {"key": "full_name", "label": "Full name", "type": "text", "required": True},
                {
                    "key": "diagnosis",
                    "label": "Diagnosis",
                    "type": "textarea",
                    "required": True,
                    "sensitive": True,
                },
            ],
        }
    ],
    "consent": {
        "purpose": "Quotation assessment",
        "text": "I consent to health data use for quotation.",
        "version": "sensitive-v1",
        "data_categories": ["health"],
    },
}

CONSENT = {
    "granted": True,
    "purpose": "Quotation assessment",
    "text": "I consent to health data use for quotation.",
    "version": "sensitive-v1",
    "method": "explicit_checkbox",
    "data_categories": ["health"],
}


def answers():
    return {"full_name": "Jane Doe", "email": "jane@example.com", "age": 34, "coverage_type": "comprehensive"}


class SchemaValidationTests(APITestCase):
    def test_rejects_executable_configuration_syntax(self):
        invalid = {
            "groups": [
                {
                    "key": "risk",
                    "label": "Risk",
                    "questions": [
                        {
                            "key": "score",
                            "label": "Score",
                            "type": "text",
                            "visible_when": [{"field": "age", "operator": "equals", "value": "eval(1)"}],
                        }
                    ],
                }
            ]
        }
        with self.assertRaises(DjangoValidationError):
            validate_questionnaire_definition(invalid)

    def test_accepts_conditional_repeating_questionnaire(self):
        definition = {
            "groups": [
                {
                    "key": "main",
                    "label": "Main",
                    "questions": [
                        {"key": "customer_type", "label": "Type", "type": "select", "options": [
                            {"value": "individual", "label": "Individual"},
                            {"value": "business", "label": "Business"},
                        ]},
                        {
                            "key": "employees",
                            "label": "Employees",
                            "type": "repeating_section",
                            "required": False,
                            "questions": [
                                {"key": "employee_name", "label": "Name", "type": "text", "required": True}
                            ],
                        },
                        {
                            "key": "turnover",
                            "label": "Turnover",
                            "type": "currency",
                            "required": False,
                            "visible_when": [{"field": "customer_type", "operator": "equals", "value": "business"}],
                        },
                    ],
                }
            ]
        }
        validate_questionnaire_definition(definition)
        validated = validate_answer_set(
            definition,
            {"customer_type": "individual", "employees": [{"employee_name": "A"}, {"employee_name": "B"}]},
        )
        self.assertNotIn("turnover", validated["answers"])
        self.assertEqual(len(validated["answers"]["employees"]), 2)

    def test_pricing_validation_rejects_float_and_missing_amount(self):
        with self.assertRaises(DjangoValidationError):
            validate_pricing_definition("fixed_premium", {"currency": "KES", "amount": 12.5})
        with self.assertRaises(DjangoValidationError):
            validate_pricing_definition("fixed_premium", {"currency": "KES"})

    def test_eligibility_cannot_default_to_automatic_rejection(self):
        with self.assertRaises(DjangoValidationError):
            validate_eligibility_definition({"default_result": "not_eligible", "rules": []})


class SeededQuestionnaireTests(APITestCase):
    def test_all_categories_have_platform_questionnaires_and_health_uses_consent(self):
        self.assertEqual(QuestionnaireSchema.objects.filter(insurer__isnull=True, product__isnull=True, version=1).count(), 10)
        health = QuestionnaireSchema.objects.get(
            category_profile__stable_code="health_medical", insurer__isnull=True, product__isnull=True, version=1
        )
        self.assertEqual(health.status, "approved")
        self.assertTrue(health.definition["consent"]["version"])
        self.assertTrue(
            any(question.get("sensitive") for group in health.definition["groups"] for question in group["questions"])
        )


class DynamicQuotationWorkflowTests(APITestCase):
    def setUp(self):
        self.organization = make_org("Alpha Insurance")
        self.insurer = make_insurer(self.organization, "Alpha Insurance")
        self.provider = make_user("provider.alpha@example.com", role="provider_admin")
        add_member(self.provider, self.organization, role=Membership.Role.ADMIN)
        self.admin = make_user("moderator@example.com", role="admin")
        self.customer = make_user("customer@example.com", role="customer")
        self.other_customer = make_user("other.customer@example.com", role="customer")
        self.provider_client = auth_client(self.provider)
        self.admin_client = auth_client(self.admin)
        self.customer_client = auth_client(self.customer)
        self.other_client = auth_client(self.other_customer)
        self.motor = CategoryProfile.objects.get(stable_code="motor")
        InsurerCategoryAuthorisation.objects.create(
            insurer=self.insurer,
            category=self.motor.category,
            status=InsurerCategoryAuthorisation.Status.APPROVED,
            effective_from=timezone.now().date(),
        )
        self.product = self.create_product("Motor Protect", "MOTOR-DQ-001", self.motor, self.provider_client)
        self.schema = QuestionnaireSchema.objects.create(
            insurer=self.insurer,
            product=self.product,
            category_profile=self.motor,
            version=1,
            status="approved",
            definition=QUESTIONNAIRE,
            created_by=self.provider,
        )
        self.pricing = PricingConfiguration.objects.create(
            insurer=self.insurer,
            product=self.product,
            category_profile=self.motor,
            version=1,
            status="approved",
            strategy="fixed_premium",
            definition={
                "currency": "KES",
                "amount": "1000.00",
                "validity_days": 30,
                "adjustments": [{"name": "Tax", "kind": "tax", "amount": "160.00"}],
            },
            created_by=self.provider,
        )
        self.eligibility = EligibilityRuleSet.objects.create(
            insurer=self.insurer,
            product=self.product,
            category_profile=self.motor,
            version=1,
            status="approved",
            definition={
                "default_result": "insurer_review",
                "rules": [
                    {
                        "id": "adult",
                        "field": "age",
                        "operator": "greater_than",
                        "value": 17,
                        "result": "eligible",
                        "reason": "Applicant meets the insurer-declared age rule.",
                    }
                ],
            },
            created_by=self.provider,
        )

    def create_product(self, name, code, category, client, insurer=None):
        insurer = insurer or self.insurer
        response = client.post(
            "/api/v1/catalog/products/",
            {
                "insurer": str(insurer.id),
                "category_profile": str(category.id),
                "name": name,
                "code": code,
                "description": "Insurer-defined motor product",
                "target_customer_type": "all",
                "product_features": ["Insurer-defined feature"],
                "terms_and_conditions": "Insurer terms",
                "pricing_configuration_reference": "dq-alpha-pricing",
                "underwriting_configuration_reference": "dq-alpha-underwriting",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        client.post(f"/api/v1/catalog/products/{response.data['id']}/submit/")
        self.admin_client.post(f"/api/v1/catalog/products/{response.data['id']}/start-review/")
        self.admin_client.post(f"/api/v1/catalog/products/{response.data['id']}/approve/")
        response = self.admin_client.post(f"/api/v1/catalog/products/{response.data['id']}/publish/")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return InsuranceProduct.objects.get(id=response.data["id"])

    def create_quotation(self, client=None, overrides=None):
        payload = {
            "product": str(self.product.id),
            "questionnaire_schema": str(self.schema.id),
            "answers": answers(),
        }
        if overrides:
            payload.update(overrides)
        return (client or self.customer_client).post(
            "/api/v1/dynamic-quotation/quotations/", payload, format="json"
        )

    def test_public_definition_does_not_expose_private_configuration(self):
        response = self.client.get(f"/api/v1/dynamic-quotation/public/products/{self.product.id}/definition/")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["questionnaire"]["version"], 1)
        self.assertNotIn("definition", response.data["quotation_availability"])
        self.assertNotIn("amount", str(response.data["product_snapshot"]))
        self.assertNotIn("pricing_configuration_reference", str(response.data["product_snapshot"]))

    def test_quote_uses_approved_pricing_without_float_arithmetic(self):
        response = self.create_quotation()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        quotation = DynamicQuotation.objects.get(id=response.data["id"])
        self.assertEqual(quotation.status, DynamicQuotation.Status.QUOTED)
        self.assertEqual(quotation.premium_calculation.final_premium, Decimal("1160.00"))
        self.assertEqual(quotation.eligibility_result, DynamicQuotation.EligibilityResult.ELIGIBLE)
        self.assertIsNotNone(quotation.expires_at)
        self.assertEqual(quotation.attribution_snapshot["source"], "direct")

    def test_missing_pricing_returns_required_insurer_assessment_message(self):
        self.pricing.status = "inactive"
        self.pricing.save()
        response = self.create_quotation()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["status"], DynamicQuotation.Status.PENDING_REVIEW)
        self.assertEqual(response.data["message"], "Quotation requires insurer assessment.")

    def test_frontend_cannot_submit_unapproved_pricing_configuration(self):
        self.pricing.status = "draft"
        self.pricing.save(update_fields=["status", "updated_at"])
        response = self.create_quotation()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["message"], "Quotation requires insurer assessment.")

    def test_sensitive_answers_are_stored_separately_and_not_returned(self):
        sensitive_schema = QuestionnaireSchema.objects.create(
            insurer=self.insurer,
            product=self.product,
            category_profile=self.motor,
            version=2,
            status="approved",
            definition=SENSITIVE_QUESTIONNAIRE,
        )
        response = self.create_quotation(
            overrides={
                "questionnaire_schema": str(sensitive_schema.id),
                "answers": {"full_name": "Jane"},
                "sensitive_answers": {"diagnosis": "condition"},
                "consent": CONSENT,
            }
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertNotIn("diagnosis", str(response.data["answers"]))
        quotation = DynamicQuotation.objects.get(id=response.data["id"])
        self.assertEqual(quotation.sensitive_answers.get().answer["value"], "condition")
        self.assertTrue(quotation.consents.get().is_active)

    def test_sensitive_answer_requires_explicit_consent(self):
        sensitive_schema = QuestionnaireSchema.objects.create(
            insurer=self.insurer,
            product=self.product,
            category_profile=self.motor,
            version=3,
            status="approved",
            definition=SENSITIVE_QUESTIONNAIRE,
        )
        response = self.create_quotation(
            overrides={
                "questionnaire_schema": str(sensitive_schema.id),
                "answers": {"full_name": "Jane"},
                "sensitive_answers": {"diagnosis": "condition"},
            }
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_manual_premium_is_labeled_and_events_are_recorded(self):
        self.pricing.status = "inactive"
        self.pricing.save()
        quotation_response = self.create_quotation()
        quotation_id = quotation_response.data["id"]
        review = self.provider_client.post(f"/api/v1/dynamic-quotation/quotations/{quotation_id}/review/", {}, format="json")
        self.assertEqual(review.status_code, status.HTTP_200_OK, review.data)
        quote = self.provider_client.post(
            f"/api/v1/dynamic-quotation/quotations/{quotation_id}/quote/",
            {"final_premium": "2500.00", "currency": "kes", "notes": "Insurer assessment completed"},
            format="json",
        )
        self.assertEqual(quote.status_code, status.HTTP_200_OK, quote.data)
        self.assertEqual(quote.data["pricing_status"], DynamicQuotation.PricingStatus.MANUAL)
        self.assertEqual(quote.data["premium"]["calculation_method"], "manual")
        self.assertEqual(quote.data["premium"]["currency"], "KES")
        self.assertEqual(quote.data["message"], "Manual insurer quotation.")
        events = self.customer_client.get(f"/api/v1/dynamic-quotation/quotations/{quotation_id}/events/")
        self.assertEqual(events.status_code, status.HTTP_200_OK)
        actions = [event["action"] for event in results(events)]
        self.assertIn("submitted", actions)
        self.assertIn("review_started", actions)
        self.assertIn("manual_premium_submitted", actions)

    def test_customer_conversion_creates_separate_dynamic_application(self):
        quotation_response = self.create_quotation()
        quotation_id = quotation_response.data["id"]
        response = self.customer_client.post(
            f"/api/v1/dynamic-quotation/quotations/{quotation_id}/convert-to-application/",
            {"notes": "Proceed"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        quotation = DynamicQuotation.objects.get(id=quotation_id)
        self.assertEqual(quotation.status, DynamicQuotation.Status.CONVERTED)
        self.assertEqual(DynamicApplication.objects.count(), 1)
        self.assertEqual(quotation.application.premium_calculation, quotation.premium_calculation)

    def test_customers_cannot_access_each_others_quotations(self):
        quotation_response = self.create_quotation()
        quotation_id = quotation_response.data["id"]
        response = self.other_client.get(f"/api/v1/dynamic-quotation/quotations/{quotation_id}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_insurer_cannot_approve_its_own_configuration(self):
        schema = QuestionnaireSchema.objects.create(
            insurer=self.insurer,
            product=self.product,
            category_profile=self.motor,
            version=9,
            status="submitted",
            definition=QUESTIONNAIRE,
        )
        response = self.provider_client.post(f"/api/v1/dynamic-quotation/questionnaire-schemas/{schema.id}/approve/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.admin_client.post(f"/api/v1/dynamic-quotation/questionnaire-schemas/{schema.id}/start-review/", {}, format="json")
        response = self.admin_client.post(f"/api/v1/dynamic-quotation/questionnaire-schemas/{schema.id}/approve/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        schema.refresh_from_db()
        self.assertEqual(schema.status, "approved")
        self.assertEqual(schema.approved_by, self.admin)

    def test_multiple_insurer_quotes_are_separate_and_compare_has_no_private_config(self):
        own = self.create_quotation()
        second_org = make_org("Beta Insurance")
        second_insurer = make_insurer(second_org, "Beta Insurance")
        InsurerCategoryAuthorisation.objects.create(
            insurer=second_insurer,
            category=self.motor.category,
            status=InsurerCategoryAuthorisation.Status.APPROVED,
            effective_from=timezone.now().date(),
        )
        second_provider = make_user("provider.beta@example.com", role="provider_admin")
        add_member(second_provider, second_org, role=Membership.Role.ADMIN)
        second_client = auth_client(second_provider)
        second_product = self.create_product("Beta Motor", "MOTOR-DQ-002", self.motor, second_client, second_insurer)
        second_schema = QuestionnaireSchema.objects.create(
            insurer=second_insurer,
            product=second_product,
            category_profile=self.motor,
            version=1,
            status="approved",
            definition=QUESTIONNAIRE,
        )
        second_response = self.customer_client.post(
            "/api/v1/dynamic-quotation/quotations/",
            {
                "product": str(second_product.id),
                "questionnaire_schema": str(second_schema.id),
                "answers": answers(),
            },
            format="json",
        )
        self.assertEqual(second_response.status_code, status.HTTP_201_CREATED, second_response.data)
        compare = self.customer_client.post(
            "/api/v1/dynamic-quotation/quotations/compare/",
            {"quotation_ids": [own.data["id"], second_response.data["id"]]},
            format="json",
        )
        self.assertEqual(compare.status_code, status.HTTP_200_OK, compare.data)
        self.assertEqual(len(compare.data), 2)
        self.assertNotIn("definition", str(compare.data))
        self.assertNotIn("answers", str(compare.data))

    @override_settings(MEDIA_ROOT="test_media_dynamic_quotation")
    def test_document_upload_and_download_are_protected(self):
        quotation_response = self.create_quotation()
        quotation_id = quotation_response.data["id"]
        upload = SimpleUploadedFile("report.pdf", b"%PDF-1.4 sample", content_type="application/pdf")
        response = self.customer_client.post(
            f"/api/v1/dynamic-quotation/quotations/{quotation_id}/documents/",
            {"document_type": "assessment", "file": upload, "sensitivity": "sensitive"},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        document = QuotationDocument.objects.get(id=response.data["id"])
        self.assertEqual(document.scan_status, "unverified")
        download = self.customer_client.get(response.data["download_url"])
        self.assertEqual(download.status_code, status.HTTP_200_OK)
        self.assertEqual(download["Cache-Control"], "private, no-store")
        denied = self.other_client.get(
            f"/api/v1/dynamic-quotation/quotations/{quotation_id}/documents/{document.id}/download/"
        )
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

    def test_unpublished_product_cannot_be_quotation_source(self):
        self.product.status = "draft"
        self.product.is_active = False
        self.product.save()
        response = self.create_quotation()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_frontend_create_serializer_rejects_unknown_question_key(self):
        payload = answers()
        payload["unsupported_field"] = "value"
        response = self.create_quotation(overrides={"answers": payload})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
