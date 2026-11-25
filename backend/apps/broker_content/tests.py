import uuid
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.analytics.models import MarketplaceEvent
from apps.audit.models import AuditLog
from apps.broker_network.models import BrokerProfile, InsurerBrokerAppointment
from apps.common.tests_utils import add_member, auth_client, make_insurer, make_org, make_product, make_user
from apps.insurance.models import Product, ProductDeal
from apps.organizations.models import Membership

from .models import (
    BrokerContent,
    ContentEnquiry,
    ContentReport,
    ContentTakedown,
    CustomerFollowedPublisher,
    CustomerSavedContent,
)
from .services import record_content_version


class BrokerContentTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            email="content-admin@example.com", password="StrongPass123!"
        )
        self.broker_user = make_user("content-broker@example.com", role=User.Role.BROKER)
        self.broker = BrokerProfile.objects.create(
            user=self.broker_user,
            display_name="Verified Broker",
            status=BrokerProfile.Status.VERIFIED,
            license_number="BRK-LIC-001",
            license_expiry_date=timezone.localdate() + timedelta(days=365),
            verified_at=timezone.now(),
        )
        self.other_broker_user = make_user("content-other-broker@example.com", role=User.Role.BROKER)
        self.other_broker = BrokerProfile.objects.create(
            user=self.other_broker_user,
            display_name="Other Broker",
            status=BrokerProfile.Status.VERIFIED,
            license_number="BRK-LIC-002",
            license_expiry_date=timezone.localdate() + timedelta(days=365),
        )
        self.customer = make_user("content-customer@example.com")
        self.other_customer = make_user("content-other-customer@example.com")
        self.org = make_org("Content Insurer")
        self.provider = make_user("content-provider@example.com", role=User.Role.PROVIDER_ADMIN)
        add_member(self.provider, self.org, Membership.Role.OWNER)
        self.insurer = make_insurer(self.org, "Content Insurer")
        self.product = make_product(self.insurer, code="CONTENT-COMP")
        self.product.status = Product.Status.PUBLISHED
        self.product.is_active = True
        self.product.save(update_fields=["status", "is_active"])
        self.appointment = InsurerBrokerAppointment.objects.create(
            broker=self.broker,
            insurer=self.insurer,
            status=InsurerBrokerAppointment.Status.ACTIVE,
            effective_from=timezone.localdate(),
            created_by=self.admin,
        )
        self.deal = ProductDeal.objects.create(
            insurer=self.insurer,
            product=self.product,
            title="Content deal",
            discount_type=ProductDeal.DiscountType.PERCENTAGE,
            discount_value="10.00",
            starts_at=timezone.now() - timedelta(days=1),
            ends_at=timezone.now() + timedelta(days=7),
            status=ProductDeal.Status.PUBLISHED,
        )

    def auth(self, user):
        self.client.force_authenticate(user=user)

    def payload(self, **overrides):
        data = {
            "title": "Understanding motor insurance cover",
            "summary": "A clear overview of motor cover for drivers.",
            "body": "This guide explains how motor cover works and what drivers should compare before buying.",
        }
        data.update(overrides)
        return data

    def create_db_content(self, broker=None, **overrides):
        values = {
            "broker": broker or self.broker,
            "slug": f"content-{uuid.uuid4().hex[:12]}",
            "title": "Published broker article",
            "summary": "A valid published summary for testing.",
            "body": "This body contains enough educational detail to be considered valid content.",
            "status": BrokerContent.Status.PUBLISHED,
            "is_active": True,
            "published_at": timezone.now(),
            "created_by": (broker or self.broker).user,
        }
        values.update(overrides)
        content = BrokerContent.objects.create(**values)
        record_content_version(content, actor=content.created_by, change_summary="Content created")
        return content

    def create_via_api(self, user=None, **overrides):
        self.auth(user or self.broker_user)
        return self.client.post(
            "/api/v1/broker-content/content/", self.payload(**overrides), format="json"
        )

    def test_unverified_suspended_expired_brokers_cannot_publish(self):
        for status_value, licence_expiry in (
            (BrokerProfile.Status.PENDING, timezone.localdate() + timedelta(days=30)),
            (BrokerProfile.Status.SUSPENDED, timezone.localdate() + timedelta(days=30)),
            (BrokerProfile.Status.VERIFIED, timezone.localdate() - timedelta(days=1)),
        ):
            user = make_user(f"broker-{status_value}-{licence_expiry}@example.com", role=User.Role.BROKER)
            broker = BrokerProfile.objects.create(
                user=user,
                display_name="Blocked Broker",
                status=status_value,
                license_expiry_date=licence_expiry,
            )
            response = self.create_via_api(user)
            self.assertEqual(response.status_code, 400, response.content)
            self.assertFalse(BrokerContent.objects.filter(broker=broker).exists())

    def test_no_active_appointment_blocks_insurer_linked_content(self):
        other_org = make_org("Unappointed Insurer")
        unappointed_insurer = make_insurer(other_org, "Unappointed Insurer")
        response = self.create_via_api(insurer=str(unappointed_insurer.id))
        self.assertEqual(response.status_code, 201, response.content)
        content = BrokerContent.objects.get(pk=response.json()["id"])
        self.assertEqual(content.status, BrokerContent.Status.UNDER_REVIEW)
        self.assertNotIn(str(content.pk), [str(item["id"]) for item in self.client.get(
            "/api/v1/public/broker-content/content/"
        ).json()["results"]])

        self.auth(self.admin)
        approve = self.client.post(
            f"/api/v1/admin/broker-content/content/{content.pk}/approve/", {}, format="json"
        )
        self.assertEqual(approve.status_code, 200, approve.content)
        publish = self.client.post(
            f"/api/v1/admin/broker-content/content/{content.pk}/publish/", {}, format="json"
        )
        self.assertEqual(publish.status_code, 400, publish.content)

    def test_high_risk_content_under_review_and_low_risk_publishes(self):
        high = self.create_via_api(
            title="Guaranteed motor cover",
            summary="Guaranteed 100% coverage with no exclusions.",
            body="Our cover is the best and cheapest option, fully authorised by regulators.",
        )
        self.assertEqual(high.status_code, 201, high.content)
        high_content = BrokerContent.objects.get(pk=high.json()["id"])
        self.assertEqual(high_content.status, BrokerContent.Status.UNDER_REVIEW)
        self.assertEqual(high_content.risk_level, BrokerContent.RiskLevel.HIGH)

        low = self.create_via_api()
        self.assertEqual(low.status_code, 201, low.content)
        low_content = BrokerContent.objects.get(pk=low.json()["id"])
        self.assertEqual(low_content.status, BrokerContent.Status.PUBLISHED)
        self.assertTrue(low_content.is_active)

        linked = self.create_via_api(
            title="Selected motor product guide",
            product=str(self.product.id),
            insurer=str(self.insurer.id),
        )
        self.assertEqual(linked.status_code, 201, linked.content)
        self.assertEqual(
            BrokerContent.objects.get(pk=linked.json()["id"]).status,
            BrokerContent.Status.PUBLISHED,
        )

    def test_public_hides_drafts_suspended_taken_down_expired_future(self):
        states = [
            {"status": BrokerContent.Status.DRAFT, "is_active": False},
            {"status": BrokerContent.Status.SUSPENDED, "is_active": False},
            {"status": BrokerContent.Status.TAKEN_DOWN, "is_active": False, "taken_down_at": timezone.now()},
            {"status": BrokerContent.Status.EXPIRED, "is_active": False},
            {"status": BrokerContent.Status.PUBLISHED, "is_active": True, "effective_from": timezone.localdate() + timedelta(days=3)},
            {"status": BrokerContent.Status.PUBLISHED, "is_active": True, "effective_to": timezone.localdate() - timedelta(days=1)},
        ]
        visible = self.create_db_content()
        hidden = [self.create_db_content(**values) for values in states]
        self.client.force_authenticate(user=None)
        response = self.client.get("/api/v1/public/broker-content/content/")
        self.assertEqual(response.status_code, 200)
        ids = [row["id"] for row in response.json()["results"]]
        self.assertIn(str(visible.pk), ids)
        for content in hidden:
            self.assertNotIn(str(content.pk), ids)
            detail = self.client.get(f"/api/v1/public/broker-content/content/{content.slug}/")
            self.assertEqual(detail.status_code, 404)

    def test_material_edit_returns_published_content_to_review(self):
        content = self.create_db_content()
        self.auth(self.broker_user)
        response = self.client.patch(
            f"/api/v1/broker-content/content/{content.pk}/",
            {"title": "Revised motor insurance explanation"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        content.refresh_from_db()
        self.assertEqual(content.status, BrokerContent.Status.UNDER_REVIEW)
        self.assertFalse(content.is_active)
        self.assertEqual(content.versions.count(), 2)
        self.client.force_authenticate(user=None)
        listing = self.client.get("/api/v1/public/broker-content/content/")
        self.assertNotIn(str(content.pk), [row["id"] for row in listing.json()["results"]])

    def test_cross_broker_edit_denied(self):
        content = self.create_db_content()
        self.auth(self.other_broker_user)
        response = self.client.patch(
            f"/api/v1/broker-content/content/{content.pk}/", {"title": "Hijacked title"}, format="json"
        )
        self.assertIn(response.status_code, (403, 404))
        content.refresh_from_db()
        self.assertEqual(content.title, "Published broker article")

    def test_broker_cannot_moderate_own_content(self):
        content = self.create_db_content(status=BrokerContent.Status.UNDER_REVIEW, is_active=False)
        self.auth(self.broker_user)
        response = self.client.post(
            f"/api/v1/admin/broker-content/content/{content.pk}/approve/", {}, format="json"
        )
        self.assertEqual(response.status_code, 403)

        admin_broker_user = User.objects.create_superuser(
            email="admin-broker@example.com", password="StrongPass123!"
        )
        BrokerProfile.objects.create(user=admin_broker_user, display_name="Admin Broker")
        self.auth(admin_broker_user)
        response = self.client.post(
            f"/api/v1/admin/broker-content/content/{content.pk}/approve/", {}, format="json"
        )
        self.assertEqual(response.status_code, 403, response.content)

    def test_invalid_lifecycle_transitions_rejected(self):
        content = self.create_db_content(status=BrokerContent.Status.DRAFT, is_active=False)
        self.auth(self.admin)
        response = self.client.post(
            f"/api/v1/admin/broker-content/content/{content.pk}/publish/", {}, format="json"
        )
        self.assertEqual(response.status_code, 400)

        self.auth(self.broker_user)
        first = self.client.post(f"/api/v1/broker-content/content/{content.pk}/submit/", {}, format="json")
        self.assertEqual(first.status_code, 200, first.content)
        second = self.client.post(f"/api/v1/broker-content/content/{content.pk}/submit/", {}, format="json")
        self.assertEqual(second.status_code, 400)

    def test_customer_scoping_for_saves_follows_and_enquiries(self):
        content = self.create_db_content()
        self.auth(self.customer)
        saved = self.client.post("/api/v1/broker-content/saved/", {"content": str(content.pk)}, format="json")
        self.assertEqual(saved.status_code, 201, saved.content)
        duplicate = self.client.post("/api/v1/broker-content/saved/", {"content": str(content.pk)}, format="json")
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(CustomerSavedContent.objects.filter(customer=self.customer, content=content).count(), 1)

        followed = self.client.post(
            "/api/v1/broker-content/follows/", {"broker": str(self.broker.pk)}, format="json"
        )
        self.assertEqual(followed.status_code, 201, followed.content)
        duplicate_follow = self.client.post(
            "/api/v1/broker-content/follows/", {"broker": str(self.broker.pk)}, format="json"
        )
        self.assertEqual(duplicate_follow.status_code, 200)

        enquiry = self.client.post(
            "/api/v1/broker-content/enquiries/",
            {"content": str(content.pk), "subject": "Question", "message": "Please explain excess amounts."},
            format="json",
        )
        self.assertEqual(enquiry.status_code, 201, enquiry.content)

        self.auth(self.other_customer)
        self.assertEqual(self.client.get("/api/v1/broker-content/saved/").json()["results"], [])
        self.assertEqual(self.client.get("/api/v1/broker-content/follows/").json()["results"], [])
        self.assertEqual(self.client.get("/api/v1/broker-content/enquiries/").json()["results"], [])
        self.assertEqual(
            self.client.delete(f"/api/v1/broker-content/saved/{saved.json()['id']}/").status_code,
            404,
        )
        self.assertEqual(
            self.client.delete(f"/api/v1/broker-content/follows/{followed.json()['id']}/").status_code,
            404,
        )

        hidden = self.create_db_content(status=BrokerContent.Status.DRAFT, is_active=False)
        rejected_save = self.client.post(
            "/api/v1/broker-content/saved/", {"content": str(hidden.pk)}, format="json"
        )
        self.assertEqual(rejected_save.status_code, 404)
        rejected_enquiry = self.client.post(
            "/api/v1/broker-content/enquiries/",
            {"content": str(hidden.pk), "message": "Question about hidden content."},
            format="json",
        )
        self.assertEqual(rejected_enquiry.status_code, 404)

    def test_non_customer_denied_customer_engagement(self):
        content = self.create_db_content()
        self.auth(self.broker_user)
        self.assertEqual(self.client.get("/api/v1/broker-content/saved/").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/broker-content/follows/").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/broker-content/enquiries/").status_code, 403)
        self.assertEqual(
            self.client.post("/api/v1/broker-content/saved/", {"content": str(content.pk)}, format="json").status_code,
            403,
        )

    def test_report_takedown_review_and_audit(self):
        content = self.create_db_content()
        self.auth(self.customer)
        report = self.client.post(
            "/api/v1/public/broker-content/reports/",
            {"content": str(content.pk), "reason": "prohibited_claim", "details": "Contains a claim."},
            format="json",
        )
        self.assertEqual(report.status_code, 201, report.content)
        report_obj = ContentReport.objects.get(pk=report.json()["id"])

        self.auth(self.customer)
        self.assertEqual(self.client.get("/api/v1/admin/broker-content/reports/").status_code, 403)
        self.auth(self.admin)
        listing = self.client.get("/api/v1/admin/broker-content/reports/")
        self.assertEqual(listing.status_code, 200)
        reviewed = self.client.post(
            f"/api/v1/admin/broker-content/reports/{report_obj.pk}/review/", {"notes": "Confirmed"}, format="json"
        )
        self.assertEqual(reviewed.status_code, 200, reviewed.content)
        taken_down = self.client.post(
            f"/api/v1/admin/broker-content/content/{content.pk}/take-down/",
            {"reason": "Prohibited claim confirmed", "report": str(report_obj.pk)},
            format="json",
        )
        self.assertEqual(taken_down.status_code, 200, taken_down.content)
        content.refresh_from_db()
        self.assertEqual(content.status, BrokerContent.Status.TAKEN_DOWN)
        self.assertEqual(ContentTakedown.objects.filter(content=content).count(), 1)
        self.client.force_authenticate(user=None)
        public_ids = [
            row["id"] for row in self.client.get("/api/v1/public/broker-content/content/").json()["results"]
        ]
        self.assertNotIn(str(content.pk), public_ids)

        actions = set(AuditLog.objects.values_list("action", flat=True))
        self.assertIn("broker_content.report_created", actions)
        self.assertIn("broker_content.report_review", actions)
        self.assertIn("broker_content.take_down", actions)
        self.assertIn("broker_content.takedown_created", actions)

        self.auth(self.admin)
        restored = self.client.post(
            f"/api/v1/admin/broker-content/content/{content.pk}/restore/", {}, format="json"
        )
        self.assertEqual(restored.status_code, 200, restored.content)
        self.client.force_authenticate(user=None)
        public_ids = [
            row["id"] for row in self.client.get("/api/v1/public/broker-content/content/").json()["results"]
        ]
        self.assertIn(str(content.pk), public_ids)

    def test_admin_endpoints_require_platform_admin(self):
        content = self.create_db_content()
        self.auth(self.broker_user)
        self.assertEqual(self.client.get("/api/v1/admin/broker-content/content/").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/admin/broker-content/takedowns/").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/admin/broker-content/enquiries/").status_code, 403)
        self.auth(self.admin)
        self.assertEqual(self.client.get("/api/v1/admin/broker-content/content/").status_code, 200)
        self.assertIn(str(content.pk), [row["id"] for row in self.client.get(
            "/api/v1/admin/broker-content/content/"
        ).json()["results"]])

    def test_public_publisher_context_without_internal_notes(self):
        content = self.create_db_content(internal_notes="internal moderation note", rejection_reason="secret")
        self.client.force_authenticate(user=None)
        detail = self.client.get(f"/api/v1/public/broker-content/content/{content.slug}/")
        self.assertEqual(detail.status_code, 200)
        data = detail.json()
        self.assertNotIn("internal_notes", data)
        self.assertNotIn("rejection_reason", data)
        self.assertEqual(data["publisher"]["display_name"], "Verified Broker")

        publishers = self.client.get("/api/v1/public/broker-content/publishers/")
        self.assertEqual(publishers.status_code, 200)
        self.assertEqual(publishers.json()["results"][0]["public_content_count"], 1)
        by_id = self.client.get(f"/api/v1/public/broker-content/publishers/{self.broker.pk}/")
        self.assertEqual(by_id.status_code, 200)
        self.assertEqual(len(by_id.json()["content"]), 1)
        for item in by_id.json()["content"]:
            self.assertNotIn("internal_notes", item)
        by_id_content = self.client.get(
            f"/api/v1/public/broker-content/publishers/{self.broker.pk}/content/"
        )
        self.assertEqual(by_id_content.status_code, 200)
        self.assertEqual(len(by_id_content.json()["results"]), 1)

    def test_analytics_events_from_public_engagement_and_dedupe(self):
        content = self.create_db_content()
        self.auth(self.customer)
        for _ in range(2):
            detail = self.client.get(f"/api/v1/public/broker-content/content/{content.slug}/")
            self.assertEqual(detail.status_code, 200)
        self.assertEqual(
            MarketplaceEvent.objects.filter(event_type=MarketplaceEvent.EventType.CONTENT_VIEW).count(), 1
        )

        self.client.post("/api/v1/broker-content/saved/", {"content": str(content.pk)}, format="json")
        self.client.post(
            "/api/v1/broker-content/follows/", {"broker": str(self.broker.pk)}, format="json"
        )
        self.client.post(
            "/api/v1/broker-content/enquiries/",
            {"content": str(content.pk), "message": "Please explain the excess."},
            format="json",
        )
        self.client.post(
            "/api/v1/public/broker-content/reports/",
            {"content": str(content.pk), "reason": "outdated"},
            format="json",
        )
        types = set(MarketplaceEvent.objects.values_list("event_type", flat=True))
        for event_type in (
            MarketplaceEvent.EventType.CONTENT_VIEW,
            MarketplaceEvent.EventType.CONTENT_SAVE,
            MarketplaceEvent.EventType.CONTENT_FOLLOW,
            MarketplaceEvent.EventType.CONTENT_ENQUIRY,
            MarketplaceEvent.EventType.CONTENT_REPORT,
        ):
            self.assertIn(event_type, types)
        event = MarketplaceEvent.objects.filter(event_type=MarketplaceEvent.EventType.CONTENT_SAVE).first()
        self.assertEqual(event.target_type, "broker_content")
        self.assertEqual(event.target_id, str(content.pk))
        self.assertEqual(event.publisher_type, "broker")
        self.assertEqual(event.publisher_id, str(self.broker.pk))
        self.assertFalse(MarketplaceEvent.objects.filter(event_type="conversion").exists())
