from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.analytics.models import MarketplaceEvent
from apps.common.tests_utils import add_member, auth_client, make_insurer, make_org, make_product, make_user
from apps.insurance.models import (
    InsuranceCategory,
    InsurerApplication,
    InsurerDocument,
    Product,
    ProductDeal,
)
from apps.organizations.models import Membership


class DealGovernanceTests(TestCase):
    def setUp(self):
        self.provider = make_user("dealgovprovider@example.com", role=User.Role.PROVIDER_ADMIN)
        self.admin = make_user("dealgovadmin@example.com", role=User.Role.ADMIN)
        self.org = make_org("Deal Governance Insurer")
        add_member(self.provider, self.org, Membership.Role.OWNER)
        self.insurer = make_insurer(self.org, "Deal Governance Insurer")
        self.provider_client = auth_client(self.provider)
        self.admin_client = auth_client(self.admin)
        self.now = timezone.now()

    def _product(self, code):
        product = make_product(self.insurer, code=code)
        product.status = Product.Status.PUBLISHED
        product.is_active = True
        product.published_at = self.now
        product.save()
        return product

    def _deal(self, product, title="Launch offer"):
        return ProductDeal.objects.create(
            insurer=self.insurer,
            product=product,
            title=title,
            description="Ten percent off the first premium.",
            discount_type=ProductDeal.DiscountType.PERCENTAGE,
            discount_value="10.00",
            starts_at=self.now - timedelta(hours=1),
            ends_at=self.now + timedelta(days=7),
            status=ProductDeal.Status.DRAFT,
        )

    def test_deal_lifecycle_records_history_and_controls_public_visibility(self):
        deal = self._deal(self._product("GOV-DEAL-1"))

        submit = self.provider_client.post(f"/api/v1/product-deals/{deal.id}/submit/")
        self.assertEqual(submit.status_code, 200, submit.content)
        start_review = self.admin_client.post(f"/api/v1/product-deals/{deal.id}/start_review/")
        self.assertEqual(start_review.status_code, 200, start_review.content)
        request_info = self.admin_client.post(
            f"/api/v1/product-deals/{deal.id}/request_information/",
            {"reason": "Confirm the promotional period."},
            content_type="application/json",
        )
        self.assertEqual(request_info.status_code, 200, request_info.content)
        self.assertEqual(request_info.json()["status"], ProductDeal.Status.INFORMATION_REQUIRED)

        resubmit = self.provider_client.post(f"/api/v1/product-deals/{deal.id}/submit/")
        self.assertEqual(resubmit.status_code, 200, resubmit.content)
        approve = self.admin_client.post(f"/api/v1/product-deals/{deal.id}/approve/")
        self.assertEqual(approve.status_code, 200, approve.content)
        publish = self.admin_client.post(f"/api/v1/product-deals/{deal.id}/publish/")
        self.assertEqual(publish.status_code, 200, publish.content)

        history = self.admin_client.get(f"/api/v1/product-deals/{deal.id}/history/")
        self.assertEqual(history.status_code, 200, history.content)
        self.assertIn(ProductDeal.Status.INFORMATION_REQUIRED, [row["to_status"] for row in history.json()])
        self.assertIn(ProductDeal.Status.PUBLISHED, [row["to_status"] for row in history.json()])
        self.assertEqual(deal.status_history.count(), 6)

        public = APIClient().get("/api/v1/public/deals/")
        self.assertEqual(public.status_code, 200, public.content)
        self.assertIn(str(deal.id), [row["id"] for row in public.json()])

        expire = self.admin_client.post(
            f"/api/v1/product-deals/{deal.id}/expire/",
            {"reason": "Promotion replaced by a newer offer."},
            content_type="application/json",
        )
        self.assertEqual(expire.status_code, 200, expire.content)
        self.assertEqual(expire.json()["status"], ProductDeal.Status.EXPIRED)
        public = APIClient().get("/api/v1/public/deals/")
        self.assertNotIn(str(deal.id), [row["id"] for row in public.json()])

    def test_editing_published_deal_forces_reapproval(self):
        deal = self._deal(self._product("GOV-DEAL-2"))
        self.admin_client.post(f"/api/v1/product-deals/{deal.id}/submit/")
        self.admin_client.post(f"/api/v1/product-deals/{deal.id}/approve/")
        self.admin_client.post(f"/api/v1/product-deals/{deal.id}/publish/")

        response = self.provider_client.patch(
            f"/api/v1/product-deals/{deal.id}/",
            {"title": "Revised launch offer"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], ProductDeal.Status.UNDER_REVIEW)
        self.assertFalse(response.json()["published_at"])
        self.assertEqual(
            deal.status_history.order_by("-created_at").first().to_status,
            ProductDeal.Status.UNDER_REVIEW,
        )

    def test_deal_cannot_be_submitted_with_unpublished_product(self):
        product = make_product(self.insurer, code="GOV-DEAL-3")
        product.status = Product.Status.DRAFT
        product.is_active = False
        product.save(update_fields=["status", "is_active"])
        deal = self._deal(product)

        response = self.provider_client.post(f"/api/v1/product-deals/{deal.id}/submit/")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("published", response.content.decode().lower())


