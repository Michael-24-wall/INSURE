import shutil
import tempfile
from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.broker_network.models import (
    BrokerApplication,
    BrokerDocument,
    BrokerProfile,
    InsurerBrokerAppointment,
)
from apps.insurance.models import Insurer
from apps.organizations.models import Membership, Organization

MEDIA_ROOT = tempfile.mkdtemp(prefix="broker-network-tests-")


@override_settings(MEDIA_ROOT=MEDIA_ROOT)
class BrokerNetworkTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(MEDIA_ROOT, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.admin = User.objects.create_superuser(
            email="admin@example.com", password="StrongPass123!", first_name="Platform", last_name="Admin"
        )
        self.broker_user = User.objects.create_user(
            email="broker@example.com",
            password="StrongPass123!",
            role=User.Role.BROKER,
            first_name="Brian",
            last_name="Broker",
        )
        self.other_broker_user = User.objects.create_user(
            email="other@example.com",
            password="StrongPass123!",
            role=User.Role.BROKER,
            first_name="Olivia",
            last_name="Other",
        )
        self.broker = BrokerProfile.objects.create(
            user=self.broker_user,
            display_name="Brian Broker",
            license_number="BR-LIC-001",
            license_expiry_date=date.today() + timedelta(days=365),
        )
        self.other_broker = BrokerProfile.objects.create(
            user=self.other_broker_user,
            display_name="Olivia Other",
            license_number="BR-LIC-002",
        )
        self.insurer_a = self.create_insurer("Insurer A", "org-a@example.com")
        self.insurer_b = self.create_insurer("Insurer B", "org-b@example.com")
        self.insurer_user = User.objects.create_user(
            email="staff@example.com",
            password="StrongPass123!",
            role=User.Role.PROVIDER_ADMIN,
            first_name="Insurer",
            last_name="Staff",
        )
        Membership.objects.create(
            user=self.insurer_user,
            organization=self.insurer_a.organization,
            role=Membership.Role.OWNER,
        )

    def create_insurer(self, name, email):
        organization = Organization.objects.create(
            name=name,
            organization_type=Organization.Type.INSURER,
            status=Organization.Status.VERIFIED,
            email=email,
        )
        return Insurer.objects.create(organization=organization, display_name=name)

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def verify_broker(self, broker=None):
        self.authenticate(self.admin)
        broker = broker or self.broker
        response = self.client.post(
            reverse("broker-profiles-verify", kwargs={"pk": broker.id}),
            {"verified": True, "notes": "Licence verified"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        broker.refresh_from_db()
        return broker

    def upload_document(self, broker=None, title="Licence certificate"):
        self.authenticate(broker.user if broker else self.broker_user)
        upload = SimpleUploadedFile("licence.pdf", b"%PDF-1.4 broker licence", content_type="application/pdf")
        return self.client.post(
            reverse("broker-documents-list"),
            {"document_type": "license", "title": title, "file": upload},
            format="multipart",
        )

    def create_application(self, insurer=None):
        insurer = insurer or self.insurer_a
        return self.client.post(
            reverse("broker-applications-list"),
            {"insurer": str(insurer.id), "notes": "Please appoint me"},
            format="json",
        )

    def test_broker_registration_creates_pending_profile_without_operating_rights(self):
        self.client.force_authenticate(user=None)
        response = self.client.post(
            reverse("register-broker"),
            {
                "email": "newbroker@example.com",
                "password": "StrongPass123!",
                "first_name": "New",
                "last_name": "Broker",
                "license_number": "NEW-LIC-001",
                "broker_type": "individual",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        user = User.objects.get(email="newbroker@example.com")
        profile = BrokerProfile.objects.get(user=user)
        self.assertEqual(user.role, User.Role.BROKER)
        self.assertEqual(profile.status, BrokerProfile.Status.PENDING)
        self.assertFalse(profile.can_operate)
        self.assertTrue(AuditLog.objects.filter(action="BROKER_PROFILE_CREATED").exists())

    def test_unverified_broker_cannot_create_application(self):
        self.authenticate(self.broker_user)
        response = self.create_application()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)

    def test_verified_broker_can_submit_application_and_insurer_can_view_history(self):
        self.verify_broker()
        self.authenticate(self.broker_user)
        response = self.create_application()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        application_id = response.data["id"]
        submit = self.client.post(
            reverse("broker-applications-submit", kwargs={"pk": application_id}), {}, format="json"
        )
        self.assertEqual(submit.status_code, status.HTTP_200_OK, submit.data)
        self.assertEqual(submit.data["status"], "submitted")
        self.assertTrue(
            BrokerApplication.objects.get(id=application_id).history.filter(to_status="submitted").exists()
        )

        self.authenticate(self.insurer_user)
        listing = self.client.get(reverse("broker-applications-list"))
        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertEqual(listing.data["count"], 1)
        info = self.client.post(
            reverse("broker-applications-request-info", kwargs={"pk": application_id}),
            {"notes": "Upload your professional indemnity certificate."},
            format="json",
        )
        self.assertEqual(info.status_code, status.HTTP_200_OK, info.data)
        self.assertEqual(info.data["status"], "more_info")

    def test_insurer_can_reject_application_without_creating_appointment(self):
        self.verify_broker()
        self.authenticate(self.broker_user)
        application = self.create_application()
        self.client.post(
            reverse("broker-applications-submit", kwargs={"pk": application.data["id"]}), {}, format="json"
        )

        self.authenticate(self.insurer_user)
        response = self.client.post(
            reverse("broker-applications-reject", kwargs={"pk": application.data["id"]}),
            {"notes": "Insufficient cover"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["status"], "rejected")
        self.assertEqual(InsurerBrokerAppointment.objects.count(), 0)
        self.assertTrue(
            BrokerApplication.objects.get(id=application.data["id"]).history.filter(to_status="rejected").exists()
        )

    def test_application_approval_creates_insurer_specific_appointment(self):
        self.verify_broker()
        self.authenticate(self.broker_user)
        app_a = self.create_application(self.insurer_a)
        self.client.post(
            reverse("broker-applications-submit", kwargs={"pk": app_a.data["id"]}), {}, format="json"
        )
        app_b = self.create_application(self.insurer_b)
        self.client.post(
            reverse("broker-applications-submit", kwargs={"pk": app_b.data["id"]}), {}, format="json"
        )

        self.authenticate(self.insurer_user)
        approve = self.client.post(
            reverse("broker-applications-approve", kwargs={"pk": app_a.data["id"]}),
            {"notes": "Approved", "expires_at": str(date.today() + timedelta(days=365))},
            format="json",
        )
        self.assertEqual(approve.status_code, status.HTTP_201_CREATED, approve.data)
        self.assertEqual(InsurerBrokerAppointment.objects.count(), 1)
        self.assertEqual(str(approve.data["insurer"]), str(self.insurer_a.id))
        self.assertEqual(
            BrokerApplication.objects.get(id=app_b.data["id"]).status,
            BrokerApplication.Status.SUBMITTED,
        )
        self.assertTrue(AuditLog.objects.filter(action="BROKER_APPOINTMENT_CREATED").exists())

    def test_suspending_one_appointment_does_not_affect_another(self):
        self.verify_broker()
        self.authenticate(self.admin)
        appointment_a = InsurerBrokerAppointment.objects.create(
            broker=self.broker, insurer=self.insurer_a, effective_from=date.today()
        )
        appointment_b = InsurerBrokerAppointment.objects.create(
            broker=self.broker, insurer=self.insurer_b, effective_from=date.today()
        )
        self.authenticate(self.insurer_user)
        response = self.client.post(
            reverse("broker-appointments-suspend", kwargs={"pk": appointment_a.id}),
            {"reason": "Compliance review"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        appointment_a.refresh_from_db()
        appointment_b.refresh_from_db()
        self.assertEqual(appointment_a.status, InsurerBrokerAppointment.Status.SUSPENDED)
        self.assertEqual(appointment_b.status, InsurerBrokerAppointment.Status.ACTIVE)
        self.assertTrue(appointment_b.can_create_referrals)

        self.authenticate(self.broker_user)
        eligibility = self.client.get(reverse("broker-referral-eligibility"))
        self.assertEqual(eligibility.status_code, status.HTTP_200_OK, eligibility.data)
        self.assertEqual(len(eligibility.data["appointments"]), 1)

    def test_expiring_appointment_blocks_referrals_until_renewed(self):
        self.verify_broker()
        self.authenticate(self.broker_user)
        application = self.create_application()
        self.client.post(
            reverse("broker-applications-submit", kwargs={"pk": application.data["id"]}), {}, format="json"
        )

        self.authenticate(self.insurer_user)
        approved = self.client.post(
            reverse("broker-applications-approve", kwargs={"pk": application.data["id"]}),
            {"notes": "Approved", "expires_at": str(date.today() + timedelta(days=30))},
            format="json",
        )
        self.assertEqual(approved.status_code, status.HTTP_201_CREATED, approved.data)
        appointment_id = approved.data["id"]

        expire = self.client.post(
            reverse("broker-appointments-expire", kwargs={"pk": appointment_id}),
            {"notes": "Licence lapse"},
            format="json",
        )
        self.assertEqual(expire.status_code, status.HTTP_200_OK, expire.data)

        self.authenticate(self.broker_user)
        blocked = self.client.get(reverse("broker-referral-eligibility"))
        self.assertEqual(blocked.status_code, status.HTTP_403_FORBIDDEN)

        self.authenticate(self.insurer_user)
        renew = self.client.post(
            reverse("broker-appointments-renew", kwargs={"pk": appointment_id}),
            {"expires_at": str(date.today() + timedelta(days=365)), "notes": "Corrected licence"},
            format="json",
        )
        self.assertEqual(renew.status_code, status.HTTP_201_CREATED, renew.data)
        self.assertIsNone(renew.data["application"])
        self.assertEqual(
            InsurerBrokerAppointment.objects.get(id=appointment_id).status,
            InsurerBrokerAppointment.Status.RENEWED,
        )

        self.authenticate(self.broker_user)
        allowed = self.client.get(reverse("broker-referral-eligibility"))
        self.assertEqual(allowed.status_code, status.HTTP_200_OK, allowed.data)
        self.assertEqual(len(allowed.data["appointments"]), 1)

    def test_expired_and_suspended_appointments_cannot_create_referrals(self):
        self.verify_broker()
        self.authenticate(self.admin)
        appointment = InsurerBrokerAppointment.objects.create(
            broker=self.broker, insurer=self.insurer_a, effective_from=date.today()
        )
        self.client.post(
            reverse("broker-appointments-suspend", kwargs={"pk": appointment.id}),
            {"reason": "Suspended"},
            format="json",
        )
        self.authenticate(self.broker_user)
        response = self.client.get(reverse("broker-referral-eligibility"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_brokers_cannot_access_other_broker_documents_or_applications(self):
        self.verify_broker(self.other_broker)
        document = BrokerDocument.objects.create(
            broker=self.other_broker, title="Private licence", file="brokers/private.pdf"
        )
        application = BrokerApplication.objects.create(broker=self.other_broker, insurer=self.insurer_a)
        self.authenticate(self.broker_user)
        self.assertEqual(
            self.client.get(reverse("broker-documents-detail", kwargs={"pk": document.id})).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.get(reverse("broker-applications-detail", kwargs={"pk": application.id})).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_insurer_from_other_organization_cannot_review_application(self):
        self.verify_broker()
        self.authenticate(self.broker_user)
        application = self.create_application(self.insurer_a)
        self.client.post(
            reverse("broker-applications-submit", kwargs={"pk": application.data["id"]}), {}, format="json"
        )
        other_org = Organization.objects.create(
            name="Other Insurer", organization_type=Organization.Type.INSURER, status=Organization.Status.VERIFIED
        )
        other_insurer = Insurer.objects.create(organization=other_org, display_name="Other Insurer")
        other_user = User.objects.create_user(
            email="otherstaff@example.com",
            password="StrongPass123!",
            role=User.Role.PROVIDER_ADMIN,
        )
        Membership.objects.create(
            user=other_user, organization=other_org, role=Membership.Role.OWNER
        )
        self.authenticate(other_user)
        response = self.client.post(
            reverse("broker-applications-approve", kwargs={"pk": application.data["id"]}),
            {"notes": "Should fail", "expires_at": str(date.today() + timedelta(days=365))},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_document_upload_review_and_download_are_scoped(self):
        response = self.upload_document()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        document = BrokerDocument.objects.get(id=response.data["id"])
        self.assertEqual(document.status, BrokerDocument.Status.PENDING)

        self.authenticate(self.admin)
        review = self.client.post(
            reverse("broker-documents-review", kwargs={"pk": document.id}),
            {"verified": True, "notes": "Valid"},
            format="json",
        )
        self.assertEqual(review.status_code, status.HTTP_200_OK, review.data)
        document.refresh_from_db()
        self.assertEqual(document.status, BrokerDocument.Status.VERIFIED)

        self.authenticate(self.broker_user)
        download = self.client.get(reverse("broker-documents-download", kwargs={"pk": document.id}))
        self.assertEqual(download.status_code, status.HTTP_200_OK)
        self.assertEqual(download["Cache-Control"], "private, no-store")

    def test_expired_appointment_can_be_renewed_independently(self):
        self.verify_broker()
        self.authenticate(self.admin)
        expired = InsurerBrokerAppointment.objects.create(
            broker=self.broker,
            insurer=self.insurer_a,
            status=InsurerBrokerAppointment.Status.EXPIRED,
            effective_from=date.today() - timedelta(days=400),
            expires_at=date.today() - timedelta(days=35),
        )
        InsurerBrokerAppointment.objects.create(
            broker=self.broker, insurer=self.insurer_b, effective_from=date.today()
        )
        renewal = self.client.post(
            reverse("broker-appointments-renew", kwargs={"pk": expired.id}),
            {"expires_at": str(date.today() + timedelta(days=365)), "notes": "Annual renewal"},
            format="json",
        )
        self.assertEqual(renewal.status_code, status.HTTP_201_CREATED, renewal.data)
        expired.refresh_from_db()
        self.assertEqual(expired.status, InsurerBrokerAppointment.Status.RENEWED)
        self.assertEqual(InsurerBrokerAppointment.objects.filter(status="active").count(), 2)
