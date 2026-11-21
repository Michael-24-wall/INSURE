from datetime import date, timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.broker_network.models import BrokerProfile, InsurerBrokerAppointment
from apps.common.tests_utils import make_insurer, make_org, make_user, make_vehicle
from apps.insurance.models import QuotationRequest
from apps.organizations.models import Organization

from .models import (
    AttributionChangeRequest,
    BrokerReferralCode,
    CustomerAttribution,
    CustomerReferral,
    ReferralValidationAttempt,
    WorkflowAttribution,
)
from .services import record_workflow_attribution


class CustomerAttributionTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            email="admin@example.com",
            password="StrongPass123!",
            first_name="Platform",
            last_name="Admin",
        )
        self.broker_user = User.objects.create_user(
            email="broker@example.com",
            password="StrongPass123!",
            role=User.Role.BROKER,
            first_name="Brian",
            last_name="Broker",
        )
        self.broker = BrokerProfile.objects.create(
            user=self.broker_user,
            display_name="Brian Broker",
            license_number="BR-LIC-001",
            license_expiry_date=date.today() + timedelta(days=365),
            status=BrokerProfile.Status.VERIFIED,
        )
        self.insurer = make_insurer(name="Attribution Insurer")
        self.insurer.is_active = True
        self.insurer.save(update_fields=["is_active"])
        self.other_org = make_org("Other Attributed Insurer", org_type=Organization.Type.INSURER)
        self.other_org.status = Organization.Status.VERIFIED
        self.other_org.save(update_fields=["status"])
        self.other_insurer = make_insurer(org=self.other_org, name="Other Attributed Insurer")
        self.appointment = InsurerBrokerAppointment.objects.create(
            broker=self.broker,
            insurer=self.insurer,
            status=InsurerBrokerAppointment.Status.ACTIVE,
            effective_from=timezone.now().date(),
            expires_at=timezone.now().date() + timedelta(days=180),
            activated_at=timezone.now(),
            created_by=self.admin,
        )

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def create_code(self, insurer=None):
        self.authenticate(self.broker_user)
        response = self.client.post(
            reverse("broker-referral-codes-list"),
            {"insurer": str((insurer or self.insurer).id), "label": "Campaign"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return response.data["code"]

    def test_duplicate_active_referral_code_is_rejected(self):
        self.create_code()
        response = self.client.post(
            reverse("broker-referral-codes-list"),
            {"insurer": str(self.insurer.id), "label": "Duplicate"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)

    def register(self, email, code=None, consent=False, insurer=None):
        self.client.force_authenticate(user=None)
        payload = {
            "email": email,
            "password": "StrongPass123!",
            "first_name": "Casey",
            "last_name": "Customer",
            "phone": "+254700000001",
            "referral_code": code or "",
            "consent_to_referral_attribution": consent,
            "insurer": str(insurer.id) if insurer else "",
        }
        return self.client.post(reverse("register-customer"), payload, format="json")

    def test_broker_creates_insurer_specific_referral_code_and_public_lookup(self):
        code = self.create_code()

        lookup = self.client.get(reverse("public-referral-detail", args=[code]))
        self.assertEqual(lookup.status_code, status.HTTP_200_OK, lookup.data)
        self.assertEqual(lookup.data["broker_name"], "Brian Broker")
        self.assertEqual(lookup.data["insurer_name"], "Attribution Insurer")

        mismatch = self.client.get(
            reverse("public-referral-detail", args=[code]),
            {"insurer": str(self.other_insurer.id)},
        )
        self.assertEqual(mismatch.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(ReferralValidationAttempt.objects.filter(reason="insurer_mismatch").exists())

    def test_valid_referral_registration_creates_referral_and_attribution(self):
        code = self.create_code()

        response = self.register("referred@example.com", code=code, consent=True, insurer=self.insurer)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertIn("referral", response.data)
        self.assertEqual(CustomerReferral.objects.count(), 1)
        attribution = CustomerAttribution.objects.get()
        self.assertEqual(attribution.status, CustomerAttribution.Status.ACTIVE)
        self.assertEqual(attribution.broker, self.broker)
        self.assertTrue(attribution.consent_granted)
        self.assertEqual(attribution.consent_version, "broker-attribution-v1")

    def test_invalid_or_unconsented_referral_does_not_block_registration(self):
        code = self.create_code()

        invalid = self.register("invalid-ref@example.com", code="REF-NOPE", consent=True)
        self.assertEqual(invalid.status_code, status.HTTP_201_CREATED, invalid.data)
        self.assertIn("referral_warning", invalid.data)
        self.assertEqual(CustomerAttribution.objects.count(), 0)

        no_consent = self.register("no-consent@example.com", code=code, consent=False)
        self.assertEqual(no_consent.status_code, status.HTTP_201_CREATED, no_consent.data)
        self.assertIn("referral_warning", no_consent.data)
        self.assertEqual(CustomerAttribution.objects.count(), 0)
        self.assertTrue(ReferralValidationAttempt.objects.filter(reason="consent_not_granted").exists())

    def test_customer_change_request_requires_admin_approval(self):
        code = self.create_code()
        self.register("change@example.com", code=code, consent=True, insurer=self.insurer)
        customer = User.objects.get(email="change@example.com")
        attribution = CustomerAttribution.objects.get(customer=customer)

        self.authenticate(customer)
        create = self.client.post(
            reverse("attribution-change-requests-list"),
            {
                "attribution": str(attribution.id),
                "action": AttributionChangeRequest.Action.REVOKE,
                "reason": "I registered directly.",
                "confirm_customer": True,
            },
            format="json",
        )
        self.assertEqual(create.status_code, status.HTTP_201_CREATED, create.data)
        change_request = AttributionChangeRequest.objects.get(reference=create.data["reference"])
        self.assertEqual(change_request.status, AttributionChangeRequest.Status.PENDING)
        attribution.refresh_from_db()
        self.assertEqual(attribution.status, CustomerAttribution.Status.ACTIVE)

        self.authenticate(self.admin)
        approve = self.client.post(
            reverse("attribution-change-requests-approve", args=[change_request.id]),
            {"notes": "Confirmed by customer."},
            format="json",
        )
        self.assertEqual(approve.status_code, status.HTTP_200_OK, approve.data)
        attribution.refresh_from_db()
        self.assertEqual(attribution.status, CustomerAttribution.Status.REVOKED)

    def test_workflow_attribution_follows_referred_customer_into_quote_request(self):
        code = self.create_code()
        self.register("workflow@example.com", code=code, consent=True, insurer=self.insurer)
        customer = User.objects.get(email="workflow@example.com")
        vehicle = make_vehicle(customer, reg="ATTR 001A")
        request = QuotationRequest.objects.create(
            request_number="QR-ATTR-001",
            customer=customer,
            vehicle=vehicle,
            insurer=self.insurer,
            coverage_type="comprehensive",
            sum_insured=Decimal("2000000.00"),
            desired_start_date=timezone.now().date() + timedelta(days=2),
            expires_at=timezone.now() + timedelta(days=14),
        )

        record = record_workflow_attribution(quotation_request=request)
        self.assertEqual(record.source, WorkflowAttribution.Source.BROKER_REFERRAL)
        self.assertEqual(record.broker, self.broker)
        self.assertIsNotNone(record.attribution_id)

        self.authenticate(self.admin)
        listing = self.client.get(reverse("workflow-attributions-list"))
        self.assertEqual(listing.status_code, status.HTTP_200_OK, listing.data)
        self.assertEqual(listing.data["results"][0]["broker_name"], "Brian Broker")