class ProductGovernanceTests(TestCase):
    def setUp(self):
        self.admin = make_user("prodgovadmin@example.com", role=User.Role.ADMIN)
        self.provider = make_user("prodgovprovider@example.com", role=User.Role.PROVIDER_ADMIN)
        self.org = make_org("Product Governance Insurer")
        add_member(self.provider, self.org, Membership.Role.OWNER)
        self.insurer = make_insurer(self.org, "Product Governance Insurer")
        self.admin_client = auth_client(self.admin)
        self.provider_client = auth_client(self.provider)

    def test_product_request_information_and_expire(self):
        product = make_product(self.insurer, code="GOV-PROD-1")
        product.status = Product.Status.SUBMITTED
        product.is_active = False
        product.save()

        request_info = self.admin_client.post(
            f"/api/v1/products/{product.id}/request_information/",
            {"reason": "Provide the current licence expiry date."},
            content_type="application/json",
        )
        self.assertEqual(request_info.status_code, 200, request_info.content)
        self.assertEqual(request_info.json()["status"], Product.Status.INFORMATION_REQUIRED)

        product.status = Product.Status.APPROVED
        product.save(update_fields=["status"])
        expire = self.admin_client.post(
            f"/api/v1/products/{product.id}/expire/",
            {"reason": " insurer authorisation lapsed."},
            content_type="application/json",
        )
        self.assertEqual(expire.status_code, 200, expire.content)
        self.assertEqual(expire.json()["status"], Product.Status.EXPIRED)
        self.assertEqual(self.provider_client.get(f"/api/v1/public/products/{product.id}/").status_code, 404)

    def test_customer_cannot_request_product_information(self):
        product = make_product(self.insurer, code="GOV-PROD-2")
        product.status = Product.Status.SUBMITTED
        product.save(update_fields=["status"])
        customer_client = auth_client(make_user("prodgovcustomer@example.com"))

        response = customer_client.post(f"/api/v1/products/{product.id}/request_information/")
        self.assertEqual(response.status_code, 403)


