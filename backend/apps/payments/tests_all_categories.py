from decimal import Decimal
from unittest.mock import patch

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.common.category_workflows import STABLE_CODES
from apps.common.tests_utils_categories import create_category_policy, make_category_stack
from apps.dynamic_quotation.models import DynamicApplication, PremiumCalculation
from apps.payments.models import InsurerPaymentSetting, Payment


class AllCategoryDirectPaymentTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cases = {}
        for index, code in enumerate(STABLE_CODES, start=1):
            stack = make_category_stack(label="Pay", category_code=code, index=index)
            policy = create_category_policy(stack, code)
            application = policy.application
            calculation = PremiumCalculation.objects.create(
                quotation=application.quotation,
                insurer=stack["insurer"],
                product_version=application.product_version,
                strategy="fixed_premium",
                currency="KES",
                base_premium=Decimal("1000.00"),
                final_premium=Decimal("1000.00"),
                calculated_by=stack["provider"],
                calculated_at=timezone.now(),
            )
            DynamicApplication.objects.filter(pk=application.pk).update(premium_calculation=calculation)
            application.refresh_from_db()
            cls.cases[code] = {
                "stack": stack,
                "policy": policy,
                "application": application,
                "calculation": calculation,
                "bank": f"{code.replace('_', ' ').title()} Direct Bank",
                "account": f"ACC-{code.upper()}-{index}",
            }
        cls.other_stack = make_category_stack(label="PayOther", category_code=STABLE_CODES[0], index=500)

    def setting_payload(self, case, insurer=None, **overrides):
        payload = {
            "insurer": str(insurer or case["stack"]["insurer"]),
            "method": "bank",
            "enabled": True,
            "currency": "KES",
            "bank": case["bank"],
            "account": case["account"],
            "instructions": "Pay at the insurer counter using your payment reference.",
        }
        payload.update(overrides)
        return payload

    def create_setting(
        self,
        case,
        insurer=None,
        setting_status=InsurerPaymentSetting.Status.VERIFIED,
        enabled=True,
        bank=None,
        account=None,
    ):
        verified = setting_status == InsurerPaymentSetting.Status.VERIFIED
        return InsurerPaymentSetting.objects.create(
            insurer=insurer or case["stack"]["insurer"],
            method="bank",
            status=setting_status,
            enabled=enabled,
            currency="KES",
            bank=case["bank"] if bank is None else bank,
            account=case["account"] if account is None else account,
            instructions="Pay at the insurer counter using your payment reference.",
            verified_by=case["stack"]["admin"] if verified else None,
            verified_at=timezone.now() if verified else None,
            updated_by=case["stack"]["provider"],
        )

    def initiate(self, case, key, client=None, extra=None):
        data = {"dynamic_application": str(case["application"].id), "method": "bank"}
        data.update(extra or {})
        return (client or case["stack"]["customer_client"]).post(
            "/api/v1/payments/direct/initiate/",
            data,
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=key,
        )

    def test_direct_payment_uses_only_the_matching_insurer_destination(self):
        for code, case in self.cases.items():
            with self.subTest(category=code):
                stack = case["stack"]
                application = case["application"]
                self.assertFalse(InsurerPaymentSetting.objects.filter(insurer=stack["insurer"], method="bank").exists())

                missing = self.initiate(case, key=f"pay-missing-{code}")
                self.assertEqual(missing.status_code, status.HTTP_400_BAD_REQUEST, missing.data)
                self.assertFalse(Payment.objects.filter(dynamic_application=application).exists())

                setting = self.create_setting(case, setting_status=InsurerPaymentSetting.Status.UNVERIFIED)
                unverified = self.initiate(case, key=f"pay-unverified-{code}")
                self.assertEqual(unverified.status_code, status.HTTP_400_BAD_REQUEST, unverified.data)
                self.assertFalse(Payment.objects.filter(dynamic_application=application).exists())

                InsurerPaymentSetting.objects.filter(pk=setting.pk).update(
                    status=InsurerPaymentSetting.Status.VERIFIED,
                    verified_by=stack["admin"],
                    verified_at=timezone.now(),
                )
                InsurerPaymentSetting.objects.filter(pk=setting.pk).update(enabled=False)
                disabled = self.initiate(case, key=f"pay-disabled-{code}")
                self.assertEqual(disabled.status_code, status.HTTP_400_BAD_REQUEST, disabled.data)
                self.assertFalse(Payment.objects.filter(dynamic_application=application).exists())

                InsurerPaymentSetting.objects.filter(pk=setting.pk).update(enabled=True)
                with patch("apps.payments.services._apply_gateway") as gateway:
                    response = self.initiate(case, key=f"pay-success-{code}")
                    gateway.assert_not_called()
                self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

                body = response.data["payment"]
                payment = Payment.objects.get(pk=body["id"])
                self.assertEqual(payment.insurer_id, stack["insurer"].id)
                self.assertEqual(payment.payment_setting_id, setting.id)
                self.assertEqual(payment.dynamic_application_id, application.id)
                self.assertEqual(application.multiline_policy.id, case["policy"].id)
                self.assertEqual(Decimal(body["amount"]), case["calculation"].final_premium)
                self.assertTrue(body["direct_to_insurer"])
                self.assertTrue(payment.metadata["direct_to_insurer"])
                self.assertEqual(payment.metadata["insurer_id"], str(stack["insurer"].id))
                self.assertEqual(payment.metadata["destination"]["bank"], case["bank"])
                self.assertEqual(payment.metadata["destination"]["account"], case["account"])

                repeated = self.initiate(case, key=f"pay-success-{code}")
                self.assertEqual(repeated.status_code, status.HTTP_200_OK, repeated.data)
                self.assertEqual(repeated.data["payment"]["id"], body["id"])
                self.assertEqual(Payment.objects.filter(dynamic_application=application).count(), 1)

                verified = stack["provider_client"].post(
                    f"/api/v1/payments/{payment.id}/verify/",
                    {"provider_reference": f"BANK-{code.upper()}"},
                    content_type="application/json",
                )
                self.assertEqual(verified.status_code, status.HTTP_200_OK, verified.data)
                self.assertEqual(verified.data["status"], Payment.Status.SUCCEEDED)
                receipt = stack["customer_client"].get(f"/api/v1/payments/{payment.id}/receipt/")
                self.assertEqual(receipt.status_code, status.HTTP_200_OK, receipt.data)

    def test_direct_configuration_discovery_and_incomplete_destinations_fail_closed(self):
        for code, case in self.cases.items():
            with self.subTest(category=code):
                stack = case["stack"]
                methods_url = f"/api/v1/payments/direct/methods/?insurer={stack['insurer'].id}"

                before = stack["customer_client"].get(methods_url)
                self.assertEqual(before.status_code, status.HTTP_200_OK, before.data)
                self.assertEqual(before.data, [])

                setting = self.create_setting(case, bank="", account="")
                incomplete = self.initiate(case, key=f"pay-incomplete-{code}")
                self.assertEqual(incomplete.status_code, status.HTTP_400_BAD_REQUEST, incomplete.data)
                self.assertFalse(Payment.objects.filter(dynamic_application=case["application"]).exists())

                InsurerPaymentSetting.objects.filter(pk=setting.pk).update(
                    bank=case["bank"], account=case["account"]
                )
                methods = stack["customer_client"].get(methods_url)
                self.assertEqual(methods.status_code, status.HTTP_200_OK, methods.data)
                self.assertEqual(
                    [(item["method"], item["bank"], item["account"]) for item in methods.data],
                    [("bank", case["bank"], case["account"])],
                )

                InsurerPaymentSetting.objects.filter(pk=setting.pk).update(currency="USD")
                wrong_currency = self.initiate(case, key=f"pay-currency-{code}")
                self.assertEqual(wrong_currency.status_code, status.HTTP_400_BAD_REQUEST, wrong_currency.data)
                self.assertFalse(Payment.objects.filter(dynamic_application=case["application"]).exists())

                settings_list = stack["provider_client"].get("/api/v1/payments/insurer-settings/")
                self.assertEqual(settings_list.status_code, status.HTTP_200_OK, settings_list.data)
                self.assertIn(str(setting.id), [item["id"] for item in settings_list.data["results"]])
                customer_settings = stack["customer_client"].get("/api/v1/payments/insurer-settings/")
                self.assertEqual(customer_settings.status_code, status.HTTP_403_FORBIDDEN)

    def test_cross_tenant_access_and_destination_hijack_are_rejected(self):
        for code, case in self.cases.items():
            with self.subTest(category=code):
                stack = case["stack"]
                other_customer_client = self.other_stack["customer_client"]
                other_provider_client = self.other_stack["provider_client"]
                setting = self.create_setting(case)

                foreign_initiate = self.initiate(case, key=f"pay-foreign-{code}", client=other_customer_client)
                self.assertEqual(foreign_initiate.status_code, status.HTTP_404_NOT_FOUND, foreign_initiate.data)

                hijack = self.initiate(
                    case,
                    key=f"pay-hijack-{code}",
                    client=other_customer_client,
                    extra={
                        "insurer": str(self.other_stack["insurer"].id),
                        "payment_setting": str(setting.id),
                        "bank": self.other_stack["insurer"].display_name,
                        "account": "ACC-OTHER",
                    },
                )
                self.assertEqual(hijack.status_code, status.HTTP_400_BAD_REQUEST, hijack.data)
                self.assertFalse(Payment.objects.filter(dynamic_application=case["application"]).exists())

                foreign_setting = stack["provider_client"].post(
                    "/api/v1/payments/insurer-settings/",
                    self.setting_payload(case, insurer=self.other_stack["insurer"].id),
                    content_type="application/json",
                )
                self.assertEqual(foreign_setting.status_code, status.HTTP_403_FORBIDDEN, foreign_setting.data)

                setting_detail = other_provider_client.get(f"/api/v1/payments/insurer-settings/{setting.id}/")
                self.assertEqual(setting_detail.status_code, status.HTTP_404_NOT_FOUND)

                response = self.initiate(case, key=f"pay-owned-{code}")
                self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
                payment_id = response.data["payment"]["id"]

                self.assertEqual(other_customer_client.get(f"/api/v1/payments/{payment_id}/").status_code, 404)
                self.assertEqual(other_provider_client.get(f"/api/v1/payments/{payment_id}/").status_code, 404)

                customer_verify = stack["customer_client"].post(
                    f"/api/v1/payments/{payment_id}/verify/",
                    {"provider_reference": "CUSTOMER-FAKE"},
                    content_type="application/json",
                )
                self.assertIn(customer_verify.status_code, (403, 404))

                foreign_verify = other_provider_client.post(
                    f"/api/v1/payments/{payment_id}/verify/",
                    {"provider_reference": "FOREIGN-FAKE"},
                    content_type="application/json",
                )
                self.assertEqual(foreign_verify.status_code, status.HTTP_404_NOT_FOUND)

                foreign_refund = other_provider_client.post(
                    f"/api/v1/payments/{payment_id}/refund/",
                    {"amount": "10.00", "reason": "Foreign refund"},
                    content_type="application/json",
                )
                self.assertEqual(foreign_refund.status_code, status.HTTP_404_NOT_FOUND)

                self.assertEqual(Payment.objects.get(pk=payment_id).insurer_id, stack["insurer"].id)
                self.assertEqual(Payment.objects.filter(dynamic_application=case["application"]).count(), 1)
