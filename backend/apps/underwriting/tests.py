from decimal import Decimal
from datetime import timedelta

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.broker_network.models import BrokerProfile, InsurerBrokerAppointment
from apps.common.tests_utils import add_member, auth_client, make_insurer, make_org, make_user
from apps.customer_attribution.models import CustomerAttribution
from apps.dynamic_quotation.models import (
    DynamicApplication,
    DynamicQuotation,
    EligibilityRuleSet,
    PricingConfiguration,
    QuestionnaireSchema,
    QuotationDocument,
    SensitiveQuotationAnswer,
)
from apps.finance.models import JournalEntry
from apps.insurance.models import InsurerCategoryAuthorisation, Policy
from apps.notifications.models import Notification
from apps.organizations.models import Membership
from apps.product_catalog.models import CategoryProfile, InsuranceProduct

from .models import (
    UnderwritingAssessment,
    UnderwritingAssessmentModule,
    UnderwritingAuthority,
    UnderwritingCondition,
    UnderwritingDocumentRequirement,
    UnderwritingRuleSet,
)
from .schemas import validate_rule_set_definition
from .services import expire_due_assessments, notify_upcoming_expiry


QUESTIONNAIRE = {
    "title": "Underwriting test questionnaire",
    "version": 1,
    "groups": [
        {
            "key": "basics",
            "label": "Basics",
            "questions": [
                {"key": "full_name", "label": "Full name", "type": "text", "required": True},
                {
                    "key": "age",
                    "label": "Age",
                    "type": "number",
                    "required": True,
                    "validators": {"min": 18, "max": 100},
                },
            ],
        }
    ],
}

