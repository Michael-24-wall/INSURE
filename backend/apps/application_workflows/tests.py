from datetime import timedelta
from unittest.mock import patch

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.broker_network.models import BrokerProfile, InsurerBrokerAppointment
from apps.common.tests_utils import add_member, auth_client, make_insurer, make_org, make_user
from apps.customer_attribution.models import CustomerAttribution
from apps.dynamic_quotation.models import (
    DynamicQuotation,
    EligibilityRuleSet,
    PricingConfiguration,
    QuestionnaireSchema,
)
from apps.insurance.models import InsurerCategoryAuthorisation
from apps.organizations.models import Membership
from apps.product_catalog.models import CategoryProfile, InsuranceProduct, RequiredDocument
from apps.underwriting.models import UnderwritingAuthority

from .categories import validate_application_data
from .models import ApplicationDecision, ApplicationDocument, ApplicationWorkflow, WorkflowStatus
from .services import request_information, transition_status

QUESTIONNAIRE = {
    "title": "Application workflow questionnaire",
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


class ApplicationSchemaValidationTests(SimpleTestCase):
    def test_accepts_valid_category_data(self):
        validated = validate_application_data("motor", 1, VALID_MOTOR_DETAILS)
        self.assertEqual(validated["registration_number"], "KAA123A")

    def test_rejects_missing_required_and_unknown_fields(self):
        data = dict(VALID_MOTOR_DETAILS)
        data.pop("registration_number")
        data["unexpected_field"] = "value"
        with self.assertRaises(DjangoValidationError) as raised:
            validate_application_data("motor", 1, data)
        messages = " ".join(raised.exception.messages)
        self.assertIn("registration_number", messages)
        self.assertIn("Unknown field", messages)

    def test_enforces_conditional_requirements(self):
        data = dict(VALID_MOTOR_DETAILS)
        data["ownership"] = "company"
        with self.assertRaises(DjangoValidationError) as raised:
            validate_application_data("motor", 1, data)
        self.assertIn("company_registration", " ".join(raised.exception.messages))


class ApplicationWorkflowLifecycleTests(APITestCase):
    def setUp(self):
        self.organization = make_org("Workflow Insurance")
        self.insurer = make_insurer(self.organization, "Workflow Insurance")
        self.admin = make_user("workflow.admin@example.com", role="admin")
        self.provider = make_user("workflow.provider@example.com", role="provider_admin")
        self.underwriter = make_user("workflow.underwriter@example.com", role="provider_staff")
        self.customer = make_user("workflow.customer@example.com", role="customer")
        self.other_customer = make_user("workflow.other@example.com", role="customer")
        add_member(self.provider, self.organization, role=Membership.Role.ADMIN)
        add_member(self.underwriter, self.organization, role=Membership.Role.UNDERWRITER)
        self.admin_client = auth_client(self.admin)
        self.provider_client = auth_client(self.provider)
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
                "name": "Workflow Motor Cover",
                "code": "WF-MOTOR-001",
                "description": "Insurer-defined motor product",
                "target_customer_type": "all",
                "product_features": ["Insurer-defined feature"],
                "terms_and_conditions": "Insurer terms",
                "pricing_configuration_reference": "wf-pricing",
                "underwriting_configuration_reference": "wf-underwriting",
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

    def detail_url(self, action=""):
        base = f"/api/v1/applications/workflows/{self.workflow.id}/"
        return f"{base}{action}" if action else base

    def test_workflow_is_created_with_snapshots_and_requirements(self):
        self.assertEqual(self.workflow.category_code, "motor")
        self.assertEqual(self.workflow.quotation_schema_version, 1)
        self.assertEqual(
            self.workflow.product_version_number,
            self.product.versions.order_by("-version_number").first().version_number,
        )
        self.assertIn("reference", self.workflow.quotation_snapshot)
        self.assertTrue(self.workflow.document_requirements.filter(source="product_catalog").exists())
        self.assertTrue(self.workflow.events.filter(action="created").exists())

    def test_customer_completes_document_workflow_and_insurer_decides(self):
        response = self.customer_client.patch(
            self.detail_url("details/"),
            {"data": VALID_MOTOR_DETAILS},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(response.data["completeness"]["complete"])

        response = self.customer_client.post(self.detail_url("submit/"))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.workflow.refresh_from_db()
        self.assertEqual(self.workflow.status, WorkflowStatus.DOCUMENTS_REQUIRED)

        requirement = self.workflow.document_requirements.get(source="product_catalog")
        upload = self.customer_client.post(
            self.detail_url("documents/"),
            {
                "requirement": str(requirement.id),
                "file": SimpleUploadedFile("identity.pdf", b"%PDF-1.4 identity", content_type="application/pdf"),
            },
            format="multipart",
        )
        self.assertEqual(upload.status_code, status.HTTP_201_CREATED, upload.data)
        self.workflow.refresh_from_db()
        self.assertEqual(self.workflow.status, WorkflowStatus.DOCUMENTS_SUBMITTED)

        document_id = upload.data["id"]
        reviewed = self.underwriter_client.post(
            self.detail_url(f"documents/{document_id}/review/"),
            {"verified": True, "note": "Identity confirmed"},
            format="json",
        )
        self.assertEqual(reviewed.status_code, status.HTTP_200_OK, reviewed.data)
        self.workflow.refresh_from_db()
        self.assertEqual(self.workflow.status, WorkflowStatus.UNDERWRITING_REVIEW)

        case_response = self.underwriter_client.post(self.detail_url("ensure-underwriting-case/"))
        self.assertEqual(case_response.status_code, status.HTTP_200_OK, case_response.data)
        self.workflow.refresh_from_db()
        self.assertTrue(self.workflow.underwriting_reference)
        for requirement in self.workflow.document_requirements.filter(required=True).exclude(status="verified"):
            upload = self.underwriter_client.post(
                self.detail_url("documents/"),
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
                self.detail_url(f"documents/{upload.data['id']}/review/"),
                {"verified": True, "note": "Supporting document confirmed"},
                format="json",
            )
            self.assertEqual(reviewed.status_code, status.HTTP_200_OK, reviewed.data)

        decision = self.underwriter_client.post(
            self.detail_url("decision/"),
            {"outcome": "approved", "reason": "Meets insurer requirements"},
            format="json",
        )
        self.assertEqual(decision.status_code, status.HTTP_200_OK, decision.data)
        self.workflow.refresh_from_db()
        self.assertEqual(self.workflow.status, WorkflowStatus.APPROVED)
        self.assertTrue(ApplicationDecision.objects.filter(workflow=self.workflow).exists())

        handoff = self.underwriter_client.post(self.detail_url("issuance-handoff/"))
        self.assertEqual(handoff.status_code, status.HTTP_200_OK, handoff.data)
        self.assertEqual(handoff.data["status"], "ready")
        self.assertNotIn("policy_number", handoff.data)

        events = self.underwriter_client.get(self.detail_url("events/"))
        self.assertEqual(events.status_code, status.HTTP_200_OK)
        actions = [item["action"] for item in events.data]
        self.assertIn("require_documents", actions)
        self.assertIn("approve", actions)

    def test_customer_can_resubmit_requested_information(self):
        details = self.customer_client.patch(
            self.detail_url("details/"),
            {"data": VALID_MOTOR_DETAILS},
            format="json",
        )
        self.assertEqual(details.status_code, status.HTTP_200_OK, details.data)
        transition_status(self.workflow, "submit", actor=self.customer)
        transition_status(self.workflow, "start_validation", actor=self.provider)
        request_information(self.workflow, self.provider, "Provide the missing vehicle details")
        self.workflow.refresh_from_db()
        self.assertEqual(self.workflow.status, WorkflowStatus.INFORMATION_REQUIRED)

        response = self.customer_client.post(
            self.detail_url("information-submitted/"),
            {"reason": "Missing vehicle details supplied"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.workflow.refresh_from_db()
        self.assertEqual(self.workflow.status, WorkflowStatus.SUBMITTED)
        self.assertTrue(self.workflow.events.filter(action="information_submitted").exists())

    def test_document_download_is_protected_and_scoped(self):
        requirement = self.workflow.document_requirements.get(source="product_catalog")
        upload = self.customer_client.post(
            self.detail_url("documents/"),
            {
                "requirement": str(requirement.id),
                "file": SimpleUploadedFile("identity.pdf", b"%PDF-1.4 identity", content_type="application/pdf"),
            },
            format="multipart",
        )
        self.assertEqual(upload.status_code, status.HTTP_201_CREATED, upload.data)
        download_url = upload.data["download_endpoint"]
        denied = self.other_customer_client.get(download_url)
        self.assertEqual(denied.status_code, status.HTTP_404_NOT_FOUND)
        response = self.customer_client.get(download_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Cache-Control"], "private, no-store")

    def test_customers_cannot_record_insurer_decisions(self):
        response = self.customer_client.post(
            self.detail_url("decision/"),
            {"outcome": "approved", "reason": "Customer cannot decide"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_broker_requires_active_attribution_and_consent(self):
        broker_user = make_user("workflow.broker@example.com", role=User.Role.BROKER)
        broker = BrokerProfile.objects.create(
            user=broker_user,
            display_name="Workflow Broker",
            status=BrokerProfile.Status.VERIFIED,
            license_expiry_date=timezone.now().date() + timedelta(days=365),
        )
        InsurerBrokerAppointment.objects.create(
            broker=broker,
            insurer=self.insurer,
            status=InsurerBrokerAppointment.Status.ACTIVE,
        )
        broker_client = auth_client(broker_user)
        denied = broker_client.get(self.detail_url())
        self.assertEqual(denied.status_code, status.HTTP_404_NOT_FOUND)
        CustomerAttribution.objects.create(
            customer=self.customer,
            broker=broker,
            insurer=self.insurer,
            status=CustomerAttribution.Status.ACTIVE,
            consent_granted=True,
        )
        allowed = broker_client.get(self.detail_url())
        self.assertEqual(allowed.status_code, status.HTTP_200_OK)
        decision = broker_client.post(
            self.detail_url("decision/"),
            {"outcome": "approved", "reason": "Broker cannot decide"},
            format="json",
        )
        self.assertEqual(decision.status_code, status.HTTP_403_FORBIDDEN)

    def set_status(self, status):
        self.workflow.status = status
        self.workflow.save(update_fields=["status", "updated_at"])

    def upload_identity_document(self):
        requirement = self.workflow.document_requirements.get(source="product_catalog")
        upload = self.customer_client.post(
            self.detail_url("documents/"),
            {
                "requirement": str(requirement.id),
                "file": SimpleUploadedFile("identity.pdf", b"%PDF-1.4 identity", content_type="application/pdf"),
            },
            format="multipart",
        )
        self.assertEqual(upload.status_code, status.HTTP_201_CREATED, upload.data)
        return ApplicationDocument.objects.get(id=upload.data["id"])

    def make_broker_client(self):
        broker_user = make_user("workflow.metadata.broker@example.com", role=User.Role.BROKER)
        broker = BrokerProfile.objects.create(
            user=broker_user,
            display_name="Metadata Broker",
            status=BrokerProfile.Status.VERIFIED,
            license_expiry_date=timezone.now().date() + timedelta(days=365),
        )
        InsurerBrokerAppointment.objects.create(
            broker=broker,
            insurer=self.insurer,
            status=InsurerBrokerAppointment.Status.ACTIVE,
        )
        CustomerAttribution.objects.create(
            customer=self.customer,
            broker=broker,
            insurer=self.insurer,
            status=CustomerAttribution.Status.ACTIVE,
            consent_granted=True,
        )
        return auth_client(broker_user)

    def test_customer_withdrawal_matches_backend_authorised_statuses(self):
        for allowed in [
            WorkflowStatus.DRAFT,
            WorkflowStatus.SUBMITTED,
            WorkflowStatus.VALIDATION_PENDING,
            WorkflowStatus.DOCUMENTS_REQUIRED,
            WorkflowStatus.INFORMATION_REQUIRED,
        ]:
            with self.subTest(allowed=allowed):
                self.set_status(allowed)
                event_count = self.workflow.events.filter(action="withdraw").count()
                response = self.customer_client.post(self.detail_url("withdraw/"))
                self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
                self.workflow.refresh_from_db()
                self.assertEqual(self.workflow.status, WorkflowStatus.WITHDRAWN)
                self.assertEqual(self.workflow.events.filter(action="withdraw").count(), event_count + 1)

    def test_customer_withdrawal_direct_api_rejects_unauthorised_statuses(self):
        for denied in [
            WorkflowStatus.DOCUMENTS_SUBMITTED,
            WorkflowStatus.DOCUMENTS_UNDER_REVIEW,
            WorkflowStatus.UNDERWRITING_REVIEW,
            WorkflowStatus.PENDING_INSURER_DECISION,
            WorkflowStatus.APPROVED,
            WorkflowStatus.WITHDRAWN,
        ]:
            with self.subTest(denied=denied):
                self.set_status(denied)
                event_count = self.workflow.events.filter(action="withdraw").count()
                response = self.customer_client.post(self.detail_url("withdraw/"))
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                self.workflow.refresh_from_db()
                self.assertEqual(self.workflow.status, denied)
                self.assertEqual(self.workflow.events.filter(action="withdraw").count(), event_count)

    def test_customer_withdrawal_direct_api_rejects_non_owner(self):
        response = self.other_customer_client.post(self.detail_url("withdraw/"))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_sensitive_document_metadata_is_redacted_from_authorized_readers(self):
        document = self.upload_identity_document()
        document.reviewer_note = "Internal reviewer note"
        document.save(update_fields=["reviewer_note"])
        requirement = document.requirement
        requirement.reviewer_note = "Internal requirement note"
        requirement.source_reference = "private-underwriting-reference"
        requirement.save(update_fields=["reviewer_note", "source_reference"])
        ApplicationDecision.objects.create(
            workflow=self.workflow,
            outcome="approved",
            reason="Approved",
            notes="Internal decision notes",
            authority_role="underwriter",
            decision_snapshot={"internal": "value"},
            decided_by=self.underwriter,
            decided_at=timezone.now(),
        )

        customer = self.customer_client.get(self.detail_url())
        self.assertEqual(customer.status_code, status.HTTP_200_OK, customer.data)
        for item in customer.data["document_requirements"]:
            self.assertIsNone(item["reviewer_note"])
            self.assertIsNone(item["source_reference"])
        for item in customer.data["documents"]:
            self.assertIsNone(item["reviewer_note"])
        for item in customer.data["decisions"]:
            self.assertNotIn("notes", item)
            self.assertNotIn("authority_role", item)
            self.assertNotIn("decision_snapshot", item)
        for item in customer.data["events"]:
            self.assertNotIn("reason", item)
            self.assertNotIn("metadata", item)

        support = make_user("workflow.support@example.com", role="provider_staff")
        add_member(support, self.organization, role=Membership.Role.CUSTOMER_SERVICE)
        support_response = auth_client(support).get(self.detail_url())
        self.assertEqual(support_response.status_code, status.HTTP_200_OK, support_response.data)
        for item in support_response.data["document_requirements"]:
            self.assertIsNone(item["reviewer_note"])
            self.assertIsNone(item["source_reference"])
        for item in support_response.data["events"]:
            self.assertNotIn("reason", item)
            self.assertNotIn("metadata", item)

        internal = self.underwriter_client.get(self.detail_url())
        self.assertEqual(internal.status_code, status.HTTP_200_OK, internal.data)
        self.assertTrue(any(item["reviewer_note"] == "Internal requirement note" for item in internal.data["document_requirements"]))
        self.assertTrue(any(item["notes"] == "Internal decision notes" for item in internal.data["decisions"]))

    def test_broker_cannot_see_sensitive_document_metadata_or_cross_tenant_workflows(self):
        document = self.upload_identity_document()
        document.sensitivity = "sensitive"
        document.save(update_fields=["sensitivity"])
        requirement = document.requirement
        requirement.sensitivity = "sensitive"
        requirement.save(update_fields=["sensitivity"])
        broker_client = self.make_broker_client()

        listing = broker_client.get(self.detail_url("documents/"))
        self.assertEqual(listing.status_code, status.HTTP_200_OK, listing.data)
        self.assertEqual(listing.data, [])

        detail = broker_client.get(self.detail_url())
        self.assertEqual(detail.status_code, status.HTTP_200_OK, detail.data)
        self.assertEqual(detail.data["documents"], [])
        self.assertIsNone(detail.data["latest_decision"])

        other_org = make_org("Other Workflow Insurance")
        other_insurer = make_insurer(other_org, "Other Workflow Insurance")
        other_user = make_user("workflow.other.insurer@example.com", role="provider_admin")
        add_member(other_user, other_org, role=Membership.Role.ADMIN)
        cross_tenant = auth_client(other_user).get(self.detail_url())
        self.assertEqual(cross_tenant.status_code, status.HTTP_404_NOT_FOUND)

    @patch("apps.application_workflows.services._review_underwriting_document")
    def test_document_rejection_reason_is_validated_before_delegation(self, delegated):
        document = self.upload_identity_document()
        for payload in ({}, {"note": ""}, {"note": "   \t "}):
            with self.subTest(payload=payload):
                response = self.underwriter_client.post(
                    self.detail_url(f"documents/{document.id}/review/"),
                    {"verified": False, **payload},
                    format="json",
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
                document.refresh_from_db()
                self.assertEqual(document.verification_status, ApplicationDocument.VerificationStatus.UNVERIFIED)
                self.assertEqual(document.reviewer_note, "")
        delegated.assert_not_called()

        response = self.underwriter_client.post(
            self.detail_url(f"documents/{document.id}/review/"),
            {"verified": False, "note": "  Illegible scan  "},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        document.refresh_from_db()
        self.assertEqual(document.verification_status, ApplicationDocument.VerificationStatus.REJECTED)
        self.assertEqual(document.reviewer_note, "Illegible scan")
        delegated.assert_called_once()

    def test_underwriting_authority_is_not_created_automatically_and_decisions_fail_closed(self):
        UnderwritingAuthority.objects.all().delete()
        ensure = self.underwriter_client.post(self.detail_url("ensure-underwriting-case/"))
        self.assertEqual(ensure.status_code, status.HTTP_200_OK, ensure.data)
        self.assertFalse(UnderwritingAuthority.objects.filter(insurer=self.insurer).exists())

        response = self.underwriter_client.post(
            self.detail_url("decision/"),
            {"outcome": "approved", "reason": "No configured authority"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(ApplicationDecision.objects.filter(workflow=self.workflow).exists())

    def test_legacy_motor_endpoint_remains_read_only(self):
        response = self.customer_client.get("/api/v1/applications/motor/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("results", response.data)
        post_response = self.customer_client.post("/api/v1/applications/motor/", {}, format="json")
        self.assertEqual(post_response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
