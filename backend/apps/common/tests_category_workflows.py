from django.test import TestCase
from rest_framework import status
from rest_framework.test import APITestCase

from apps.claims.models import Claim
from apps.product_catalog.models import CategoryProfile

from .category_workflows import (
    CLAIM_TYPES,
    DEFAULT_RENEWAL_MODE,
    RENEWAL_MODES,
    STABLE_CODES,
    allowed_renewal_modes,
    default_renewal_mode,
)
from .tests_utils_categories import create_category_policy, make_category_stack


class CategoryWorkflowHelperTests(TestCase):
    def test_renewal_helpers_return_configured_values_for_every_category(self):
        for code in STABLE_CODES:
            with self.subTest(category=code):
                self.assertEqual(allowed_renewal_modes(code), RENEWAL_MODES[code])
                self.assertEqual(default_renewal_mode(code), DEFAULT_RENEWAL_MODE[code])
                self.assertIn(default_renewal_mode(code), allowed_renewal_modes(code))

    def test_renewal_helpers_reject_unknown_categories(self):
        for helper in (allowed_renewal_modes, default_renewal_mode):
            with self.subTest(helper=helper.__name__):
                with self.assertRaises(ValueError):
                    helper("not_a_category")

    def test_every_configured_claim_type_is_a_valid_claim_choice(self):
        allowed = set(Claim.Type.values)
        for code in STABLE_CODES:
            with self.subTest(category=code):
                self.assertTrue(set(CLAIM_TYPES[code]).issubset(allowed))

    def test_seeded_motor_lifecycle_metadata_uses_windshield(self):
        profile = CategoryProfile.objects.get(stable_code="motor")
        claim_types = profile.supported_configuration["lifecycle_workflow"]["claim_types"]
        self.assertIn("windshield", claim_types)
        self.assertNotIn("windscreen", claim_types)
        self.assertEqual(claim_types, list(CLAIM_TYPES["motor"]))


class MotorWindshieldClaimTests(APITestCase):
    def test_motor_windshield_claim_is_accepted(self):
        stack = make_category_stack(label="Windshield", category_code="motor", index=1)
        policy = create_category_policy(stack, "motor")
        from datetime import timedelta

        from django.utils import timezone

        response = stack["customer_client"].post(
            "/api/v1/claims/",
            {
                "multiline_policy": str(policy.id),
                "claim_type": "windshield",
                "incident_date": (timezone.now().date() - timedelta(days=1)).isoformat(),
                "location": "Nairobi",
                "description": "Windshield damaged by road debris.",
                "amount_claimed": "1000.00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["claim_type"], "windshield")