SENSITIVE_QUESTIONNAIRE = {
    "title": "Sensitive questionnaire",
    "version": 2,
    "groups": [
        {
            "key": "health",
            "label": "Health",
            "questions": [
                {"key": "full_name", "label": "Full name", "type": "text", "required": True},
                {
                    "key": "age",
                    "label": "Age",
                    "type": "number",
                    "required": True,
                    "validators": {"min": 18, "max": 100},
                },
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

RULE_DEFINITION = {
    "case_validity_days": 30,
    "description": "Neutral insurer assessment requirements",
    "sections": [{"key": "basics", "label": "Basics", "items": ["identity"]}],
    "checks": [
        {
            "id": "adult",
            "label": "Adult applicant",
            "field": "answers.age",
            "operator": "greater_than",
            "value": 17,
            "recommendation": "note",
            "reason": "Age was supplied by the applicant.",
        }
    ],
    "document_requirements": [
        {
            "key": "identity",
            "document_type": "identity_document",
            "label": "Identity document",
            "required": True,
            "sensitive": False,
        }
    ],
    "referral_reasons": ["Complex risk profile"],
}


def results(response):
    data = response.data
    return data.get("results", data) if isinstance(data, dict) else data


class SeededUnderwritingModuleTests(APITestCase):
    def test_all_categories_have_distinct_active_modules(self):
        modules = UnderwritingAssessmentModule.objects.filter(active=True)
        self.assertEqual(modules.count(), 10)
        definitions = {module.category_profile.stable_code: module.definition for module in modules}
        self.assertEqual(
            set(definitions),
            {
                "motor",
                "health_medical",
                "life",
                "business_commercial",
                "property_home",
                "travel",
                "marine_cargo",
                "agriculture",
                "personal_accident",
                "liability",
            },
        )
        self.assertEqual(len({tuple(definition["sections"][0]["items"]) for definition in definitions.values()}), 10)
        self.assertIn("medical", definitions["health_medical"]["sensitive_categories"])
        self.assertTrue(definitions["health_medical"]["external_assessment"])


class RuleSetDefinitionTests(APITestCase):
    def test_rejects_executable_or_auto_decision_definitions(self):
        with self.assertRaises(DjangoValidationError):
            validate_rule_set_definition(
                {
                    "checks": [
                        {
                            "id": "unsafe",
                            "label": "Unsafe",
                            "field": "answers.age",
                            "operator": "equals",
                            "value": "eval(1)",
                            "recommendation": "note",
                        }
                    ]
                }
            )
        with self.assertRaises(DjangoValidationError):
            validate_rule_set_definition(
                {
                    "checks": [
                        {
                            "id": "decline",
                            "label": "Decline",
                            "field": "answers.age",
                            "operator": "greater_than",
                            "value": 18,
                            "recommendation": "decline",
                        }
                    ]
                }
            )


class UnderwritingWorkflowTests(APITestCase):
    def setUp(self):
        self.organization = make_org("Alpha Insurance")
        self.insurer = make_insurer(self.organization, "Alpha Insurance")
        self.other_organization = make_org("Beta Insurance")
        self.other_insurer = make_insurer(self.other_organization, "Beta Insurance")
        self.admin = make_user("uw.moderator@example.com", role="admin")
        self.provider = make_user("uw.provider@example.com", role="provider_admin")
        self.underwriter = make_user("uw.underwriter@example.com", role="provider_staff")
        self.customer = make_user("uw.customer@example.com", role="customer")
        self.other_customer = make_user("uw.other.customer@example.com", role="customer")
        self.other_provider = make_user("uw.other.provider@example.com", role="provider_admin")
        add_member(self.provider, self.organization, role=Membership.Role.ADMIN)
        add_member(self.underwriter, self.organization, role=Membership.Role.UNDERWRITER)
        add_member(self.other_provider, self.other_organization, role=Membership.Role.ADMIN)
        self.admin_client = auth_client(self.admin)
        self.provider_client = auth_client(self.provider)
        self.underwriter_client = auth_client(self.underwriter)
        self.customer_client = auth_client(self.customer)
        self.other_customer_client = auth_client(self.other_customer)
        self.other_provider_client = auth_client(self.other_provider)
        self.motor = CategoryProfile.objects.get(stable_code="motor")
        InsurerCategoryAuthorisation.objects.create(
            insurer=self.insurer,
            category=self.motor.category,
            status=InsurerCategoryAuthorisation.Status.APPROVED,
            effective_from=timezone.now().date(),
        )
        self.product = self.create_product("Motor Protect", "UW-MOTOR-001", self.motor, self.provider_client)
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
            definition={"currency": "KES", "amount": "1000.00", "validity_days": 30, "adjustments": []},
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
                        "reason": "Adult applicant",
                    }
                ],
            },
            created_by=self.provider,
        )
        self.rule_set = self.create_rule_set()
        self.authority = UnderwritingAuthority.objects.create(
            insurer=self.insurer,
            role=Membership.Role.UNDERWRITER,
            can_review=True,
            can_approve=True,
            can_decline=True,
            max_sum_insured=Decimal("5000000.00"),
        )
        self.application = self.create_application()
        self.assessment = self.create_assessment()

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
                "pricing_configuration_reference": "uw-alpha-pricing",
                "underwriting_configuration_reference": "uw-alpha-underwriting",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        product_id = response.data["id"]
        client.post(f"/api/v1/catalog/products/{product_id}/submit/")
        self.admin_client.post(f"/api/v1/catalog/products/{product_id}/start-review/")
        self.admin_client.post(f"/api/v1/catalog/products/{product_id}/approve/")
        published = self.admin_client.post(f"/api/v1/catalog/products/{product_id}/publish/")
        self.assertEqual(published.status_code, status.HTTP_200_OK, published.data)
        return InsuranceProduct.objects.get(id=product_id)

    def create_rule_set(self):
        response = self.provider_client.post(
            "/api/v1/underwriting/rule-sets/",
            {
                "insurer": str(self.insurer.id),
                "product": str(self.product.id),
                "category_profile": str(self.motor.id),
                "definition": RULE_DEFINITION,
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        rule_set = UnderwritingRuleSet.objects.get(id=response.data["id"])
        self.provider_client.post(f"/api/v1/underwriting/rule-sets/{rule_set.id}/submit/")
        self.admin_client.post(f"/api/v1/underwriting/rule-sets/{rule_set.id}/start-review/")
        approved = self.admin_client.post(f"/api/v1/underwriting/rule-sets/{rule_set.id}/approve/")
        self.assertEqual(approved.status_code, status.HTTP_200_OK, approved.data)
        return UnderwritingRuleSet.objects.get(id=rule_set.id)

    def create_application(self, sensitive=False):
        if sensitive:
            schema = QuestionnaireSchema.objects.create(
                insurer=self.insurer,
                product=self.product,
                category_profile=self.motor,
                version=2,
                status="approved",
                definition=SENSITIVE_QUESTIONNAIRE,
                created_by=self.provider,
            )
        else:
            schema = self.schema
        payload = {
            "product": str(self.product.id),
            "questionnaire_schema": str(schema.id),
            "answers": {"full_name": "Jane Doe", "age": 34}
        }
        if sensitive:
            payload["sensitive_answers"] = {"diagnosis": "confidential diagnosis value"}
            payload["consent"] = CONSENT
        quote_response = self.customer_client.post("/api/v1/dynamic-quotation/quotations/", payload, format="json")
        self.assertEqual(quote_response.status_code, status.HTTP_201_CREATED, quote_response.data)
        application_response = self.customer_client.post(
            f"/api/v1/dynamic-quotation/quotations/{quote_response.data['id']}/convert-to-application/",
            {"notes": "Customer submitted"},
            format="json",
        )
        self.assertEqual(application_response.status_code, status.HTTP_201_CREATED, application_response.data)
        return DynamicApplication.objects.get(id=application_response.data["id"])

    def create_assessment(self, application=None, client=None):
        response = (client or self.provider_client).post(
            "/api/v1/underwriting/assessments/",
            {"application": str((application or self.application).id)},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return UnderwritingAssessment.objects.get(id=response.data["id"])

    def make_broker_context(self):
        broker_user = make_user("uw.broker@example.com", role=User.Role.BROKER)
        broker = BrokerProfile.objects.create(
            user=broker_user,
            display_name="Broker One",
            status=BrokerProfile.Status.VERIFIED,
            license_expiry_date=timezone.now().date() + timedelta(days=365),
        )
        InsurerBrokerAppointment.objects.create(broker=broker, insurer=self.insurer, status=InsurerBrokerAppointment.Status.ACTIVE)
        CustomerAttribution.objects.create(
            customer=self.customer,
            broker=broker,
            insurer=self.insurer,
            status=CustomerAttribution.Status.ACTIVE,
            consent_granted=True,
        )
        return broker_user, auth_client(broker_user)

    def test_rule_set_lifecycle_makes_approved_versions_immutable(self):
        response = self.provider_client.patch(
            f"/api/v1/underwriting/rule-sets/{self.rule_set.id}/",
            {"definition": RULE_DEFINITION},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_evaluation_is_advisory_and_never_approves(self):
        response = self.underwriter_client.post(f"/api/v1/underwriting/assessments/{self.assessment.id}/assess/")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertIn("manual_underwriter_decision_required", response.data["recommendation"]["decision"])
        self.assertNotEqual(response.data["status"], "approved")
        self.assertIn("note", response.data["recommendation"]["recommendations"])

    def test_customer_serializer_hides_internal_deliberations(self):
        response = self.customer_client.get(f"/api/v1/underwriting/assessments/{self.assessment.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn("recommendation", response.data)
        self.assertNotIn("rule_snapshot", response.data)
        self.assertNotIn("decision_notes", response.data)
        self.assertIn("customer_summary", response.data)

    def test_other_customer_cannot_view_assessment(self):
        response = self.other_customer_client.get(f"/api/v1/underwriting/assessments/{self.assessment.id}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_other_insurer_cannot_view_assessment(self):
        response = self.other_provider_client.get(f"/api/v1/underwriting/assessments/{self.assessment.id}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_broker_access_requires_appointment_and_attribution(self):
        broker_user, broker_client = self.make_broker_context()
        response = broker_client.get(f"/api/v1/underwriting/assessments/{self.assessment.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        InsurerBrokerAppointment.objects.filter(broker__user=broker_user).update(status=InsurerBrokerAppointment.Status.SUSPENDED)
        response = broker_client.get(f"/api/v1/underwriting/assessments/{self.assessment.id}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_request_information_creates_requirements_and_notifies_customer(self):
        Notification.objects.all().delete()
        response = self.underwriter_client.post(
            f"/api/v1/underwriting/assessments/{self.assessment.id}/request-information/",
            {"reason": "Identity document required"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["status"], "additional_information_required")
        requirement = UnderwritingDocumentRequirement.objects.filter(
            assessment=self.assessment,
            document_type="identity_document",
        ).first()
        self.assertIsNotNone(requirement)
        self.assertEqual(requirement.document_type, "identity_document")
        self.assertTrue(Notification.objects.filter(user=self.customer).exists())

    def test_customer_can_submit_required_document(self):
        self.underwriter_client.post(
            f"/api/v1/underwriting/assessments/{self.assessment.id}/request-information/",
            {"reason": "Identity document required"},
            format="json",
        )
        document = QuotationDocument.objects.create(
            quotation=self.assessment.quotation,
            uploaded_by=self.customer,
            document_type="identity_document",
            file="dynamic_quotations/documents/identity.txt",
            original_name="identity.txt",
            content_type="text/plain",
            size=12,
        )
        requirement = UnderwritingDocumentRequirement.objects.filter(
            assessment=self.assessment,
            document_type="identity_document",
        ).first()
        self.assertIsNotNone(requirement)
        response = self.customer_client.post(
            f"/api/v1/underwriting/document-requirements/{requirement.id}/submit/",
            {"document": str(document.id)},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        requirement.refresh_from_db()
        self.assertEqual(requirement.status, "submitted")
        reviewed = self.underwriter_client.post(
            f"/api/v1/underwriting/document-requirements/{requirement.id}/review/",
            {"verified": True},
            format="json",
        )
        self.assertEqual(reviewed.status_code, status.HTTP_200_OK, reviewed.data)
        requirement.refresh_from_db()
        self.assertEqual(requirement.status, "verified")

    def test_decision_requires_configured_authority(self):
        self.authority.delete()
        response = self.underwriter_client.post(
            f"/api/v1/underwriting/assessments/{self.assessment.id}/decide/",
            {"outcome": "approved", "reason": "", "notes": "Done"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_platform_admin_without_membership_cannot_decide(self):
        response = self.admin_client.post(
            f"/api/v1/underwriting/assessments/{self.assessment.id}/decide/",
            {"outcome": "approved"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_underwriter_can_approve_with_conditions(self):
        response = self.underwriter_client.post(
            f"/api/v1/underwriting/assessments/{self.assessment.id}/decide/",
            {
                "outcome": "approved_with_conditions",
                "reason": "Approved subject to verification",
                "notes": "Internal note",
                "conditions": [
                    {
                        "kind": "condition",
                        "title": "Verify identity",
                        "description": "Identity must be verified",
                        "required_action": "Upload identity document",
                        "due_days": 7,
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assessment.refresh_from_db()
        self.application.refresh_from_db()
        self.assertEqual(self.assessment.status, "approved_with_conditions")
        self.assertEqual(self.application.status, "approved")
        self.assertEqual(UnderwritingCondition.objects.filter(assessment=self.assessment).count(), 1)
        self.assertEqual(self.assessment.authority_role, Membership.Role.UNDERWRITER)

    def test_decline_requires_reason(self):
        response = self.underwriter_client.post(
            f"/api/v1/underwriting/assessments/{self.assessment.id}/decide/",
            {"outcome": "declined"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_sensitive_answers_are_not_copied_or_exposed(self):
        application = self.create_application(sensitive=True)
        assessment = self.create_assessment(application=application, client=self.underwriter_client)
        self.assertEqual(assessment.sensitive_answer_count, 1)
        self.assertNotIn("confidential diagnosis value", str(assessment.input_snapshot))
        evaluation = self.underwriter_client.post(f"/api/v1/underwriting/assessments/{assessment.id}/assess/")
        self.assertEqual(evaluation.status_code, status.HTTP_200_OK)
        self.assertNotIn("confidential diagnosis value", str(evaluation.data))
        customer_view = self.customer_client.get(f"/api/v1/underwriting/assessments/{assessment.id}/")
        self.assertNotIn("confidential diagnosis value", str(customer_view.data))

    def test_decision_has_no_policy_or_ledger_side_effects(self):
        self.underwriter_client.post(
            f"/api/v1/underwriting/assessments/{self.assessment.id}/decide/",
            {"outcome": "approved"},
            format="json",
        )
        self.assertEqual(Policy.objects.count(), 0)
        self.assertEqual(JournalEntry.objects.count(), 0)

    def test_expire_due_and_upcoming_notifications(self):
        Notification.objects.all().delete()
        self.assessment.expires_at = timezone.now() + timedelta(days=2)
        self.assessment.save(update_fields=["expires_at", "updated_at"])
        self.assertEqual(notify_upcoming_expiry(), 1)
        self.assertTrue(Notification.objects.filter(user=self.customer, title="Underwriting assessment expiring").exists())
        self.assessment.expires_at = timezone.now() - timedelta(days=1)
        self.assessment.save(update_fields=["expires_at", "updated_at"])
        self.assertEqual(expire_due_assessments(), 1)
        self.assessment.refresh_from_db()
        self.assertEqual(self.assessment.status, "expired")


class UnderwritingAuthorityTests(APITestCase):
    def setUp(self):
        self.organization = make_org("Gamma Insurance")
        self.insurer = make_insurer(self.organization, "Gamma Insurance")
        self.admin = make_user("authority.admin@example.com", role="admin")
        self.admin_client = auth_client(self.admin)
        self.motor = CategoryProfile.objects.get(stable_code="motor")

    def test_platform_admin_cannot_grant_insurer_underwriting_authority(self):
        response = self.admin_client.post(
            "/api/v1/underwriting/authorities/",
            {
                "insurer": str(self.insurer.id),
                "category_profile": str(self.motor.id),
                "role": Membership.Role.UNDERWRITER,
                "can_review": True,
                "can_approve": True,
                "can_decline": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
