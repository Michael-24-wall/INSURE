from django.test import RequestFactory
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.analytics.models import MarketplaceEvent
from apps.analytics.services import record_marketplace_event
from apps.common.tests_utils import make_user


class ContentEventAnalyticsTests(APITestCase):
    def setUp(self):
        self.admin = make_user("events-admin@example.com", role=User.Role.ADMIN)
        self.customer = make_user("events-customer@example.com")
        self.factory = RequestFactory()

    def test_generic_target_fields_recorded_and_deduplicated(self):
        request = self.factory.get("/api/v1/public/broker-content/content/sample/")
        request.user = self.customer
        request.session = None
        first = record_marketplace_event(
            "content_view",
            request=request,
            user=self.customer,
            target_type="broker_content",
            target_id="11111111-1111-1111-1111-111111111111",
            publisher_type="broker",
            publisher_id="22222222-2222-2222-2222-222222222222",
            metadata={"email": "private@example.com", "content_slug": "sample"},
        )
        second = record_marketplace_event(
            "content_view",
            request=request,
            user=self.customer,
            target_type="broker_content",
            target_id="11111111-1111-1111-1111-111111111111",
            publisher_type="broker",
            publisher_id="22222222-2222-2222-2222-222222222222",
            metadata={"email": "private@example.com", "content_slug": "sample"},
        )
        self.assertIsNotNone(first)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(MarketplaceEvent.objects.count(), 1)
        self.assertEqual(first.event_type, MarketplaceEvent.EventType.CONTENT_VIEW)
        self.assertEqual(first.target_type, "broker_content")
        self.assertEqual(first.target_id, "11111111-1111-1111-1111-111111111111")
        self.assertEqual(first.publisher_type, "broker")
        self.assertEqual(first.publisher_id, "22222222-2222-2222-2222-222222222222")
        self.assertNotIn("email", first.metadata)

    def test_customer_denied_management_analytics_but_admin_can_filter_content_events(self):
        record_marketplace_event(
            "content_report",
            user=self.customer,
            target_type="broker_content",
            target_id="33333333-3333-3333-3333-333333333333",
            publisher_type="broker",
            publisher_id="44444444-4444-4444-4444-444444444444",
        )
        customer_client = APIClient()
        customer_client.force_authenticate(user=self.customer)
        self.assertEqual(customer_client.get("/api/v1/analytics/marketplace-events/").status_code, 403)
        self.assertEqual(customer_client.get("/api/v1/analytics/marketplace-events/summary/").status_code, 403)
        self.assertEqual(customer_client.get("/api/v1/admin/dashboard/").status_code, 403)

        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin)
        response = admin_client.get("/api/v1/analytics/marketplace-events/?event_type=content_report")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)
        self.assertEqual(response.json()[0]["target_type"], "broker_content")
        self.assertEqual(response.json()[0]["target_id"], "33333333-3333-3333-3333-333333333333")

    def test_existing_event_types_remain_available(self):
        record_marketplace_event(
            "product_view",
            user=self.customer,
            dedupe_key="analytics-existing-product-view",
            metadata={"line_slug": "motor"},
        )
        self.assertTrue(
            MarketplaceEvent.objects.filter(
                event_type=MarketplaceEvent.EventType.PRODUCT_VIEW,
                dedupe_key="analytics-existing-product-view",
            ).exists()
        )
