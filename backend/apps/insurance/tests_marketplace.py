from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.common.tests_utils import add_member, auth_client, make_insurer, make_org, make_product, make_user
from apps.insurance.models import (
    InsuranceCategory,
    InsurerApplication,
    InsurerCategoryAuthorisation,
    Product,
)
from apps.organizations.models import Membership, Organization


class PublicMarketplaceTests(TestCase):
    def setUp(self):
        self.provider = make_user("publicprovider@example.com", role=User.Role.PROVIDER_ADMIN)
        self.org = make_org("Public Insurer")
        add_member(self.provider, self.org, Membership.Role.OWNER)
        self.insurer = make_insurer(self.org, "Public Insurer")
        self.product = make_product(self.insurer, code="PUB-1")
        self.client = auth_client(self.provider)

    def test_only_published_products_with_authorisation_are_public(self):
        response = self.client.get("/api/v1/public/products/")

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(response.json()["results"][0]["id"], str(self.product.id))

        draft = make_product(self.insurer, code="DRAFT-1")
        draft.status = Product.Status.DRAFT
        draft.save(update_fields=["status"])

        self.assertEqual(self.client.get("/api/v1/public/products/").json()["count"], 1)
        self.assertEqual(self.client.get(f"/api/v1/public/products/{draft.id}/").status_code, 404)

    def test_public_marketplace_summary_and_category_detail(self):
        summary = self.client.get("/api/v1/public/marketplace/summary/")
        self.assertEqual(summary.status_code, 200, summary.content)
        data = summary.json()
        self.assertEqual(data["stats"]["published_products"], 1)
        self.assertEqual(data["stats"]["verified_insurers"], 1)
        self.assertEqual(len(data["categories"]), 10)

        category = self.client.get("/api/v1/public/categories/motor/")
        self.assertEqual(category.status_code, 200, category.content)
        self.assertEqual(len(category.json()["products"]), 1)
        self.assertEqual(category.json()["insurers"][0]["display_name"], "Public Insurer")

    def test_public_insurer_detail_includes_products(self):
        response = self.client.get(
            f"/api/v1/public/insurers/{self.org.slug}/"
        )

        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual(data["display_name"], "Public Insurer")
        self.assertEqual([product["id"] for product in data["products"]], [str(self.product.id)])

    def test_draft_product_cannot_be_created_through_public_endpoint(self):
        response = self.client.post(
            "/api/v1/public/products/",
            {"name": "Nope", "code": "NOPE"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 405)


class ProductLifecycleTests(TestCase):
    def setUp(self):
        self.admin = make_user("moderator@example.com", role=User.Role.ADMIN)
        self.provider = make_user("lifecycleprovider@example.com", role=User.Role.PROVIDER_ADMIN)
        self.org = make_org("Lifecycle Insurer")
        add_member(self.provider, self.org, Membership.Role.OWNER)
        self.insurer = make_insurer(self.org, "Lifecycle Insurer")
        self.motor = InsuranceCategory.objects.get(slug="motor")
        InsurerCategoryAuthorisation.objects.create(
            insurer=self.insurer,
            category=self.motor,
            status=InsurerCategoryAuthorisation.Status.APPROVED,
        )
        application = InsurerApplication.objects.create(
            organization=self.org,
            status=InsurerApplication.Status.APPROVED,
            company_name=self.org.name,
            registration_number=self.org.registration_number,
            regulator_reference="IRA-TEST-1",
            license_number="LIC-TEST-1",
            license_expiry_date=timezone.now().date() + timedelta(days=365),
            representative_name="Test Representative",
            representative_email="representative@example.com",
            approved_at=timezone.now(),
        )
        application.interested_categories.set([self.motor])
        self.provider_client = auth_client(self.provider)
        self.admin_client = auth_client(self.admin)

    def test_provider_product_requires_review_and_publication(self):
        create = self.provider_client.post(
            "/api/v1/products/",
            {
                "name": "Review Me",
                "code": "REVIEW-1",
                "category": "comprehensive",
                "description": "A product that must pass review.",
                "base_premium_rate": "5.0000",
                "minimum_premium": "5000.00",
                "excess_amount": "10000.00",
            },
            content_type="application/json",
        )
        self.assertEqual(create.status_code, 201, create.content)
        product_id = create.json()["id"]
        self.assertEqual(create.json()["status"], Product.Status.DRAFT)
        self.assertFalse(create.json()["is_active"])

        submit = self.provider_client.post(f"/api/v1/products/{product_id}/submit/")
        self.assertEqual(submit.status_code, 200, submit.content)
        self.assertEqual(submit.json()["status"], Product.Status.SUBMITTED)
        self.assertEqual(self.provider_client.get(f"/api/v1/public/products/{product_id}/").status_code, 404)

        self.assertEqual(self.admin_client.post(f"/api/v1/products/{product_id}/start_review/").status_code, 200)
        approve = self.admin_client.post(f"/api/v1/products/{product_id}/approve/", {"reason": "Verified"}, content_type="application/json")
        self.assertEqual(approve.status_code, 200, approve.content)
        self.assertEqual(approve.json()["status"], Product.Status.APPROVED)

        publish = self.admin_client.post(f"/api/v1/products/{product_id}/publish/")
        self.assertEqual(publish.status_code, 200, publish.content)
        self.assertEqual(publish.json()["status"], Product.Status.PUBLISHED)
        self.assertEqual(self.provider_client.get(f"/api/v1/public/products/{product_id}/").status_code, 200)

    def test_editing_published_product_forces_reapproval(self):
        product = make_product(self.insurer, code="EDIT-1")
        product.status = Product.Status.PUBLISHED
        product.is_active = True
        product.published_at = timezone.now()
        product.save()

        response = self.provider_client.patch(
            f"/api/v1/products/{product.id}/",
            {"description": "Material change"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], Product.Status.UNDER_REVIEW)
        self.assertFalse(response.json()["is_active"])
        product.refresh_from_db()
        self.assertEqual(product.description, "Material change")
        self.assertGreaterEqual(product.versions.count(), 1)

    def test_deal_lifecycle_and_public_visibility(self):
        product = make_product(self.insurer, code="DEAL-1")
        product.status = Product.Status.PUBLISHED
        product.is_active = True
        product.published_at = timezone.now()
        product.save()
        now = timezone.now()
        create = self.provider_client.post(
            "/api/v1/product-deals/",
            {
                "product": str(product.id),
                "title": "Launch offer",
                "description": "Ten percent off the first premium.",
                "discount_type": "percentage",
                "discount_value": "10.00",
                "starts_at": (now - timedelta(hours=1)).isoformat(),
                "ends_at": (now + timedelta(days=7)).isoformat(),
            },
            content_type="application/json",
        )
        self.assertEqual(create.status_code, 201, create.content)
        deal_id = create.json()["id"]
        self.assertEqual(create.json()["status"], "draft")
        self.assertEqual(len(self.admin_client.get("/api/v1/public/deals/").json()), 0)

        submit = self.provider_client.post(f"/api/v1/product-deals/{deal_id}/submit/")
        self.assertEqual(submit.status_code, 200, submit.content)
        approve = self.admin_client.post(f"/api/v1/product-deals/{deal_id}/approve/")
        self.assertEqual(approve.status_code, 200, approve.content)
        publish = self.admin_client.post(f"/api/v1/product-deals/{deal_id}/publish/")
        self.assertEqual(publish.status_code, 200, publish.content)

        public = self.provider_client.get("/api/v1/public/deals/")
        self.assertEqual(public.status_code, 200, public.content)
        self.assertEqual(len(public.json()), 1)

    def test_customer_cannot_publish_product(self):
        product = make_product(self.insurer, code="CUST-1")
        product.status = Product.Status.APPROVED
        product.save(update_fields=["status"])
        customer = make_user("notamoderator@example.com")
        response = auth_client(customer).post(f"/api/v1/products/{product.id}/publish/")
        self.assertEqual(response.status_code, 403)


class InsurerOnboardingTests(TestCase):
    def setUp(self):
        self.provider = make_user("onboarding@example.com", role=User.Role.PROVIDER_ADMIN)
        self.org = make_org("New Insurer", status=Organization.Status.PENDING)
        add_member(self.provider, self.org, Membership.Role.OWNER)
        self.admin = make_user("verifier@example.com", role=User.Role.ADMIN)
        self.provider_client = auth_client(self.provider)
        self.admin_client = auth_client(self.admin)

    def _application_payload(self):
        return {
            "company_name": "New Insurer",
            "registration_number": "REG-NEW-1",
            "regulator_name": "Insurance Regulatory Authority",
            "regulator_jurisdiction": "Kenya",
            "regulator_reference": "IRA-REF-1",
            "license_number": "LIC-NEW-1",
            "license_issue_date": "2025-01-01",
            "license_expiry_date": (timezone.now().date() + timedelta(days=365)).isoformat(),
            "representative_name": "Jane Director",
            "representative_email": "jane@newinsurer.co.ke",
            "interested_categories": [str(InsuranceCategory.objects.get(slug="motor").id)],
        }

    def _upload_required_documents(self, application_id):
        for document_type in ["certificate_of_incorporation", "ira_license", "representative_id"]:
            upload = self.provider_client.post(
                f"/api/v1/insurer-applications/{application_id}/documents/",
                {
                    "document_type": document_type,
                    "file": SimpleUploadedFile(f"{document_type}.pdf", b"%PDF-1.4 test evidence", content_type="application/pdf"),
                },
                format="multipart",
            )
            self.assertEqual(upload.status_code, 201, upload.content)
            review = self.admin_client.post(
                f"/api/v1/insurer-applications/{application_id}/documents/{upload.json()['id']}/review/",
                {"action": "verify"},
                content_type="application/json",
            )
            self.assertEqual(review.status_code, 200, review.content)

    def test_provider_submits_and_admin_approves_insurer(self):
        create = self.provider_client.post(
            "/api/v1/insurer-applications/",
            self._application_payload(),
            content_type="application/json",
        )
        self.assertEqual(create.status_code, 201, create.content)
        app_id = create.json()["id"]

        self._upload_required_documents(app_id)
        submit = self.provider_client.post(f"/api/v1/insurer-applications/{app_id}/submit/")
        self.assertEqual(submit.status_code, 200, submit.content)
        self.assertEqual(submit.json()["status"], InsurerApplication.Status.SUBMITTED)

        review = self.admin_client.post(
            f"/api/v1/insurer-applications/{app_id}/verification/",
            {"action": "start_review"},
            content_type="application/json",
        )
        self.assertEqual(review.status_code, 200, review.content)

        approve = self.admin_client.post(
            f"/api/v1/insurer-applications/{app_id}/verification/",
            {"action": "approve", "reason": "Documents verified."},
            content_type="application/json",
        )
        self.assertEqual(approve.status_code, 200, approve.content)
        self.assertEqual(approve.json()["status"], InsurerApplication.Status.APPROVED)
        self.org.refresh_from_db()
        self.assertEqual(self.org.status, Organization.Status.VERIFIED)
        self.assertTrue(self.org.insurer_profile.is_marketplace_visible)
        auth = self.org.insurer_profile.category_authorisations.get(category__slug="motor")
        self.assertEqual(auth.status, InsurerCategoryAuthorisation.Status.APPROVED)

    def test_approval_is_blocked_until_documents_are_verified(self):
        create = self.provider_client.post(
            "/api/v1/insurer-applications/",
            self._application_payload(),
            content_type="application/json",
        )
        app_id = create.json()["id"]
        upload = self.provider_client.post(
            f"/api/v1/insurer-applications/{app_id}/documents/",
            {
                "document_type": "certificate_of_incorporation",
                "file": SimpleUploadedFile("incorporation.pdf", b"%PDF-1.4 evidence", content_type="application/pdf"),
            },
            format="multipart",
        )
        self.assertEqual(upload.status_code, 201, upload.content)
        self.provider_client.post(f"/api/v1/insurer-applications/{app_id}/submit/")

        response = self.admin_client.post(
            f"/api/v1/insurer-applications/{app_id}/verification/",
            {"action": "approve", "reason": "Try without full evidence"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400, response.content)

    def test_other_provider_cannot_view_application(self):
        self.provider_client.post("/api/v1/insurer-applications/", self._application_payload(), content_type="application/json")
        other = make_user("otherprovider@example.com", role=User.Role.PROVIDER_ADMIN)
        other_org = make_org("Other Insurer", status=Organization.Status.PENDING)
        add_member(other, other_org, Membership.Role.OWNER)

        response = auth_client(other).get("/api/v1/insurer-applications/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 0)
