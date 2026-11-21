from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.common.tests_utils import (
    add_member,
    create_submitted_application,
    make_insurer,
    make_org,
    make_product,
    make_user,
)
from apps.insurance.models import Application
from apps.organizations.models import Membership, Organization

from .models import (
    ApplicationAssignment,
    ApplicationDocumentRequest,
    ApplicationStatusHistory,
    CustomerNote,
)


class InsurerCRMTests(APITestCase):
    def setUp(self):
        self.insurer = make_insurer(name="CRM Insurer")
        self.other_org = make_org("Other CRM Insurer", org_type=Organization.Type.INSURER)
        self.other_org.status = Organization.Status.VERIFIED
        self.other_org.save(update_fields=["status"])
        self.other_insurer = make_insurer(org=self.other_org, name="Other CRM Insurer")

        self.manager = make_user(
            "crm.manager@example.com", role=User.Role.PROVIDER_ADMIN, first_name="Mia", last_name="Manager"
        )
        self.underwriter = make_user(
            "crm.underwriter@example.com", role=User.Role.PROVIDER_STAFF, first_name="Uma", last_name="Underwriter"
        )
        self.analyst = make_user(
            "crm.analyst@example.com", role=User.Role.PROVIDER_STAFF, first_name="Alex", last_name="Analyst"
        )
        self.outsider = make_user(
            "crm.outsider@example.com", role=User.Role.PROVIDER_STAFF, first_name="Owen", last_name="Outsider"
        )
        add_member(self.manager, self.insurer.organization, Membership.Role.OWNER)
        add_member(self.underwriter, self.insurer.organization, Membership.Role.UNDERWRITER)
        add_member(self.analyst, self.insurer.organization, Membership.Role.ANALYST)
        add_member(self.outsider, self.other_org, Membership.Role.OWNER)

        self.customer = make_user("crm.customer@example.com", first_name="Casey", last_name="Customer")
        self.other_customer = make_user("crm.other@example.com", first_name="Other", last_name="Customer")
        product = make_product(self.insurer, code="CRM-COMP")
        other_product = make_product(self.other_insurer, code="CRM-OTHER")
        self.application = create_submitted_application(self.customer, insurer=self.insurer, product=product)
        self.other_application = create_submitted_application(
            self.other_customer, insurer=self.other_insurer, product=other_product
        )

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def test_manager_assigns_application_and_history_is_recorded(self):
        self.authenticate(self.manager)
        response = self.client.post(
            reverse("application-assign", args=[self.application.id]),
            {"user_id": str(self.underwriter.id), "reason": "Underwriting queue"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        assignment = ApplicationAssignment.objects.get(application=self.application)
        self.assertEqual(assignment.assigned_to, self.underwriter)
        self.assertTrue(self.application.assignment_history.filter(action="assigned").exists())

        transition = self.client.post(
            reverse("application-transition", args=[self.application.id]),
            {"status": Application.Status.UNDER_REVIEW},
            format="json",
        )
        self.assertEqual(transition.status_code, status.HTTP_200_OK, transition.data)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.Status.UNDER_REVIEW)
        self.assertTrue(
            ApplicationStatusHistory.objects.filter(
                application=self.application,
                from_status=Application.Status.SUBMITTED,
                to_status=Application.Status.UNDER_REVIEW,
            ).exists()
        )

    def test_read_only_analyst_cannot_assign_or_transition(self):
        self.authenticate(self.analyst)
        assign = self.client.post(
            reverse("application-assign", args=[self.application.id]),
            {"user_id": str(self.underwriter.id)},
            format="json",
        )
        self.assertEqual(assign.status_code, status.HTTP_403_FORBIDDEN, assign.data)
        transition = self.client.post(
            reverse("application-transition", args=[self.application.id]),
            {"status": Application.Status.UNDER_REVIEW},
            format="json",
        )
        self.assertEqual(transition.status_code, status.HTTP_403_FORBIDDEN, transition.data)

    def test_application_queues_are_tenant_isolated(self):
        self.authenticate(self.outsider)
        response = self.client.get(reverse("application-list"), {"mine": "false"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        ids = {item["id"] for item in response.data["results"]}
        self.assertIn(str(self.other_application.id), ids)
        self.assertNotIn(str(self.application.id), ids)

    def test_document_request_and_customer_submission_flow(self):
        self.authenticate(self.manager)
        create = self.client.post(
            reverse("application-document-requests", args=[self.application.id]),
            {"name": "Logbook", "description": "Provide the vehicle logbook."},
            format="json",
        )
        self.assertEqual(create.status_code, status.HTTP_201_CREATED, create.data)
        document_id = create.data["id"]

        self.authenticate(self.customer)
        journey = self.client.get(reverse("customer-journey", args=[self.application.id]))
        self.assertEqual(journey.status_code, status.HTTP_200_OK, journey.data)
        self.assertEqual(journey.data["document_requests"][0]["status"], "requested")
        self.assertNotIn("notes", journey.data)

        submit = self.client.post(
            reverse("customer-document-submit", args=[document_id]),
            {"reference": "UPLOAD-REF-001"},
            format="json",
        )
        self.assertEqual(submit.status_code, status.HTTP_200_OK, submit.data)
        document = ApplicationDocumentRequest.objects.get(pk=document_id)
        self.assertEqual(document.status, ApplicationDocumentRequest.Status.SUBMITTED)
        self.assertEqual(document.reference, "UPLOAD-REF-001")

        self.authenticate(self.manager)
        verify = self.client.post(
            reverse("document-update-status", args=[document_id]),
            {"status": ApplicationDocumentRequest.Status.VERIFIED},
            format="json",
        )
        self.assertEqual(verify.status_code, status.HTTP_200_OK, verify.data)
        document.refresh_from_db()
        self.assertEqual(document.status, ApplicationDocumentRequest.Status.VERIFIED)

    def test_internal_notes_are_manager_only(self):
        self.authenticate(self.manager)
        create = self.client.post(
            reverse("application-notes", args=[self.application.id]),
            {"note": "Customer prefers email updates.", "visibility": "internal"},
            format="json",
        )
        self.assertEqual(create.status_code, status.HTTP_201_CREATED, create.data)
        self.assertEqual(CustomerNote.objects.count(), 1)

        self.authenticate(self.customer)
        journey = self.client.get(reverse("customer-journey", args=[self.application.id]))
        self.assertEqual(journey.status_code, status.HTTP_200_OK, journey.data)
        self.assertNotIn("notes", journey.data)

        self.authenticate(self.analyst)
        denied = self.client.get(reverse("application-notes", args=[self.application.id]))
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN, denied.data)

    def test_cannot_transition_from_submitted_to_policy_issued(self):
        self.authenticate(self.manager)
        response = self.client.post(
            reverse("application-transition", args=[self.application.id]),
            {"status": Application.Status.POLICY_ISSUED},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