class DocumentGovernanceTests(TestCase):
    def setUp(self):
        self.provider = make_user("docgovprovider@example.com", role=User.Role.PROVIDER_ADMIN)
        self.admin = make_user("docgovadmin@example.com", role=User.Role.ADMIN)
        self.org = make_org("Document Governance Insurer", status="pending")
        add_member(self.provider, self.org, Membership.Role.OWNER)
        self.motor = InsuranceCategory.objects.get(slug="motor")
        self.provider_client = auth_client(self.provider)
        self.admin_client = auth_client(self.admin)
        create = self.provider_client.post(
            "/api/v1/insurer-applications/",
            {
                "company_name": "Document Governance Insurer",
                "registration_number": "REG-DOC-GOV",
                "regulator_name": "Insurance Regulatory Authority",
                "regulator_jurisdiction": "Kenya",
                "regulator_reference": "IRA-DOC-GOV",
                "license_number": "LIC-DOC-GOV",
                "license_issue_date": "2025-01-01",
                "license_expiry_date": (timezone.now().date() + timedelta(days=365)).isoformat(),
                "representative_name": "Jane Director",
                "representative_email": "jane@docgov.example.com",
                "interested_categories": [str(self.motor.id)],
            },
            content_type="application/json",
        )
        self.assertEqual(create.status_code, 201, create.content)
        self.application = InsurerApplication.objects.get(pk=create.json()["id"])

    def _upload(self, document_type="ira_license", replaces=None):
        payload = {
            "document_type": document_type,
            "file": SimpleUploadedFile(
                f"{document_type}.pdf", b"%PDF-1.4 test evidence", content_type="application/pdf"
            ),
        }
        if replaces:
            payload["replaces"] = str(replaces)
        return self.provider_client.post(
            f"/api/v1/insurer-applications/{self.application.id}/documents/",
            payload,
            format="multipart",
        )

    def test_replacement_upload_retains_history(self):
        uploaded = self._upload()
        self.assertEqual(uploaded.status_code, 201, uploaded.content)
        original = InsurerDocument.objects.get(pk=uploaded.json()["id"])

        review = self.admin_client.post(
            f"/api/v1/insurer-applications/{self.application.id}/documents/{original.id}/review/",
            {"action": "request_replacement", "notes": "The licence image is unreadable."},
            content_type="application/json",
        )
        self.assertEqual(review.status_code, 200, review.content)
        original.refresh_from_db()
        self.assertEqual(original.status, InsurerDocument.Status.REPLACEMENT_REQUIRED)

        replacement = self._upload(replaces=original.id)
        self.assertEqual(replacement.status_code, 201, replacement.content)
        original.refresh_from_db()
        replacement_doc = InsurerDocument.objects.get(pk=replacement.json()["id"])
        self.assertEqual(original.status, InsurerDocument.Status.REPLACED)
        self.assertEqual(replacement_doc.replaces_id, original.id)
        self.assertIn("replaced", list(original.history.values_list("action", flat=True)))
        self.assertIn("uploaded", list(replacement_doc.history.values_list("action", flat=True)))

        history = self.admin_client.get(
            f"/api/v1/insurer-applications/{self.application.id}/documents/{original.id}/history/"
        )
        self.assertEqual(history.status_code, 200, history.content)
        self.assertEqual(history.json()[0]["actor_email"], self.provider.email)

    def test_replaced_document_cannot_be_reviewed_again(self):
        uploaded = self._upload()
        original = InsurerDocument.objects.get(pk=uploaded.json()["id"])
        original.status = InsurerDocument.Status.REPLACED
        original.save(update_fields=["status"])

        response = self.admin_client.post(
            f"/api/v1/insurer-applications/{self.application.id}/documents/{original.id}/review/",
            {"action": "verify"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400, response.content)

    def test_new_document_blocked_after_approval(self):
        self.application.status = InsurerApplication.Status.APPROVED
        self.application.save(update_fields=["status"])

        response = self._upload()
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("replace", response.content.decode().lower())


class MarketplaceAnalyticsTests(TestCase):
    def setUp(self):
        self.admin = make_user("analyticsadmin@example.com", role=User.Role.ADMIN)
        self.provider = make_user("analyticsprovider@example.com", role=User.Role.PROVIDER_ADMIN)
        self.other_provider = make_user("analyticsother@example.com", role=User.Role.PROVIDER_ADMIN)
        self.customer = make_user("analyticscustomer@example.com")
        self.org = make_org("Analytics Insurer")
        self.other_org = make_org("Other Analytics Insurer")
        add_member(self.provider, self.org, Membership.Role.OWNER)
        add_member(self.other_provider, self.other_org, Membership.Role.OWNER)
        self.insurer = make_insurer(self.org, "Analytics Insurer")
        make_insurer(self.other_org, "Other Analytics Insurer")
        self.product = make_product(self.insurer, code="ANALYTICS-1")
        self.admin_client = auth_client(self.admin)
        self.provider_client = auth_client(self.provider)
        self.other_client = auth_client(self.other_provider)
        self.customer_client = auth_client(self.customer)

    def test_public_product_view_records_privacy_safe_event_and_scopes_api(self):
        first = APIClient().get(f"/api/v1/public/products/{self.product.id}/")
        self.assertEqual(first.status_code, 200, first.content)
        second = APIClient().get(f"/api/v1/public/products/{self.product.id}/")
        self.assertEqual(second.status_code, 200, second.content)

        events = MarketplaceEvent.objects.filter(event_type=MarketplaceEvent.EventType.PRODUCT_VIEW)
        self.assertEqual(events.count(), 1)
        event = events.first()
        self.assertEqual(event.product_id, self.product.id)
        self.assertEqual(event.insurer_id, self.insurer.id)
        self.assertTrue(event.subject_hash)
        self.assertNotIn("127.0.0.1", str(event.metadata))

        admin_list = self.admin_client.get("/api/v1/analytics/marketplace-events/")
        self.assertEqual(admin_list.status_code, 200, admin_list.content)
        self.assertIn(str(event.id), [row["id"] for row in admin_list.json()])

        provider_list = self.provider_client.get("/api/v1/analytics/marketplace-events/")
        self.assertEqual(provider_list.status_code, 200, provider_list.content)
        self.assertIn(str(event.id), [row["id"] for row in provider_list.json()])

        other_list = self.other_client.get("/api/v1/analytics/marketplace-events/")
        self.assertEqual(other_list.status_code, 200, other_list.content)
        self.assertNotIn(str(event.id), [row["id"] for row in other_list.json()])

        summary = self.provider_client.get("/api/v1/analytics/marketplace-events/summary/")
        self.assertEqual(summary.status_code, 200, summary.content)
        self.assertEqual(summary.json()["total"], 1)
        self.assertEqual(self.customer_client.get("/api/v1/analytics/marketplace-events/").status_code, 403)
