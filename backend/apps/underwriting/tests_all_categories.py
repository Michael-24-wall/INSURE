from rest_framework import status
from rest_framework.test import APITestCase

from apps.common.category_workflows import CATEGORY_WORKFLOWS, STABLE_CODES
from apps.common.tests_utils import make_user
from apps.common.tests_utils_categories import (
    category_auth_client,
    consent_for_definition,
    create_approved_eligibility,
    create_approved_pricing,
    create_published_product,
    make_category_stack,
    minimal_answers_for_definition,
    platform_questionnaire,
    quote_product,
)
from apps.dynamic_quotation.models import DynamicApplication
from apps.product_catalog.models import CategoryProfile
from apps.underwriting.models import UnderwritingAssessment, UnderwritingAssessmentModule, UnderwritingRuleSet
from apps.underwriting.modules import CATEGORY_MODULES


def lifecycle_focus(profile):
    return profile.supported_configuration["lifecycle_workflow"]["underwriting_focus"]


class AllCategoryUnderwritingAcceptanceTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cases = []
        for index, code in enumerate(STABLE_CODES, start=1):
            stack = make_category_stack(label="UW", category_code=code, index=index)
            profile = stack["profile"]
            focus = CATEGORY_WORKFLOWS[code].underwriting_focus
            product = create_published_product(stack, code, code=f"{code.upper()}-UW-{index}")
            schema = platform_questionnaire(code)
            answers, sensitive = minimal_answers_for_definition(schema.definition)
            consent = consent_for_definition(schema.definition)
            create_approved_pricing(stack["insurer"], product, profile, stack["provider"])
            create_approved_eligibility(stack["insurer"], product, profile, stack["provider"])
            quoted = quote_product(stack["customer_client"], product, schema, answers, sensitive, consent)
            assert quoted.status_code == status.HTTP_201_CREATED, quoted.data
            converted = stack["customer_client"].post(
                f"/api/v1/dynamic-quotation/quotations/{quoted.data['id']}/convert-to-application/",
                {"notes": f"{code} underwriting proof"},
                format="json",
            )
            assert converted.status_code == status.HTTP_201_CREATED, converted.data
            application = DynamicApplication.objects.get(id=converted.data["id"])

            definition = {
                "description": f"Category focus: {focus}",
                "case_validity_days": 30,
                "sections": [{"key": "category_focus", "label": "Category focus", "items": [focus]}],
                "checks": [
                    {
                        "id": "applicant_identified",
                        "label": "Applicant identified",
                        "field": "answers.full_name",
                        "operator": "required",
                        "recommendation": "note",
                        "reason": f"Confirm the inputs relevant to {focus}.",
                    }
                ],
                "document_requirements": [
                    {
                        "key": "identity",
                        "document_type": "identity_document",
                        "label": "Identity document",
                        "required": True,
                        "sensitive": False,
                    }
                ],
                "referral_reasons": [f"Category focus review: {focus}"],
            }
            created = stack["provider_client"].post(
                "/api/v1/underwriting/rule-sets/",
                {
                    "insurer": str(stack["insurer"].id),
                    "product": str(product.id),
                    "category_profile": str(profile.id),
                    "definition": definition,
                },
                format="json",
            )
            assert created.status_code == status.HTTP_201_CREATED, created.data
            rule_set = UnderwritingRuleSet.objects.get(id=created.data["id"])
            assert stack["provider_client"].post(f"/api/v1/underwriting/rule-sets/{rule_set.id}/submit/").status_code == status.HTTP_200_OK
            assert stack["admin_client"].post(f"/api/v1/underwriting/rule-sets/{rule_set.id}/start-review/").status_code == status.HTTP_200_OK
            approved = stack["admin_client"].post(f"/api/v1/underwriting/rule-sets/{rule_set.id}/approve/")
            assert approved.status_code == status.HTTP_200_OK, approved.data

            assessed = stack["provider_client"].post(
                "/api/v1/underwriting/assessments/",
                {"application": str(application.id)},
                format="json",
            )
            assert assessed.status_code == status.HTTP_201_CREATED, assessed.data
            assessment = UnderwritingAssessment.objects.get(id=assessed.data["id"])
            cls.cases.append(
                {
                    "code": code,
                    "focus": focus,
                    "stack": stack,
                    "profile": profile,
                    "product": product,
                    "application": application,
                    "rule_set": rule_set,
                    "assessment": assessment,
                    "definition": definition,
                }
            )

        cls.other_stack = make_category_stack(label="UWOther", category_code=STABLE_CODES[0], index=500)
        cls.other_customer = make_user("uw.allcategory.other.customer@example.com", role="customer")
        cls.other_customer_client = category_auth_client(cls.other_customer)

    def test_seeded_assessment_modules_are_active_and_category_scoped(self):
        self.assertEqual(UnderwritingAssessmentModule.objects.filter(active=True).count(), len(STABLE_CODES))
        for case in self.cases:
            code = case["code"]
            with self.subTest(category=code):
                profile = case["profile"]
                module = UnderwritingAssessmentModule.objects.get(category_profile=profile)
                self.assertTrue(module.active)
                self.assertEqual(module.version, 1)
                self.assertEqual(module.definition, CATEGORY_MODULES[code])

                visible = case["stack"]["provider_client"].get(
                    "/api/v1/underwriting/modules/", {"category_profile": str(profile.id)}
                )
                self.assertEqual(visible.status_code, status.HTTP_200_OK, visible.data)
                modules = visible.data.get("results", visible.data)
                self.assertEqual([item["category_code"] for item in modules], [code])
                self.assertEqual(modules[0]["definition"], CATEGORY_MODULES[code])
                self.assertTrue(modules[0]["active"])

                customer_view = case["stack"]["customer_client"].get("/api/v1/underwriting/modules/")
                self.assertEqual(customer_view.status_code, status.HTTP_200_OK)
                self.assertEqual(customer_view.data.get("results", customer_view.data), [])

    def test_category_focus_metadata_drives_rule_sets_and_assessments(self):
        for case in self.cases:
            code = case["code"]
            with self.subTest(category=code):
                focus = case["focus"]
                self.assertEqual(focus, CATEGORY_WORKFLOWS[code].underwriting_focus)
                self.assertEqual(focus, lifecycle_focus(case["profile"]))
                self.assertEqual(len({item["focus"] for item in self.cases}), len(STABLE_CODES))

                rule_set = UnderwritingRuleSet.objects.get(id=case["rule_set"].id)
                self.assertEqual(rule_set.status, "approved")
                self.assertEqual(rule_set.definition["description"], f"Category focus: {focus}")
                self.assertEqual(rule_set.definition["referral_reasons"], [f"Category focus review: {focus}"])

                assessment = UnderwritingAssessment.objects.get(id=case["assessment"].id)
                self.assertEqual(assessment.category_profile_id, case["profile"].id)
                self.assertEqual(assessment.module_id, UnderwritingAssessmentModule.objects.get(category_profile=case["profile"]).id)
                self.assertEqual(assessment.module_snapshot, CATEGORY_MODULES[code])
                self.assertEqual(assessment.rule_snapshot["description"], f"Category focus: {focus}")
                self.assertIn(f"Category focus review: {focus}", assessment.recommendation["referral_reasons"])

                evaluated = case["stack"]["reviewer_client"].post(
                    f"/api/v1/underwriting/assessments/{assessment.id}/assess/"
                )
                self.assertEqual(evaluated.status_code, status.HTTP_200_OK, evaluated.data)
                findings = evaluated.data["assessment_summary"]
                self.assertIn(f"Category focus review: {focus}", findings["referral_reasons"])
                self.assertTrue(
                    set(CATEGORY_MODULES[code]["document_types"]).issubset(
                        {item["document_type"] for item in findings["required_documents"]}
                    )
                )
                self.assertTrue(
                    set(CATEGORY_MODULES[code]["referral_reasons"]).issubset(
                        set(findings["referral_reasons"])
                    )
                )

    def test_cross_tenant_access_and_category_mismatch_are_rejected(self):
        mismatched_codes = {code: STABLE_CODES[(index + 1) % len(STABLE_CODES)] for index, code in enumerate(STABLE_CODES)}
        for case in self.cases:
            code = case["code"]
            with self.subTest(category=code):
                stack = case["stack"]
                other_profile = CategoryProfile.objects.get(stable_code=mismatched_codes[code])
                payload = {
                    "insurer": str(stack["insurer"].id),
                    "product": str(case["product"].id),
                    "category_profile": str(other_profile.id),
                    "definition": case["definition"],
                }
                mismatch = stack["provider_client"].post("/api/v1/underwriting/rule-sets/", payload, format="json")
                self.assertEqual(mismatch.status_code, status.HTTP_400_BAD_REQUEST, mismatch.data)

                wrong_owner = self.other_stack["provider_client"].post(
                    "/api/v1/underwriting/rule-sets/",
                    {
                        **payload,
                        "category_profile": str(case["profile"].id),
                    },
                    format="json",
                )
                self.assertEqual(wrong_owner.status_code, status.HTTP_403_FORBIDDEN, wrong_owner.data)

                assessment_id = str(case["assessment"].id)
                self.assertEqual(
                    self.other_stack["provider_client"].get(f"/api/v1/underwriting/assessments/{assessment_id}/").status_code,
                    status.HTTP_404_NOT_FOUND,
                )
                self.assertEqual(
                    self.other_customer_client.get(f"/api/v1/underwriting/assessments/{assessment_id}/").status_code,
                    status.HTTP_404_NOT_FOUND,
                )
                foreign_assess = self.other_stack["provider_client"].post(
                    f"/api/v1/underwriting/assessments/{assessment_id}/assess/"
                )
                self.assertEqual(foreign_assess.status_code, status.HTTP_404_NOT_FOUND)
                foreign_create = self.other_stack["provider_client"].post(
                    "/api/v1/underwriting/assessments/",
                    {"application": str(case["application"].id)},
                    format="json",
                )
                self.assertEqual(foreign_create.status_code, status.HTTP_403_FORBIDDEN, foreign_create.data)
