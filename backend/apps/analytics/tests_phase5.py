from decimal import Decimal
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.analytics.models import MarketplaceEvent
from apps.claims.models import Claim
from apps.common.tests_utils import (
    add_member,
    auth_client,
    create_policy,
    create_submitted_application,
    make_insurer,
    make_org,
    make_product,
    make_user,
)
from apps.insurer_crm.models import ApplicationAssignment
from apps.organizations.models import Membership
from apps.payments.models import Payment


class Phase5AnalyticsTests(TestCase):
    def setUp(self):
        today = timezone.now().date()
        self.start = (today - timedelta(days=365)).isoformat()
        self.end = (today + timedelta(days=1)).isoformat()
        self.admin = make_user("phase5-admin@example.com", role=User.Role.ADMIN)
        self.customer = make_user("phase5-customer@example.com")
        self.provider = make_user("phase5-provider@example.com", role=User.Role.PROVIDER_ADMIN)
        self.staff = make_user("phase5-staff@example.com", role=User.Role.PROVIDER_STAFF)
        self.other_staff = make_user("phase5-other-staff@example.com", role=User.Role.PROVIDER_STAFF)
        self.org = make_org("Phase Five Insurer")
        add_member(self.provider, self.org, Membership.Role.OWNER)
        add_member(self.staff, self.org, Membership.Role.STAFF)
        add_member(self.other_staff, self.org, Membership.Role.STAFF)
        self.insurer = make_insurer(self.org, "Phase Five Insurer")
        self.product = make_product(self.insurer, code="PHASE5-COMP")
        self.policy = create_policy(self.customer, self.insurer, self.product)
        ApplicationAssignment.objects.create(
            application=self.policy.application,
            insurer=self.insurer,
            assigned_to=self.staff,
            assigned_by=self.provider,
        )
        self.other_application = create_submitted_application(
            self.customer, self.insurer, self.product, vehicle=self.policy.vehicle
        )
        ApplicationAssignment.objects.create(
            application=self.other_application,
            insurer=self.insurer,
            assigned_to=self.other_staff,
            assigned_by=self.provider,
        )
        MarketplaceEvent.objects.create(
            event_type=MarketplaceEvent.EventType.PRODUCT_VIEW,
            product=self.product,
            insurer=self.insurer,
            dedupe_key="phase5-product-view",
        )
        Payment.objects.create(
            reference="PHASE5-PAY-001",
            user=self.customer,
            purpose=Payment.Purpose.PREMIUM,
            policy=self.policy,
            amount=Decimal("12000.00"),
            method=Payment.Method.MPESA,
            status=Payment.Status.SUCCEEDED,
            verified_at=timezone.now(),
        )
        Claim.objects.create(
            claim_number="CLM-PHASE5-001",
            policy=self.policy,
            customer=self.customer,
            claim_type=Claim.Type.ACCIDENT,
            incident_date=today,
            location="Nairobi",
            description="Phase 5 claim analytics test.",
            amount_claimed=Decimal("100000.00"),
        )
        self.other_org = make_org("Phase Five Other Insurer")
        self.other_insurer = make_insurer(self.other_org, "Phase Five Other Insurer")

    def _query(self, path):
        return f"{path}?start={self.start}&end={self.end}"

    def test_all_dashboards_are_available_to_platform_admin(self):
        client = auth_client(self.admin)
        for dashboard_type in ["executive", "finance", "claims", "product", "broker", "employee", "platform"]:
            with self.subTest(dashboard_type=dashboard_type):
                response = client.get(self._query(f"/api/v1/analytics/v2/dashboards/{dashboard_type}/"))
                self.assertEqual(response.status_code, 200, response.content)
                data = response.json()
                self.assertIn("kpis", data)
                self.assertIn("charts", data)
                self.assertIn("tables", data)

    def test_provider_dashboard_is_scoped_to_own_insurer(self):
        client = auth_client(self.provider)
        response = client.get(self._query("/api/v1/analytics/v2/dashboards/executive/"))
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual([str(self.insurer.id)], data["meta"]["insurer_ids"])
        self.assertGreaterEqual(
            next(item["value"] for item in data["kpis"] if item["key"] == "applications_total"), 1
        )

    def test_provider_cannot_select_another_insurer(self):
        client = auth_client(self.provider)
        response = client.get(
            self._query("/api/v1/analytics/v2/dashboards/executive/")
            + f"&insurer={self.other_insurer.id}"
        )
        self.assertEqual(response.status_code, 403)

    def test_customer_cannot_access_management_analytics(self):
        client = auth_client(self.customer)
        self.assertEqual(client.get(self._query("/api/v1/analytics/v2/dashboards/executive/")).status_code, 403)
        self.assertEqual(client.get(self._query("/api/v1/analytics/v2/reports/applications/")).status_code, 403)

    def test_product_and_claims_and_finance_metrics_use_real_data(self):
        client = auth_client(self.provider)
        product = client.get(self._query("/api/v1/analytics/v2/dashboards/product/")).json()
        claims = client.get(self._query("/api/v1/analytics/v2/dashboards/claims/")).json()
        finance = client.get(self._query("/api/v1/analytics/v2/dashboards/finance/")).json()
        self.assertGreaterEqual(next(item["value"] for item in product["kpis"] if item["key"] == "product_views"), 1)
        self.assertGreaterEqual(next(item["value"] for item in claims["kpis"] if item["key"] == "claims_total"), 1)
        self.assertGreaterEqual(
            Decimal(next(item["value"] for item in finance["kpis"] if item["key"] == "payments_verified")),
            Decimal("1"),
        )

    def test_employee_scope_only_shows_own_activity_to_individual_contributor(self):
        client = auth_client(self.staff)
        response = client.get(self._query("/api/v1/analytics/v2/dashboards/employee/"))
        self.assertEqual(response.status_code, 200, response.content)
        rows = next(table["rows"] for table in response.json()["tables"] if table["key"] == "employee_rows")
        self.assertEqual({row["email"] for row in rows}, {self.staff.email})

    def test_reports_and_exports(self):
        client = auth_client(self.provider)
        listing = client.get("/api/v1/analytics/v2/reports/")
        self.assertEqual(listing.status_code, 200)
        self.assertIn("applications", [item["report_type"] for item in listing.json()])
        report = client.get(self._query("/api/v1/analytics/v2/reports/applications/"))
        self.assertEqual(report.status_code, 200, report.content)
        self.assertTrue(report.json()["rows"])
        for export_format, prefix in [("csv", b"status"), ("xlsx", b"PK"), ("pdf", b"%PDF")]:
            with self.subTest(export_format=export_format):
                response = client.get(
                    self._query(f"/api/v1/analytics/v2/reports/applications/export/?export_format={export_format}")
                )
                self.assertEqual(response.status_code, 200, response.content)
                self.assertTrue(response.content.startswith(prefix))
