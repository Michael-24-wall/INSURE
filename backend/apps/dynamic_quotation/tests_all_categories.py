from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.common.category_workflows import SENSITIVE_DATA, STABLE_CODES
from apps.common.tests_utils_categories import (
    consent_for_definition,
    create_approved_eligibility,
    create_approved_pricing,
    create_published_product,
    make_category_stack,
    minimal_answers_for_definition,
    platform_questionnaire,
    quote_product,
)
from apps.dynamic_quotation.models import DynamicQuotation
from apps.dynamic_quotation.schemas import validate_answer_set


class AllCategoryDynamicQuotationAcceptanceTests(APITestCase):
    def test_all_category_questionnaires_validate_exact_minimal_answers(self):
        for code in STABLE_CODES:
            with self.subTest(category=code):
                schema = platform_questionnaire(code)
                answers, sensitive = minimal_answers_for_definition(schema.definition)
                consent = consent_for_definition(schema.definition)
                validated = validate_answer_set(
                    schema.definition,
                    answers,
                    sensitive_answers=sensitive,
                    customer_type="individual",
                    consent=consent,
                )
                self.assertEqual(validated["answers"], answers)
                self.assertEqual(validated["sensitive_answers"], sensitive)

    def test_sensitive_categories_require_explicit_consent(self):
        for code in STABLE_CODES:
            with self.subTest(category=code):
                schema = platform_questionnaire(code)
                answers, sensitive = minimal_answers_for_definition(schema.definition)
                if not SENSITIVE_DATA[code]:
                    self.assertIsNone(consent_for_definition(schema.definition))
                    continue
                self.assertTrue(sensitive, f"{code} should include sensitive answers")
                with self.assertRaises(Exception):
                    validate_answer_set(schema.definition, answers, sensitive_answers=sensitive, customer_type="individual")

    def test_each_category_can_produce_calculated_quote_with_decimal_safe_values(self):
        for index, code in enumerate(STABLE_CODES, start=1):
            with self.subTest(category=code):
                stack = make_category_stack(label="Quote", category_code=code, index=index)
                product = create_published_product(stack, code, code=f"{code.upper()}-Q-{index}")
                schema = platform_questionnaire(code)
                answers, sensitive = minimal_answers_for_definition(schema.definition)
                consent = consent_for_definition(schema.definition)
                create_approved_pricing(stack["insurer"], product, stack["profile"], stack["provider"], amount="1234.50")
                create_approved_eligibility(stack["insurer"], product, stack["profile"], stack["provider"])
                response = quote_product(stack["customer_client"], product, schema, answers, sensitive, consent)
                self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
                quotation = DynamicQuotation.objects.get(id=response.data["id"])
                self.assertEqual(quotation.status, DynamicQuotation.Status.QUOTED)
                self.assertEqual(quotation.currency, "KES")
                self.assertEqual(quotation.premium_calculation.final_premium, Decimal("1234.50"))
                self.assertEqual(quotation.premium_calculation.currency, "KES")
                self.assertEqual(quotation.eligibility_result, DynamicQuotation.EligibilityResult.ELIGIBLE)

    def test_unconfigured_pricing_fails_closed_with_insurer_assessment_message(self):
        for index, code in enumerate(STABLE_CODES, start=1):
            with self.subTest(category=code):
                stack = make_category_stack(label="NoPrice", category_code=code, index=100 + index)
                product = create_published_product(stack, code, code=f"{code.upper()}-NP-{index}")
                schema = platform_questionnaire(code)
                answers, sensitive = minimal_answers_for_definition(schema.definition)
                consent = consent_for_definition(schema.definition)
                create_approved_eligibility(stack["insurer"], product, stack["profile"], stack["provider"])
                response = quote_product(stack["customer_client"], product, schema, answers, sensitive, consent)
                self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
                self.assertEqual(response.data["status"], DynamicQuotation.Status.PENDING_REVIEW)
                self.assertEqual(response.data["message"], "Quotation requires insurer assessment.")

    def test_expired_quotes_cannot_proceed(self):
        for index, code in enumerate(STABLE_CODES, start=1):
            with self.subTest(category=code):
                stack = make_category_stack(label="Expire", category_code=code, index=200 + index)
                product = create_published_product(stack, code, code=f"{code.upper()}-EX-{index}")
                schema = platform_questionnaire(code)
                answers, sensitive = minimal_answers_for_definition(schema.definition)
                consent = consent_for_definition(schema.definition)
                create_approved_pricing(stack["insurer"], product, stack["profile"], stack["provider"])
                create_approved_eligibility(stack["insurer"], product, stack["profile"], stack["provider"])
                response = quote_product(stack["customer_client"], product, schema, answers, sensitive, consent)
                self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
                quotation = DynamicQuotation.objects.get(id=response.data["id"])
                quotation.expires_at = timezone.now() - timedelta(minutes=1)
                quotation.save(update_fields=["expires_at"])
                convert = stack["customer_client"].post(
                    f"/api/v1/dynamic-quotation/quotations/{quotation.id}/convert-to-application/",
                    {"notes": "late"},
                    format="json",
                )
                self.assertEqual(convert.status_code, status.HTTP_400_BAD_REQUEST, convert.data)
                self.assertIn("Expired quotations cannot be converted to applications", str(convert.data))
