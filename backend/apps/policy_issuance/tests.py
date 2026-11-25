import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.application_workflows.models import ApplicationIssuanceHandoff, ApplicationWorkflow, WorkflowStatus
from apps.common.tests_utils import add_member, auth_client, make_insurer, make_org, make_user
from apps.dynamic_quotation.models import (
    EligibilityRuleSet,
    PricingConfiguration,
    QuestionnaireSchema,
)
from apps.insurance.models import InsurerCategoryAuthorisation, Policy
from apps.organizations.models import Membership
from apps.payments.models import Payment
from apps.product_catalog.models import CategoryProfile, InsuranceProduct, RequiredDocument
from apps.underwriting.models import UnderwritingAuthority

from .models import MultilinePolicy


QUESTIONNAIRE = {
    "title": "Policy issuance questionnaire",
    "version": 1,
    "groups": [
        {
            "key": "basics",
            "label": "Basics",
            "questions": [
                {"key": "full_name", "label": "Full name", "type": "text", "required": True},
                {"key": "age", "label": "Age", "type": "number", "required": True},
            ],
        }
    ],
}

VALID_MOTOR_DETAILS = {
    "full_name": "Jane Doe",
    "id_number": "12345678",
    "date_of_birth": "1990-05-04",
    "email": "jane@example.com",
    "phone": "0712345678",
    "address": "12 Nairobi Road",
    "county": "Nairobi",
    "registration_number": "KAA123A",
    "vehicle_make": "Toyota",
    "vehicle_model": "Vitz",
    "vehicle_year": 2018,
    "vehicle_value": 1200000,
    "vehicle_use": "private",
    "ownership": "individual",
    "drivers": [
        {
            "full_name": "Jane Doe",
            "license_number": "DL12345",
            "license_expiry": "2028-01-01",
        }
    ],
}


MEDIA_ROOT = tempfile.mkdtemp(prefix="insure_policy_issuance_tests_")


