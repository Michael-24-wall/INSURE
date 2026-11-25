from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.test import APITestCase

from apps.application_workflows.categories import APPLICATION_SCHEMAS, validate_application_data
from apps.common.category_workflows import STABLE_CODES
from apps.common.tests_utils_categories import valid_application_payload


class AllCategoryApplicationSchemaAcceptanceTests(APITestCase):
    def test_all_category_application_schemas_accept_valid_payloads(self):
        for code in STABLE_CODES:
            with self.subTest(category=code):
                payload = valid_application_payload(code)
                validated = validate_application_data(code, 1, payload)
                self.assertIsInstance(validated, dict)
                self.assertEqual(validated["full_name"], payload["full_name"])

    def test_all_category_application_schemas_reject_missing_required_and_unknown_fields(self):
        for code in STABLE_CODES:
            with self.subTest(category=code):
                payload = valid_application_payload(code)
                schema = APPLICATION_SCHEMAS[code]
                required_key = None
                for section in schema["sections"]:
                    for field in section["fields"]:
                        if field.get("required") and field["key"] in payload:
                            required_key = field["key"]
                            break
                    if required_key:
                        break
                if not required_key:
                    for group in schema.get("repeatable_groups", []):
                        if group.get("min_items", 0) > 0:
                            required_key = group["key"]
                            break
                self.assertIsNotNone(required_key, f"No required field found for {code}")
                payload.pop(required_key)
                payload["unexpected_field"] = "value"
                with self.assertRaises(DjangoValidationError) as raised:
                    validate_application_data(code, 1, payload)
                messages = " ".join(str(m) for m in raised.exception.messages)
                self.assertIn(required_key, messages)
                self.assertIn("Unknown field", messages)

    def test_repeatable_groups_and_conditional_fields_are_covered(self):
        cases = [
            ("motor", "drivers", "ownership", "company", "company_registration"),
            ("health_medical", "members", "pre_existing_conditions", True, "condition_details"),
            ("life", "beneficiaries", None, None, None),
            ("business_commercial", "locations", None, None, None),
            ("property_home", "high_value_items", None, None, None),
            ("travel", "travellers", None, None, None),
            ("marine_cargo", "consignments", None, None, None),
            ("agriculture", "parcels", None, None, None),
            ("personal_accident", None, "hazardous_sports", True, "hazard_details"),
            ("liability", "claims", "claims_history", True, "claims_details"),
        ]
        covered = {case[0] for case in cases}
        self.assertEqual(covered, set(STABLE_CODES))
        for code, group_key, cond_field, cond_value, required_field in cases:
            with self.subTest(category=code):
                payload = valid_application_payload(code)
                if group_key:
                    schema = APPLICATION_SCHEMAS[code]
                    group = next(g for g in schema.get("repeatable_groups", []) if g["key"] == group_key)
                    self.assertIn(group_key, payload)
                    self.assertIsInstance(payload[group_key], list)
                    if group.get("min_items", 0) > 0:
                        bad = dict(payload)
                        bad[group_key] = []
                        with self.assertRaises(DjangoValidationError):
                            validate_application_data(code, 1, bad)
                if cond_field:
                    bad = dict(payload)
                    bad[cond_field] = cond_value
                    bad.pop(required_field, None)
                    with self.assertRaises(DjangoValidationError) as raised:
                        validate_application_data(code, 1, bad)
                    self.assertIn(required_field, " ".join(str(m) for m in raised.exception.messages))
