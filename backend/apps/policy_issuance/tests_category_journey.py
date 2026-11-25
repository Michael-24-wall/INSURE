import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.application_workflows.models import ApplicationWorkflow, WorkflowStatus
from apps.common.category_workflows import CLAIM_TYPES, DEFAULT_RENEWAL_MODE, SENSITIVE_DATA, STABLE_CODES
from apps.common.tests_utils import add_member, make_user
from apps.common.tests_utils_categories import (
    category_auth_client,
    consent_for_definition,
    create_approved_eligibility,
    create_approved_pricing,
    create_published_product,
    make_category_stack,
    minimal_answers_for_definition,
    platform_questionnaire,
    quote_product,
    upload_claim_document,
    valid_application_payload,
)
from apps.organizations.models import Membership
from apps.payments.models import Payment
from apps.underwriting.models import UnderwritingAuthority

from .models import MultilinePolicy
from .renewal_models import MultilineRenewalCase

RENEWAL_BASE = "/api/v1/multiline-policies/renewal-cases/"


class AllCategoryEndToEndJourneyTests(APITestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp(prefix="category-journey-")
        self.override = override_settings(MEDIA_ROOT=self.media_root)
        self.override.enable()

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media_root, ignore_errors=True)

    def drive_workflow_to_policy(self, stack, code, workflow, start_date=None):
        customer_client = stack["customer_client"]
        reviewer_client = stack["reviewer_client"]
        provider_client = stack["provider_client"]
        base = f"/api/v1/applications/workflows/{workflow.id}/"

        details = customer_client.patch(
            f"{base}details/", {"data": valid_application_payload(code)}, format="json"
        )
        self.assertEqual(details.status_code, status.HTTP_200_OK, details.data)
        self.assertTrue(details.data["completeness"]["complete"])

        submitted = customer_client.post(f"{base}submit/")
        self.assertEqual(submitted.status_code, status.HTTP_200_OK, submitted.data)

        first_requirement = workflow.document_requirements.filter(required=True).first()
        self.assertIsNotNone(first_requirement)
        upload = customer_client.post(
            f"{base}documents/",
            {
                "requirement": str(first_requirement.id),
                "file": SimpleUploadedFile(
                    f"{first_requirement.document_type}.pdf",
                    b"%PDF-1.4 journey document",
                    content_type="application/pdf",
                ),
            },
            format="multipart",
        )
        self.assertEqual(upload.status_code, status.HTTP_201_CREATED, upload.data)

        for document in workflow.documents.filter(is_current=True):
            reviewed = reviewer_client.post(
                f"{base}documents/{document.id}/review/",
                {"verified": True, "note": "Document confirmed"},
                format="json",
            )
            self.assertEqual(reviewed.status_code, status.HTTP_200_OK, reviewed.data)

        ensured = reviewer_client.post(f"{base}ensure-underwriting-case/")
        self.assertEqual(ensured.status_code, status.HTTP_200_OK, ensured.data)
        for requirement in workflow.document_requirements.filter(required=True).exclude(status="verified"):
            upload = reviewer_client.post(
                f"{base}documents/",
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
            reviewed = reviewer_client.post(
                f"{base}documents/{upload.data['id']}/review/",
                {"verified": True, "note": "Supporting document confirmed"},
                format="json",
            )
            self.assertEqual(reviewed.status_code, status.HTTP_200_OK, reviewed.data)

        denied_decision = customer_client.post(
            f"{base}decision/", {"outcome": "approved", "reason": "Customer cannot decide"}, format="json"
        )
        self.assertEqual(denied_decision.status_code, status.HTTP_403_FORBIDDEN)
        decision = reviewer_client.post(
            f"{base}decision/", {"outcome": "approved", "reason": "Meets insurer requirements"}, format="json"
        )
        self.assertEqual(decision.status_code, status.HTTP_200_OK, decision.data)
        handoff = reviewer_client.post(f"{base}issuance-handoff/")
        self.assertEqual(handoff.status_code, status.HTTP_200_OK, handoff.data)
        self.assertEqual(handoff.data["status"], "ready")

        initiated = customer_client.post(
            "/api/v1/payments/initiate/",
            {"dynamic_application": str(workflow.application_id), "method": Payment.Method.BANK},
            format="json",
        )
        self.assertEqual(initiated.status_code, status.HTTP_201_CREATED, initiated.data)
        payment_id = initiated.data["payment"]["id"]
        customer_verify = customer_client.post(
            f"/api/v1/payments/{payment_id}/verify/", {"provider_reference": "SELF-VERIFY"}, format="json"
        )
        self.assertEqual(customer_verify.status_code, status.HTTP_403_FORBIDDEN)
        verified = provider_client.post(
            f"/api/v1/payments/{payment_id}/verify/",
            {"provider_reference": f"JOURNEY-{code}-{workflow.application_id}"},
            format="json",
        )
        self.assertEqual(verified.status_code, status.HTTP_200_OK, verified.data)
        self.assertEqual(verified.data["status"], Payment.Status.SUCCEEDED)

        start_date = start_date or (timezone.now().date() - timedelta(days=10))
        issued = reviewer_client.post(
            f"{base}issue-policy/",
            {
                "start_date": start_date.isoformat(),
                "end_date": (start_date + timedelta(days=365)).isoformat(),
                "provider_reference": f"JOURNEY-POLICY-{code}-{workflow.application_id}",
            },
            format="json",
        )
        self.assertEqual(issued.status_code, status.HTTP_201_CREATED, issued.data)
        workflow.refresh_from_db()
        self.assertEqual(workflow.status, WorkflowStatus.POLICY_ISSUED)
        return MultilinePolicy.objects.get(id=issued.data["id"])

    def run_category_journey(self, code, index):
        stack = make_category_stack(label="Journey", category_code=code, index=index)
        other_stack = make_category_stack(label="JourneyOther", category_code=code, index=100 + index)
        other_customer = make_user(f"journey.other.customer.{code}.{index}@example.com", role="customer")
        other_customer_client = category_auth_client(other_customer)
        product = create_published_product(stack, code, code=f"{code.upper()}-J-{index}")
        schema = platform_questionnaire(code)
        answers, sensitive = minimal_answers_for_definition(schema.definition)
        consent = consent_for_definition(schema.definition)
        create_approved_pricing(stack["insurer"], product, stack["profile"], stack["provider"], amount="1500.00")
        create_approved_eligibility(stack["insurer"], product, stack["profile"], stack["provider"])
        UnderwritingAuthority.objects.create(
            insurer=stack["insurer"],
            role=Membership.Role.UNDERWRITER,
            category_profile=stack["profile"],
            can_review=True,
            can_approve=True,
            can_decline=True,
        )

        marketplace = self.client.get(f"/api/v1/catalog/public/products/{product.id}/")
        self.assertEqual(marketplace.status_code, status.HTTP_200_OK, marketplace.data)

        quoted = quote_product(stack["customer_client"], product, schema, answers, sensitive, consent)
        self.assertEqual(quoted.status_code, status.HTTP_201_CREATED, quoted.data)
        self.assertEqual(quoted.data["status"], "quoted")
        created = stack["customer_client"].post(
            "/api/v1/applications/create/", {"quotation": quoted.data["id"]}, format="json"
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        workflow = ApplicationWorkflow.objects.get(id=created.data["id"])
        self.assertEqual(workflow.category_code, code)

        policy = self.drive_workflow_to_policy(stack, code, workflow)
        self.assertEqual(policy.category_code, code)
        self.assertEqual(str(policy.premium), "1500.00")
        with policy.certificate.open("rb") as certificate:
            self.assertTrue(certificate.read().startswith(b"%PDF"))

        document_url = f"/api/v1/multiline-policies/policies/{policy.id}/document/"
        self.assertEqual(stack["customer_client"].get(document_url).status_code, status.HTTP_200_OK)
        self.assertEqual(other_customer_client.get(document_url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(
            other_stack["provider_client"].get(f"/api/v1/multiline-policies/policies/{policy.id}/").status_code,
            status.HTTP_404_NOT_FOUND,
        )

        officer = make_user(f"journey.officer.{code}.{index}@example.com", role="claims_officer")
        add_member(officer, stack["org"], Membership.Role.CLAIMS)
        officer_client = category_auth_client(officer)
        claim = stack["customer_client"].post(
            "/api/v1/claims/",
            {
                "multiline_policy": str(policy.id),
                "claim_type": CLAIM_TYPES[code][0],
                "incident_date": timezone.now().date().isoformat(),
                "location": "Nairobi",
                "description": f"Covered loss under the {code} journey policy.",
                "amount_claimed": "1000.00",
            },
            format="json",
        )
        self.assertEqual(claim.status_code, status.HTTP_201_CREATED, claim.data)
        claim_id = claim.data["id"]
        uploaded = upload_claim_document(stack["customer_client"], claim_id, filename=f"{code}-journey-evidence.pdf")
        self.assertEqual(uploaded.status_code, status.HTTP_201_CREATED, uploaded.content)
        assigned = stack["provider_client"].post(
            f"/api/v1/claims/{claim_id}/assign-officer/", {"officer": str(officer.id)}, format="json"
        )
        self.assertEqual(assigned.status_code, status.HTTP_200_OK, assigned.content)
        self.assertEqual(officer_client.post(f"/api/v1/claims/{claim_id}/review/").status_code, status.HTTP_200_OK)
        inspector = make_user(f"journey.inspector.{code}.{index}@example.com", role="inspector")
        scheduled = stack["provider_client"].post(
            f"/api/v1/claims/{claim_id}/schedule-multiline-assessment/",
            {
                "inspector": str(inspector.id),
                "scheduled_at": timezone.now().isoformat(),
                "location": "Nairobi",
            },
            format="json",
        )
        self.assertEqual(scheduled.status_code, status.HTTP_201_CREATED, scheduled.content)
        self.assertEqual(officer_client.post(f"/api/v1/claims/{claim_id}/assess/").status_code, status.HTTP_200_OK)
        approved = officer_client.post(
            f"/api/v1/claims/{claim_id}/approve/",
            {"approved_amount": "900.00", "notes": "Approved"},
            format="json",
        )
        self.assertEqual(approved.status_code, status.HTTP_200_OK, approved.content)
        settled = officer_client.post(
            f"/api/v1/claims/{claim_id}/settle/",
            {"settled_amount": "900.00", "settlement_reference": f"JSET-{code}-{index}"},
            format="json",
        )
        self.assertEqual(settled.status_code, status.HTTP_200_OK, settled.content)
        self.assertEqual(settled.json()["status"], "settled")

        case_response = stack["customer_client"].post(
            RENEWAL_BASE, {"source_policy": str(policy.id)}, format="json"
        )
        self.assertEqual(case_response.status_code, status.HTTP_201_CREATED, case_response.content)
        case_id = case_response.json()["id"]
        self.assertEqual(case_response.json()["renewal_mode"], DEFAULT_RENEWAL_MODE[code])
        if SENSITIVE_DATA[code]:
            started = stack["customer_client"].post(
                f"{RENEWAL_BASE}{case_id}/start-renewal/",
                {"answers": answers, "sensitive_answers": sensitive, "consent": consent},
                format="json",
            )
        else:
            started = stack["provider_client"].post(f"{RENEWAL_BASE}{case_id}/start-renewal/")
        self.assertEqual(started.status_code, status.HTTP_200_OK, started.content)
        case = MultilineRenewalCase.objects.get(id=case_id)
        self.assertEqual(case.status, MultilineRenewalCase.Status.IN_PROGRESS)
        renewal_workflow = case.renewal_workflow
        self.assertNotEqual(renewal_workflow.pk, workflow.pk)
        self.assertEqual(renewal_workflow.category_code, code)

        renewed_policy = self.drive_workflow_to_policy(
            stack, code, renewal_workflow, start_date=policy.end_date + timedelta(days=1)
        )
        self.assertEqual(renewed_policy.category_code, code)
        completed = stack["provider_client"].post(
            f"{RENEWAL_BASE}{case_id}/complete/", {"renewed_policy": str(renewed_policy.id)}, format="json"
        )
        self.assertEqual(completed.status_code, status.HTTP_200_OK, completed.content)
        case.refresh_from_db()
        self.assertEqual(case.status, MultilineRenewalCase.Status.COMPLETED)
        self.assertEqual(case.renewed_policy_id, renewed_policy.id)


def _journey_test(code, index):
    def test(self):
        self.run_category_journey(code, index)

    test.__name__ = f"test_{code}_full_journey"
    return test


for _index, _code in enumerate(STABLE_CODES, start=1):
    setattr(AllCategoryEndToEndJourneyTests, f"test_{_code}_full_journey", _journey_test(_code, _index))