@override_settings(KYC_REQUIRED_FOR_POLICY_ISSUANCE=False, MEDIA_ROOT=MEDIA_ROOT)
class MultilinePolicyIssuanceTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(MEDIA_ROOT, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.organization = make_org("Policy Insurance")
        self.insurer = make_insurer(self.organization, "Policy Insurance")
        self.admin = make_user("policy.admin@example.com", role="admin")
        self.provider = make_user("policy.provider@example.com", role="provider_admin")
        self.other_provider = make_user("policy.other_provider@example.com", role="provider_admin")
        self.underwriter = make_user("policy.underwriter@example.com", role="provider_staff")
        self.customer = make_user("policy.customer@example.com", role="customer")
        self.other_customer = make_user("policy.other_customer@example.com", role="customer")
        add_member(self.provider, self.organization, role=Membership.Role.ADMIN)
        add_member(self.underwriter, self.organization, role=Membership.Role.UNDERWRITER)
        self.admin_client = auth_client(self.admin)
        self.provider_client = auth_client(self.provider)
        self.other_provider_client = auth_client(self.other_provider)
        self.underwriter_client = auth_client(self.underwriter)
        self.customer_client = auth_client(self.customer)
        self.other_customer_client = auth_client(self.other_customer)
        self.motor = CategoryProfile.objects.get(stable_code="motor")
        InsurerCategoryAuthorisation.objects.create(
            insurer=self.insurer,
            category=self.motor.category,
            status=InsurerCategoryAuthorisation.Status.APPROVED,
            effective_from=timezone.now().date(),
        )
        self.product = self.create_product()
        RequiredDocument.objects.create(
            product=self.product,
            name="identity_document",
            description="Customer identity document",
            is_mandatory=True,
        )
        self.schema = QuestionnaireSchema.objects.create(
            insurer=self.insurer,
            product=self.product,
            category_profile=self.motor,
            version=1,
            status="approved",
            definition=QUESTIONNAIRE,
            created_by=self.provider,
        )
        PricingConfiguration.objects.create(
            insurer=self.insurer,
            product=self.product,
            category_profile=self.motor,
            version=1,
            status="approved",
            strategy="fixed_premium",
            definition={"currency": "KES", "amount": "1000.00", "validity_days": 30, "adjustments": []},
            created_by=self.provider,
        )
        EligibilityRuleSet.objects.create(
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
        UnderwritingAuthority.objects.create(
            insurer=self.insurer,
            role=Membership.Role.UNDERWRITER,
            category_profile=self.motor,
            can_review=True,
            can_approve=True,
            can_decline=True,
        )
        self.workflow = self.create_application()

    def create_product(self):
        response = self.provider_client.post(
            "/api/v1/catalog/products/",
            {
                "insurer": str(self.insurer.id),
                "category_profile": str(self.motor.id),
                "name": "Policy Issuance Motor Cover",
                "code": "PI-MOTOR-001",
                "description": "Insurer-defined motor product",
                "target_customer_type": "all",
                "product_features": ["Insurer-defined feature"],
                "terms_and_conditions": "Insurer terms",
                "pricing_configuration_reference": "pi-pricing",
                "underwriting_configuration_reference": "pi-underwriting",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        product_id = response.data["id"]
        self.provider_client.post(f"/api/v1/catalog/products/{product_id}/submit/")
        self.admin_client.post(f"/api/v1/catalog/products/{product_id}/start-review/")
        self.admin_client.post(f"/api/v1/catalog/products/{product_id}/approve/")
        published = self.admin_client.post(f"/api/v1/catalog/products/{product_id}/publish/")
        self.assertEqual(published.status_code, status.HTTP_200_OK, published.data)
        return InsuranceProduct.objects.get(id=product_id)

    def create_application(self):
        quote_response = self.customer_client.post(
            "/api/v1/dynamic-quotation/quotations/",
            {
                "product": str(self.product.id),
                "questionnaire_schema": str(self.schema.id),
                "answers": {"full_name": "Jane Doe", "age": 34},
            },
            format="json",
        )
        self.assertEqual(quote_response.status_code, status.HTTP_201_CREATED, quote_response.data)
        response = self.customer_client.post(
            "/api/v1/applications/create/",
            {"quotation": quote_response.data["id"], "notes": "Customer submitted"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return ApplicationWorkflow.objects.get(id=response.data["id"])

    def prepare_ready_workflow(self):
        detail_url = f"/api/v1/applications/workflows/{self.workflow.id}/"
        response = self.customer_client.patch(
            f"{detail_url}details/", {"data": VALID_MOTOR_DETAILS}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        response = self.customer_client.post(f"{detail_url}submit/")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        requirement = self.workflow.document_requirements.get(source="product_catalog")
        upload = self.customer_client.post(
            f"{detail_url}documents/",
            {
                "requirement": str(requirement.id),
                "file": SimpleUploadedFile("identity.pdf", b"%PDF-1.4 identity", content_type="application/pdf"),
            },
            format="multipart",
        )
        self.assertEqual(upload.status_code, status.HTTP_201_CREATED, upload.data)
        reviewed = self.underwriter_client.post(
            f"{detail_url}documents/{upload.data['id']}/review/",
            {"verified": True, "note": "Identity confirmed"},
            format="json",
        )
        self.assertEqual(reviewed.status_code, status.HTTP_200_OK, reviewed.data)
        response = self.underwriter_client.post(f"{detail_url}ensure-underwriting-case/")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        for requirement in self.workflow.document_requirements.filter(required=True).exclude(status="verified"):
            upload = self.underwriter_client.post(
                f"{detail_url}documents/",
                {
                    "requirement": str(requirement.id),
                    "file": SimpleUploadedFile(
                        f"{requirement.document_type}.pdf",
                        b"%PDF-1.4 supporting document",
                        content_type="application/pdf",
                    ),
                },
                format="multipart",
            )
            self.assertEqual(upload.status_code, status.HTTP_201_CREATED, upload.data)
            reviewed = self.underwriter_client.post(
                f"{detail_url}documents/{upload.data['id']}/review/",
                {"verified": True, "note": "Supporting document confirmed"},
                format="json",
            )
            self.assertEqual(reviewed.status_code, status.HTTP_200_OK, reviewed.data)
        decision = self.underwriter_client.post(
            f"{detail_url}decision/",
            {"outcome": "approved", "reason": "Meets insurer requirements"},
            format="json",
        )
        self.assertEqual(decision.status_code, status.HTTP_200_OK, decision.data)
        handoff = self.underwriter_client.post(f"{detail_url}issuance-handoff/")
        self.assertEqual(handoff.status_code, status.HTTP_200_OK, handoff.data)
        self.workflow.refresh_from_db()
        self.assertEqual(self.workflow.status, WorkflowStatus.READY_FOR_POLICY_ISSUANCE)
        return detail_url

    def issue_payload(self):
        start_date = timezone.now().date()
        return {
            "start_date": start_date.isoformat(),
            "end_date": (start_date + timedelta(days=30)).isoformat(),
            "provider_reference": "INSURER-POLICY-77",
        }

    def make_succeeded_payment(self):
        calculation = self.workflow.application.premium_calculation
        return Payment.objects.create(
            user=self.customer,
            purpose=Payment.Purpose.PREMIUM,
            dynamic_application=self.workflow.application,
            amount=calculation.final_premium,
            currency=calculation.currency,
            method=Payment.Method.BANK,
            status=Payment.Status.SUCCEEDED,
            verified_at=timezone.now(),
            verified_by=self.underwriter,
            receipt_number="RCPT-POLICY-1",
        )

    def test_customer_can_initiate_multiline_premium_payment(self):
        response = self.customer_client.post(
            "/api/v1/payments/initiate/",
            {
                "dynamic_application": str(self.workflow.application_id),
                "method": Payment.Method.BANK,
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        payment = Payment.objects.get(id=response.data["payment"]["id"])
        self.assertEqual(payment.dynamic_application_id, self.workflow.application_id)
        self.assertEqual(payment.user_id, self.customer.id)
        self.assertEqual(payment.purpose, Payment.Purpose.PREMIUM)
        self.assertEqual(payment.status, Payment.Status.PENDING)

    def test_issuance_requires_verified_premium_payment(self):
        detail_url = self.prepare_ready_workflow()
        response = self.underwriter_client.post(
            f"{detail_url}issue-policy/", self.issue_payload(), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertIn("payment", str(response.data))
        self.assertFalse(MultilinePolicy.objects.exists())

    def test_issuance_creates_policy_certificate_and_scoped_document_access(self):
        detail_url = self.prepare_ready_workflow()
        payment = self.make_succeeded_payment()
        legacy_policy_count = Policy.objects.count()
        response = self.underwriter_client.post(
            f"{detail_url}issue-policy/", self.issue_payload(), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

        policy = MultilinePolicy.objects.get(id=response.data["id"])
        self.assertEqual(policy.workflow_id, self.workflow.id)
        self.assertEqual(policy.application_id, self.workflow.application_id)
        self.assertEqual(policy.payment_id, payment.id)
        self.assertEqual(policy.category_code, "motor")
        self.assertEqual(policy.provider_reference, "INSURER-POLICY-77")
        self.assertEqual(policy.premium, self.workflow.application.premium_calculation.final_premium)
        self.assertNotIn("pricing_configuration_reference", str(policy.product_snapshot))
        self.assertNotIn("underwriting_configuration_reference", str(policy.product_snapshot))
        with policy.certificate.open("rb") as certificate:
            self.assertTrue(certificate.read().startswith(b"%PDF"))

        self.workflow.refresh_from_db()
        handoff = ApplicationIssuanceHandoff.objects.get(workflow=self.workflow)
        self.assertEqual(self.workflow.status, WorkflowStatus.POLICY_ISSUED)
        self.assertTrue(self.workflow.policy_issuance_verified)
        self.assertEqual(handoff.status, ApplicationIssuanceHandoff.Status.ISSUED)
        self.assertTrue(self.workflow.events.filter(action="policy_issued").exists())
        self.assertEqual(Policy.objects.count(), legacy_policy_count)

        duplicate = self.underwriter_client.post(
            f"{detail_url}issue-policy/", self.issue_payload(), format="json"
        )
        self.assertEqual(duplicate.status_code, status.HTTP_400_BAD_REQUEST, duplicate.data)

        document_url = f"/api/v1/multiline-policies/policies/{policy.id}/document/"
        denied = self.other_customer_client.get(document_url)
        self.assertEqual(denied.status_code, status.HTTP_404_NOT_FOUND)
        granted = self.customer_client.get(document_url)
        self.assertEqual(granted.status_code, status.HTTP_200_OK)
        self.assertEqual(granted["Content-Type"], "application/pdf")
        self.assertEqual(granted["Cache-Control"], "private, no-store")
        self.assertEqual(granted["Pragma"], "no-cache")
        self.assertEqual(granted["X-Content-Type-Options"], "nosniff")

    def test_other_provider_cannot_issue_or_view_policy(self):
        detail_url = self.prepare_ready_workflow()
        self.make_succeeded_payment()
        denied = self.other_provider_client.post(
            f"{detail_url}issue-policy/", self.issue_payload(), format="json"
        )
        self.assertEqual(denied.status_code, status.HTTP_404_NOT_FOUND)
        response = self.underwriter_client.post(
            f"{detail_url}issue-policy/", self.issue_payload(), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        listed = self.other_provider_client.get("/api/v1/multiline-policies/policies/")
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual(listed.data["count"], 0)
