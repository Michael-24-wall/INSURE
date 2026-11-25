from django.test import TestCase

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.common.tests_utils import (
    add_member,
    auth_client,
    create_policy,
    make_insurer,
    make_org,
    make_product,
    make_user,
    make_vehicle,
)
from apps.insurance.models import Policy
from apps.organizations.models import Membership

from .renewal_models import RenewalCase

BASE = "/api/v1/renewal-cases/"


class RenewalCaseAccessTests(TestCase):
    def setUp(self):
        self.customer = make_user("rcust@example.com")
        self.other_customer = make_user("rcustother@example.com")
        self.org = make_org("Renewal Insurer")
        self.provider = make_user("rprovider@example.com", role=User.Role.PROVIDER_ADMIN)
        add_member(self.provider, self.org, Membership.Role.OWNER)
        self.insurer = make_insurer(self.org, "Renewal Insurer")
        self.product = make_product(self.insurer, code="RC-COMP")
        self.policy = create_policy(
            self.customer,
            insurer=self.insurer,
            product=self.product,
            vehicle=make_vehicle(self.customer, reg="KRC 001A"),
        )
        self.other_org = make_org("Renewal Other")
        self.other_provider = make_user("rproviderother@example.com", role=User.Role.PROVIDER_ADMIN)
        add_member(self.other_provider, self.other_org, Membership.Role.OWNER)
        self.other_insurer = make_insurer(self.other_org, "Renewal Other")
        self.other_product = make_product(self.other_insurer, code="RC-OTHER")
        self.other_policy = create_policy(
            self.other_customer,
            insurer=self.other_insurer,
            product=self.other_product,
            vehicle=make_vehicle(self.other_customer, reg="KRC 002A"),
        )
        self.customer_client = auth_client(self.customer)
        self.provider_client = auth_client(self.provider)

    def create_case(self, client, policy, **extra):
        payload = {"policy": str(policy.id), "notes": "Renewal follow-up"}
        payload.update(extra)
        return client.post(BASE, payload, content_type="application/json")

    def test_customer_creates_and_lists_only_own_cases(self):
        own = self.create_case(self.customer_client, self.policy)
        self.assertEqual(own.status_code, 201, own.content)
        other = self.create_case(auth_client(self.other_customer), self.other_policy)
        self.assertEqual(other.status_code, 201, other.content)

        own_list = self.customer_client.get(BASE).json()["results"]
        other_list = auth_client(self.other_customer).get(BASE).json()["results"]
        self.assertEqual({item["id"] for item in own_list}, {own.json()["id"]})
        self.assertEqual({item["id"] for item in other_list}, {other.json()["id"]})
        self.assertEqual(self.customer_client.get(f"{BASE}{other.json()['id']}/").status_code, 404)

    def test_customer_cannot_create_for_other_policy_or_cancelled_policy(self):
        response = self.create_case(self.customer_client, self.other_policy)
        self.assertEqual(response.status_code, 403, response.content)
        self.policy.status = Policy.Status.CANCELLED
        self.policy.save(update_fields=["status"])
        response = self.create_case(self.customer_client, self.policy)
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(RenewalCase.objects.count(), 0)

    def test_provider_queue_is_insurer_scoped(self):
        own = self.create_case(self.provider_client, self.policy)
        self.assertEqual(own.status_code, 201, own.content)
        other_client = auth_client(self.other_provider)
        self.assertEqual(other_client.get(BASE).json()["results"], [])
        self.assertEqual(other_client.get(f"{BASE}{own.json()['id']}/").status_code, 404)
        response = self.create_case(other_client, self.policy)
        self.assertEqual(response.status_code, 403, response.content)
        provider_ids = {item["id"] for item in self.provider_client.get(BASE).json()["results"]}
        self.assertIn(own.json()["id"], provider_ids)

    def test_invalid_transitions_rejected_and_audited(self):
        created = self.create_case(self.provider_client, self.policy)
        case_id = created.json()["id"]
        self.assertEqual(
            AuditLog.objects.filter(action="renewal_case.created", entity_id=case_id).count(), 1
        )

        contact = self.provider_client.post(f"{BASE}{case_id}/contact/")
        self.assertEqual(contact.status_code, 200, contact.content)
        self.assertEqual(contact.json()["status"], RenewalCase.Status.CONTACTED)
        self.assertEqual(
            AuditLog.objects.filter(action="renewal_case.contacted", entity_id=case_id).count(), 1
        )

        repeated = self.provider_client.post(f"{BASE}{case_id}/contact/")
        self.assertEqual(repeated.status_code, 400, repeated.content)
        customer_action = self.customer_client.post(f"{BASE}{case_id}/close/")
        self.assertEqual(customer_action.status_code, 403, customer_action.content)

        close = self.provider_client.post(f"{BASE}{case_id}/close/")
        self.assertEqual(close.status_code, 200, close.content)
        self.assertEqual(close.json()["status"], RenewalCase.Status.CLOSED)
        quote = self.provider_client.post(f"{BASE}{case_id}/quote-sent/")
        self.assertEqual(quote.status_code, 400, quote.content)
        self.assertEqual(
            AuditLog.objects.filter(action="renewal_case.closed", entity_id=case_id).count(), 1
        )

    def test_complete_requires_renewable_policy_status(self):
        created = self.create_case(self.provider_client, self.policy)
        case_id = created.json()["id"]
        self.assertEqual(self.provider_client.post(f"{BASE}{case_id}/contact/").status_code, 200)
        update = self.provider_client.patch(
            f"{BASE}{case_id}/",
            {"status": RenewalCase.Status.IN_PROGRESS},
            content_type="application/json",
        )
        self.assertEqual(update.status_code, 200, update.content)

        self.policy.status = Policy.Status.CANCELLED
        self.policy.save(update_fields=["status"])
        blocked = self.provider_client.post(f"{BASE}{case_id}/complete/")
        self.assertEqual(blocked.status_code, 400, blocked.content)
        self.assertFalse(AuditLog.objects.filter(action="renewal_case.completed", entity_id=case_id).exists())

        self.policy.status = Policy.Status.EXPIRED
        self.policy.save(update_fields=["status"])
        complete = self.provider_client.post(f"{BASE}{case_id}/complete/")
        self.assertEqual(complete.status_code, 200, complete.content)
        self.assertEqual(complete.json()["status"], RenewalCase.Status.COMPLETED)
        self.assertTrue(AuditLog.objects.filter(action="renewal_case.completed", entity_id=case_id).exists())

    def test_claim_and_admin_assign(self):
        staff = make_user("rstaff@example.com", role=User.Role.PROVIDER_STAFF)
        add_member(staff, self.org, Membership.Role.STAFF)
        staff_client = auth_client(staff)
        created = self.create_case(self.provider_client, self.policy)
        case_id = created.json()["id"]

        claim = staff_client.post(f"{BASE}{case_id}/claim/")
        self.assertEqual(claim.status_code, 200, claim.content)
        self.assertEqual(claim.json()["assigned_to"], str(staff.id))
        self.assertTrue(AuditLog.objects.filter(action="renewal_case.claimed", entity_id=case_id).exists())

        denied = staff_client.post(
            f"{BASE}{case_id}/assign/", {"assigned_to": str(staff.id)}, content_type="application/json"
        )
        self.assertEqual(denied.status_code, 403, denied.content)
        assign = self.provider_client.post(
            f"{BASE}{case_id}/assign/", {"assigned_to": str(staff.id)}, content_type="application/json"
        )
        self.assertEqual(assign.status_code, 200, assign.content)
        self.assertEqual(assign.json()["assigned_to"], str(staff.id))
        self.assertTrue(AuditLog.objects.filter(action="renewal_case.assigned", entity_id=case_id).exists())
