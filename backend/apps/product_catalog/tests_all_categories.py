from decimal import Decimal

from django.core.exceptions import ValidationError
from rest_framework import status
from rest_framework.test import APITestCase

from apps.common.category_workflows import CATEGORY_DOCUMENT_FIELDS, CATEGORY_PRODUCT_FIELDS, STABLE_CODES
from apps.common.tests_utils_categories import active_configuration, create_published_product, make_category_stack
from apps.product_catalog.models import CategoryProfile
from apps.product_catalog.schemas import validate_product_configuration


def results(response):
    data = response.data
    return data.get("results", data) if isinstance(data, dict) else data


class AllCategoryCatalogAcceptanceTests(APITestCase):
    def test_all_ten_profiles_active_and_publication_available(self):
        profiles = list(CategoryProfile.objects.filter(stable_code__in=STABLE_CODES))
        self.assertEqual(len(profiles), 10)
        for profile in profiles:
            self.assertTrue(profile.active, profile.stable_code)
            self.assertTrue(profile.publication_available, profile.stable_code)

    def test_category_v1_configuration_has_category_specific_fields_and_documents(self):
        for code in STABLE_CODES:
            with self.subTest(category=code):
                profile = CategoryProfile.objects.get(stable_code=code)
                config = active_configuration(profile)
                self.assertEqual(config.schema_version, 1)
                self.assertEqual(config.status, "active")
                product_fields = config.data.get("product_configuration_fields", [])
                keys = {item.get("key") for item in product_fields}
                expected = {key for key, *_ in CATEGORY_PRODUCT_FIELDS[code]}
                self.assertTrue(expected.issubset(keys), f"{code} missing {expected - keys}")
                documents = config.data.get("required_supporting_documents", [])
                doc_keys = {item.get("key") for item in documents}
                expected_docs = set(CATEGORY_DOCUMENT_FIELDS[code])
                self.assertTrue(expected_docs.issubset(doc_keys), f"{code} missing docs {expected_docs - doc_keys}")

    def test_required_category_product_fields_cannot_be_omitted(self):
        for code in STABLE_CODES:
            with self.subTest(category=code):
                config = active_configuration(CategoryProfile.objects.get(stable_code=code))
                required = [
                    item["key"]
                    for item in config.data.get("product_configuration_fields", [])
                    if item.get("required")
                ]
                self.assertTrue(required, code)
                with self.assertRaisesMessage(ValidationError, f"{required[0]} is required"):
                    validate_product_configuration({}, config)

    def test_public_product_api_lists_published_product_for_each_category(self):
        for index, code in enumerate(STABLE_CODES, start=1):
            with self.subTest(category=code):
                stack = make_category_stack(label="Catalog", category_code=code, index=index)
                product = create_published_product(stack, code, code=f"{code.upper()}-PUB-{index}")
                response = self.client.get(f"/api/v1/catalog/public/products/?category_profile__stable_code={code}")
                self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
                ids = {item["id"] for item in results(response)}
                self.assertIn(str(product.id), ids)
                item = next(item for item in results(response) if item["id"] == str(product.id))
                self.assertEqual(item["category"]["stable_code"], code)
                self.assertNotIn("pricing_configuration_reference", item)
                self.assertNotIn("underwriting_configuration_reference", item)
                # Category-specific required document metadata exposed through public serializer product details.
                detail = self.client.get(f"/api/v1/catalog/public/products/{product.id}/")
                self.assertEqual(detail.status_code, status.HTTP_200_OK, detail.data)
                req_names = {d["name"] for d in detail.data.get("required_documents", [])}
                self.assertTrue(set(CATEGORY_DOCUMENT_FIELDS[code]).issubset(req_names))
