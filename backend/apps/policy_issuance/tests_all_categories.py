from rest_framework import status
from rest_framework.test import APITestCase

from apps.common.category_workflows import STABLE_CODES
from apps.common.tests_utils import add_member, make_user
from apps.common.tests_utils_categories import category_auth_client, create_category_policy, make_category_stack
from apps.organizations.models import Membership


class AllCategoryPolicyIssuanceAcceptanceTests(APITestCase):
    def test_create_multiline_policy_works_for_every_category(self):
        for index, code in enumerate(STABLE_CODES, start=1):
            with self.subTest(category=code):
                stack = make_category_stack(label="Policy", category_code=code, index=index)
                policy = create_category_policy(stack, code)
                self.assertEqual(policy.category_code, code)
                self.assertEqual(policy.customer_id, stack["customer"].id)
                self.assertEqual(policy.insurer_id, stack["insurer"].id)
                self.assertTrue(policy.policy_number)

    def test_policy_access_is_scoped_by_customer_and_insurer(self):
        for index, code in enumerate(STABLE_CODES, start=1):
            with self.subTest(category=code):
                stack = make_category_stack(label="PolicyScope", category_code=code, index=100 + index)
                policy = create_category_policy(stack, code)

                own = stack["customer_client"].get(f"/api/v1/multiline-policies/policies/{policy.id}/")
                self.assertEqual(own.status_code, status.HTTP_200_OK, own.data)
                self.assertEqual(own.data["category_code"], code)

                other_customer = make_user(f"policy.other.customer.{code}.{index}@example.com", role="customer")
                other_customer_client = category_auth_client(other_customer)
                denied_customer = other_customer_client.get(f"/api/v1/multiline-policies/policies/{policy.id}/")
                self.assertEqual(denied_customer.status_code, status.HTTP_404_NOT_FOUND)

                other_stack = make_category_stack(label="PolicyOtherIns", category_code=code, index=200 + index)
                other_provider = other_stack["provider"]
                # Ensure other provider is active member in own org only.
                add_member(other_provider, other_stack["org"], role=Membership.Role.ADMIN)
                denied_insurer = other_stack["provider_client"].get(f"/api/v1/multiline-policies/policies/{policy.id}/")
                self.assertEqual(denied_insurer.status_code, status.HTTP_404_NOT_FOUND)

                issue_denied = other_stack["reviewer_client"].post(
                    f"/api/v1/applications/workflows/{policy.workflow_id}/issue-policy/",
                    {},
                    format="json",
                )
                self.assertEqual(issue_denied.status_code, status.HTTP_404_NOT_FOUND)
