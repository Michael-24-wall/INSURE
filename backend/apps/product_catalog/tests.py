from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.common.tests_utils import add_member, auth_client, make_insurer, make_org, make_user
from apps.insurance.models import InsurerCategoryAuthorisation
from apps.organizations.models import Membership
from apps.product_catalog.models import CategoryConfiguration, CategoryProfile, InsuranceProduct
from apps.product_catalog.services import build_product_snapshot


def results(response):
    data = response.data
    return data.get("results", data) if isinstance(data, dict) else data


class CategoryRegistryTests(APITestCase):
    def test_ten_category_profiles_are_seeded_with_metadata(self):
        profiles = CategoryProfile.objects.all()
        self.assertEqual(profiles.count(), 10)
        self.assertEqual(
            set(profiles.values_list("stable_code", flat=True)),
            {
                "motor",
                "health_medical",
                "life",
                "business_commercial",
                "property_home",
                "travel",
                "marine_cargo",
                "agriculture",
                "personal_accident",
                "liability",
            },
        )
        self.assertTrue(all(profile.icon and profile.regulatory_classification for profile in profiles))

    def test_each_category_has_active_versioned_configuration_schema(self):
        profiles = CategoryProfile.objects.all()
        for profile in profiles:
            configuration = CategoryConfiguration.objects.filter(
                category_profile=profile, status=CategoryConfiguration.Status.ACTIVE, schema_version=1
            ).first()
            self.assertIsNotNone(configuration, profile.stable_code)
            self.assertIn("coverage_structure", configuration.data)
            self.assertEqual(configuration.data["coverage_structure"][1]["key"], "coverage_type")

    def test_public_category_list_includes_all_active_categories(self):
        response = self.client.get("/api/v1/catalog/public/categories/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(results(response)), 10)


class ProductLifecycleTests(APITestCase):
    def setUp(self):
        self.organization = make_org("Alpha Insurer")
        self.insurer = make_insurer(self.organization, "Alpha Insurer")
        self.provider = make_user("provider.alpha@example.com", role="provider_admin")
        add_member(self.provider, self.organization, role=Membership.Role.ADMIN)
        self.admin = make_user("moderator@example.com", role="admin")
        self.customer = make_user("customer@example.com", role="customer")
        self.provider_client = auth_client(self.provider)
        self.admin_client = auth_client(self.admin)
        self.customer_client = auth_client(self.customer)
        self.motor = CategoryProfile.objects.get(stable_code="motor")
        self.health = CategoryProfile.objects.get(stable_code="health_medical")
        self.schema = CategoryConfiguration.objects.get(
            category_profile=self.motor, schema_version=1, status=CategoryConfiguration.Status.ACTIVE
        )
        self.authorisation = InsurerCategoryAuthorisation.objects.create(
            insurer=self.insurer,
            category=self.motor.category,
            status=InsurerCategoryAuthorisation.Status.APPROVED,
            effective_from=timezone.now().date(),
        )
        self.product = self.create_product("Motor Protect", "MOTOR-001", self.motor)

    def create_product(self, name, code, category_profile):
        response = self.provider_client.post(
            "/api/v1/catalog/products/",
            {
                "insurer": str(self.insurer.id),
                "category_profile": str(category_profile.id),
                "name": name,
                "code": code,
                "description": "Insurer-defined product definition",
                "target_customer_type": "all",
                "product_features": ["Insurer-defined feature"],
                "terms_and_conditions": "Insurer terms",
                "pricing_configuration_reference": "pricing-config-alpha",
                "underwriting_configuration_reference": "underwriting-config-alpha",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return InsuranceProduct.objects.get(id=response.data["id"])

    def create_configuration(self, values=None):
        payload = {
            "product": str(self.product.id),
            "category_configuration": str(self.schema.id),
            "values": values
            or {
                "policy_term_months": 12,
                "sum_insured_basis": "declared_value",
                "geographic_scope": "Kenya",
                "target_segment_notes": "Private motorists",
            },
            "schema_version": 1,
        }
        return self.provider_client.post(
            f"/api/v1/catalog/products/{self.product.id}/configuration/", payload, format="json"
        )

    def approve_and_publish(self):
        self.provider_client.post(f"/api/v1/catalog/products/{self.product.id}/submit/")
        self.admin_client.post(f"/api/v1/catalog/products/{self.product.id}/start-review/")
        self.admin_client.post(f"/api/v1/catalog/products/{self.product.id}/approve/")
        response = self.admin_client.post(f"/api/v1/catalog/products/{self.product.id}/publish/")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.product.refresh_from_db()

    def test_insurer_creates_draft_product_and_initial_version(self):
        self.assertEqual(self.product.status, InsuranceProduct.Status.DRAFT)
        self.assertFalse(self.product.is_active)
        self.assertEqual(self.product.version, 1)
        self.assertEqual(self.product.versions.count(), 1)
        self.assertIn("Motor Protect", self.product.versions.first().snapshot["product"]["name"])

    def test_configuration_must_match_category_schema_and_reject_unknown_keys(self):
        response = self.create_configuration(
            {
                "policy_term_months": 12,
                "sum_insured_basis": "declared_value",
                "geographic_scope": "Kenya",
                "unsupported_field": "value",
            }
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Unsupported configuration key", str(response.data))

        response = self.create_configuration()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(self.product.configurations.count(), 1)
        self.assertEqual(self.product.configurations.first().values["geographic_scope"], "Kenya")

    def test_coverage_and_supporting_definitions_are_captured(self):
        group = self.provider_client.post(
            f"/api/v1/catalog/products/{self.product.id}/coverage-groups/",
            {"product": str(self.product.id), "name": "Core cover", "display_order": 1},
            format="json",
        )
        self.assertEqual(group.status_code, status.HTTP_201_CREATED, group.data)
        item = self.provider_client.post(
            f"/api/v1/catalog/products/{self.product.id}/coverage-items/",
            {
                "product": str(self.product.id),
                "group": group.data["id"],
                "name": "Own damage",
                "coverage_type": "own_damage",
                "coverage_limit": "1000000.00",
                "is_mandatory": True,
            },
            format="json",
        )
        self.assertEqual(item.status_code, status.HTTP_201_CREATED, item.data)
        exclusion = self.provider_client.post(
            f"/api/v1/catalog/products/{self.product.id}/exclusions/",
            {
                "product": str(self.product.id),
                "title": "Racing",
                "description": "Competitive racing is excluded",
                "applies_to": "Own damage",
            },
            format="json",
        )
        self.assertEqual(exclusion.status_code, status.HTTP_201_CREATED, exclusion.data)
        snapshot = build_product_snapshot(self.product)
        self.assertEqual(snapshot["coverage_groups"][0]["name"], "Core cover")
        self.assertEqual(snapshot["coverage_items"][0]["coverage_limit"], "1000000.00")
        self.assertEqual(snapshot["exclusions"][0]["title"], "Racing")

    def test_insurer_cannot_approve_or_publish_own_product(self):
        self.provider_client.post(f"/api/v1/catalog/products/{self.product.id}/submit/")
        approve = self.provider_client.post(f"/api/v1/catalog/products/{self.product.id}/approve/")
        publish = self.provider_client.post(f"/api/v1/catalog/products/{self.product.id}/publish/")
        self.assertEqual(approve.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(publish.status_code, status.HTTP_403_FORBIDDEN)

    def test_platform_moderator_cannot_create_or_edit_insurer_product(self):
        response = self.admin_client.patch(
            f"/api/v1/catalog/products/{self.product.id}/", {"name": "Moderator Edited"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.product.refresh_from_db()
        self.assertNotEqual(self.product.name, "Moderator Edited")

    def test_approved_published_product_appears_in_public_discovery(self):
        self.create_configuration()
        self.approve_and_publish()
        response = self.client.get("/api/v1/catalog/public/products/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        public_products = results(response)
        self.assertEqual(len(public_products), 1)
        self.assertEqual(public_products[0]["id"], str(self.product.id))
        self.assertNotIn("pricing_configuration_reference", public_products[0])
        self.assertNotIn("underwriting_configuration_reference", public_products[0])
        self.assertNotIn("rate", public_products[0])

    def test_unpublished_or_unavailable_category_product_is_not_public(self):
        self.create_configuration()
        self.approve_and_publish()
        response = self.client.get("/api/v1/catalog/public/products/?category_profile__stable_code=health_medical")
        self.assertEqual(len(results(response)), 0)
        self.health.publication_available = False
        self.health.save()

    def test_material_change_after_publication_requires_reapproval(self):
        self.create_configuration()
        self.approve_and_publish()
        published_version = self.product.versions.order_by("-version_number").first()
        self.assertEqual(published_version.status, InsuranceProduct.Status.PUBLISHED)
        response = self.provider_client.patch(
            f"/api/v1/catalog/products/{self.product.id}/",
            {"description": "Materially updated product definition"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, InsuranceProduct.Status.UNDER_REVIEW)
        self.assertFalse(self.product.is_active)
        self.assertEqual(self.client.get("/api/v1/catalog/public/products/").data["count"], 0)
        self.assertEqual(
            self.product.versions.get(version_number=published_version.version_number).snapshot["product"]["description"],
            "Insurer-defined product definition",
        )

    def test_version_history_preserves_configuration_approval_and_publication_metadata(self):
        self.create_configuration()
        self.approve_and_publish()
        versions = list(self.product.versions.order_by("version_number"))
        self.assertGreaterEqual(len(versions), 5)
        self.assertTrue(any(version.status == InsuranceProduct.Status.APPROVED for version in versions))
        self.assertTrue(any(version.status == InsuranceProduct.Status.PUBLISHED for version in versions))
        published = versions[-1]
        self.assertEqual(published.snapshot["configuration"]["values"]["geographic_scope"], "Kenya")
        self.assertTrue(published.snapshot["product"]["approved_at"])
        self.assertTrue(published.snapshot["product"]["published_at"])


class TenantIsolationTests(APITestCase):
    def setUp(self):
        self.org_a = make_org("Insurer A")
        self.org_b = make_org("Insurer B")
        self.insurer_a = make_insurer(self.org_a, "Insurer A")
        self.insurer_b = make_insurer(self.org_b, "Insurer B")
        self.user_a = make_user("a.insurer@example.com", role="provider_admin")
        self.user_b = make_user("b.insurer@example.com", role="provider_admin")
        self.customer = make_user("isolated.customer@example.com", role="customer")
        add_member(self.user_a, self.org_a, role=Membership.Role.ADMIN)
        add_member(self.user_b, self.org_b, role=Membership.Role.ADMIN)
        self.client_a = auth_client(self.user_a)
        self.client_b = auth_client(self.user_b)
        self.customer_client = auth_client(self.customer)
        profile = CategoryProfile.objects.get(stable_code="motor")
        InsurerCategoryAuthorisation.objects.create(
            insurer=self.insurer_a,
            category=profile.category,
            status=InsurerCategoryAuthorisation.Status.APPROVED,
        )
        response = self.client_a.post(
            "/api/v1/catalog/products/",
            {
                "insurer": str(self.insurer_a.id),
                "category_profile": str(profile.id),
                "name": "Insurer A Product",
                "code": "A-001",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.product = InsuranceProduct.objects.get(id=response.data["id"])

    def test_other_insurer_cannot_view_or_modify_product(self):
        detail = f"/api/v1/catalog/products/{self.product.id}/"
        self.assertEqual(self.client_b.get(detail).status_code, status.HTTP_404_NOT_FOUND)
        response = self.client_b.patch(detail, {"name": "Hijacked"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.product.refresh_from_db()
        self.assertEqual(self.product.name, "Insurer A Product")

    def test_other_insurer_cannot_create_product_for_another_insurer(self):
        profile = CategoryProfile.objects.get(stable_code="motor")
        response = self.client_b.post(
            "/api/v1/catalog/products/",
            {
                "insurer": str(self.insurer_a.id),
                "category_profile": str(profile.id),
                "name": "Cross Insurer Product",
                "code": "B-CROSS",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_customer_cannot_manage_products(self):
        self.assertEqual(results(self.customer_client.get("/api/v1/catalog/products/")), [])
        response = self.customer_client.post(
            "/api/v1/catalog/products/",
            {
                "insurer": str(self.insurer_a.id),
                "category_profile": str(CategoryProfile.objects.get(stable_code="motor").id),
                "name": "Customer Product",
                "code": "C-001",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_broker_cannot_mutate_insurer_product_terms_or_payment_settings(self):
        broker = make_user("broker.isolation@example.com", role="broker")
        broker_client = auth_client(broker)
        product_detail = f"/api/v1/catalog/products/{self.product.id}/"
        self.assertEqual(
            broker_client.patch(product_detail, {"name": "Broker Hijack"}, format="json").status_code,
            status.HTTP_404_NOT_FOUND,
        )
        coverage = self.client_a.post(
            f"/api/v1/catalog/products/{self.product.id}/coverage-groups/",
            {"product": str(self.product.id), "name": "Core cover", "display_order": 1},
            format="json",
        )
        self.assertEqual(coverage.status_code, status.HTTP_201_CREATED, coverage.data)
        exclusion = self.client_a.post(
            f"/api/v1/catalog/products/{self.product.id}/exclusions/",
            {
                "product": str(self.product.id),
                "title": "Racing",
                "description": "Competitive racing is excluded",
                "applies_to": "Own damage",
            },
            format="json",
        )
        self.assertEqual(exclusion.status_code, status.HTTP_201_CREATED, exclusion.data)
        schema = CategoryConfiguration.objects.get(
            category_profile=self.product.category_profile,
            schema_version=1,
            status=CategoryConfiguration.Status.ACTIVE,
        )
        configuration = self.client_a.post(
            f"/api/v1/catalog/products/{self.product.id}/configuration/",
            {
                "product": str(self.product.id),
                "category_configuration": str(schema.id),
                "schema_version": 1,
                "values": {
                    "policy_term_months": 12,
                    "sum_insured_basis": "declared_value",
                    "geographic_scope": "Kenya",
                },
            },
            format="json",
        )
        self.assertEqual(configuration.status_code, status.HTTP_201_CREATED, configuration.data)
        attempts = (
            (
                f"/api/v1/catalog/products/{self.product.id}/coverage-groups/{coverage.data['id']}/",
                {"name": "Broker cover hijack"},
            ),
            (
                f"/api/v1/catalog/products/{self.product.id}/exclusions/{exclusion.data['id']}/",
                {"title": "Broker exclusion hijack"},
            ),
            (
                f"/api/v1/catalog/products/{self.product.id}/configuration/{configuration.data['id']}/",
                {
                    "product": str(self.product.id),
                    "category_configuration": str(schema.id),
                    "schema_version": 1,
                    "values": {
                        "policy_term_months": 24,
                        "sum_insured_basis": "declared_value",
                        "geographic_scope": "Kenya",
                    },
                },
            ),
        )
        for path, payload in attempts:
            response = broker_client.patch(path, payload, format="json")
            self.assertIn(response.status_code, (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND), response.data)
        payment_response = broker_client.post("/api/v1/payments/insurer-settings/", {}, format="json")
        self.assertEqual(payment_response.status_code, status.HTTP_403_FORBIDDEN)
