from decimal import Decimal
from unittest.mock import patch

from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from apps.common.category_workflows import STABLE_CODES
from apps.common.tests_utils_categories import create_category_policy, make_category_stack
from apps.dynamic_quotation.models import DynamicApplication, PremiumCalculation
from apps.finance.models import LedgerEntry
from apps.integrations.models import WebhookEvent
from apps.payments.models import InsurerPaymentSetting, Payment, Refund
from apps.payments.services import PaymentError, fail_payment, initiate_payment


@override_settings(
    M_PESA_CONSUMER_KEY="test-consumer",
    M_PESA_CONSUMER_SECRET="test-secret",
    M_PESA_SHORTCODE="123456",
    M_PESA_PASSKEY="test-passkey",
    M_PESA_CALLBACK_URL="https://example.com/mpesa/callback/",
    M_PESA_ENV="sandbox",
    M_PESA_ALLOWED_IPS=["127.0.0.1"],
    M_PESA_TRUST_FORWARDED_FOR=False,
    FLW_SECRET_KEY="test-flw-secret",
    FLW_ENV="sandbox",
    FLW_WEBHOOK_HASH="test-webhook-hash",
    CARD_REDIRECT_URL="https://example.com/card/redirect/",
)
class AllCategoryPhaseTwoJourneyTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cases = {}
        for index, code in enumerate(STABLE_CODES, start=1):
            stack = make_category_stack(label="PhaseTwo", category_code=code, index=index)
            policy = create_category_policy(stack, code)
            application = policy.application
            calculation = PremiumCalculation.objects.create(
                quotation=application.quotation,
                insurer=stack["insurer"],
                product_version=application.product_version,
                strategy="fixed_premium",
                currency="KES",
                base_premium=Decimal("1500.00"),
                final_premium=Decimal("1500.00"),
                calculated_by=stack["provider"],
                calculated_at=stack["now"] if "now" in stack else application.created_at,
            )
            DynamicApplication.objects.filter(pk=application.pk).update(premium_calculation=calculation)
            application.refresh_from_db()
            cls.cases[code] = {
                "stack": stack,
                "application": application,
                "calculation": calculation,
                "bank": f"{code.replace('_', ' ').title()} Phase Two Bank",
                "account": f"PHASE2-{code.upper()}-{index}",
                "paybill": f"60{index:04d}",
                "checkout_url": f"https://pay.example.com/{code}",
            }
        cls.other_stack = make_category_stack(label="PhaseTwoOther", category_code=STABLE_CODES[0], index=900)

    def create_setting(self, case, method="bank", status_value=InsurerPaymentSetting.Status.VERIFIED, enabled=True, insurer=None):
        payload = {
            "insurer": insurer or case["stack"]["insurer"],
            "method": method,
            "status": status_value,
            "enabled": enabled,
            "currency": "KES",
            "instructions": f"Pay the {case['application'].reference} premium to this insurer-owned destination.",
            "account": case["account"] if method != "mpesa" else "POLICYREF",
            "secret_reference": f"vault-reference-{method}",
            "updated_by": case["stack"]["provider"],
        }
        if method == "bank":
            payload["bank"] = case["bank"]
        if method == "mpesa":
            payload["paybill"] = case["paybill"]
            payload["callback_url_hint"] = "https://callbacks.example.com/mpesa"
            payload["callback_ip_allowlist"] = ["127.0.0.1"]
            payload["allowlist_documented"] = True
        if method == "card":
            payload["checkout_url"] = case["checkout_url"]
            payload["callback_url_hint"] = "https://callbacks.example.com/card"
            payload["allowlist_documented"] = True
        if status_value == InsurerPaymentSetting.Status.VERIFIED:
            payload["verified_by"] = case["stack"]["admin"]
        return InsurerPaymentSetting.objects.create(**payload)

    def initiate(self, case, method="bank", key="phase2-key", client=None, extra=None):
        data = {"dynamic_application": str(case["application"].id), "method": method}
        data.update(extra or {})
        return (client or case["stack"]["customer_client"]).post(
            "/api/v1/payments/direct/initiate/",
            data,
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=key,
        )

    def verify(self, case, payment_id, reference):
        return case["stack"]["provider_client"].post(
            f"/api/v1/payments/{payment_id}/verify/",
            {"provider_reference": reference, "notes": "Insurer confirmed receipt."},
            content_type="application/json",
        )

    def callback(self, case, checkout_id, amount, receipt):
        return case["stack"]["customer_client"].post(
            "/api/v1/payments/mpesa/callback/",
            {
                "Body": {
                    "stkCallback": {
                        "CheckoutRequestID": checkout_id,
                        "ResultCode": 0,
                        "ResultDesc": "Success",
                        "CallbackMetadata": {
                            "Item": [
                                {"Name": "Amount", "Value": float(amount)},
                                {"Name": "MpesaReceiptNumber", "Value": receipt},
                            ]
                        },
                    }
                }
            },
            content_type="application/json",
        )

    def _configured_bank_initiation(self, case):
        setting = self.create_setting(case)
        response = self.initiate(case, key=f"{case['application'].reference}-bank")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        payment = Payment.objects.get(id=response.data["payment"]["id"])
        self.assertEqual(payment.status, Payment.Status.PENDING)
        self.assertEqual(payment.payment_setting_id, setting.id)
        self.assertEqual(payment.destination_snapshot["bank"], case["bank"])
        self.assertEqual(payment.destination_snapshot["account"], case["account"])

    def _configured_mpesa_initiation(self, case):
        setting = self.create_setting(case, "mpesa")
        with patch(
            "apps.payments.services.MpesaDarajaClient.stk_push",
            return_value={"CheckoutRequestID": f"checkout-{case['application'].reference}", "MerchantRequestID": "merchant-1"},
        ) as gateway:
            response = self.initiate(case, "mpesa", key=f"{case['application'].reference}-mpesa")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        payment = Payment.objects.get(id=response.data["payment"]["id"])
        self.assertEqual(payment.status, Payment.Status.PROCESSING)
        self.assertEqual(payment.payment_setting_id, setting.id)
        self.assertEqual(gateway.call_args.kwargs["paybill"], case["paybill"])

    def _configured_card_initiation(self, case):
        setting = self.create_setting(case, "card")
        with patch("apps.payments.services.FlutterwaveCardGateway.initiate", return_value=case["checkout_url"]) as gateway:
            response = self.initiate(case, "card", key=f"{case['application'].reference}-card")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        payment = Payment.objects.get(id=response.data["payment"]["id"])
        self.assertEqual(payment.status, Payment.Status.PROCESSING)
        self.assertEqual(payment.payment_setting_id, setting.id)
        self.assertEqual(gateway.call_args.kwargs["redirect_url"], case["checkout_url"])

    def _insurer_and_destination_are_exact(self, case):
        setting = self.create_setting(case)
        response = self.initiate(case, key=f"{case['application'].reference}-exact")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        payment = Payment.objects.get(id=response.data["payment"]["id"])
        self.assertEqual(payment.insurer_id, case["stack"]["insurer"].id)
        self.assertEqual(payment.payment_setting_id, setting.id)
        self.assertEqual(payment.product_id, case["application"].product_version.product_id)

    def _pending_failed_and_succeeded_states_exact(self, case):
        self.create_setting(case)
        pending = self.initiate(case, key=f"{case['application'].reference}-pending")
        self.assertEqual(pending.data["payment"]["status"], Payment.Status.PENDING)
        failed_payment = Payment.objects.create(
            user=case["stack"]["customer"],
            insurer=case["stack"]["insurer"],
            purpose=Payment.Purpose.PREMIUM,
            dynamic_application=case["application"],
            amount=case["calculation"].final_premium,
            currency="KES",
            method=Payment.Method.BANK,
            status=Payment.Status.PENDING,
            provider="bank",
        )
        fail_payment(failed_payment.id, "Bank transfer declined")
        failed_payment.refresh_from_db()
        self.assertEqual(failed_payment.status, Payment.Status.FAILED)
        verify = self.verify(case, pending.data["payment"]["id"], f"BANK-{case['application'].reference}")
        self.assertEqual(verify.status_code, status.HTTP_200_OK, verify.data)
        self.assertEqual(verify.data["status"], Payment.Status.SUCCEEDED)

    def _invalid_duplicate_and_delayed_callback_safe(self, case):
        self.create_setting(case, "mpesa")
        with patch("apps.payments.services.MpesaDarajaClient.stk_push", return_value={"CheckoutRequestID": f"dup-{case['application'].reference}"}):
            first = self.initiate(case, "mpesa", key=f"{case['application'].reference}-duplicate")
            repeated = self.initiate(case, "mpesa", key=f"{case['application'].reference}-duplicate")
        self.assertEqual(first.status_code, status.HTTP_201_CREATED, first.data)
        self.assertEqual(repeated.status_code, status.HTTP_200_OK, repeated.data)
        self.assertEqual(first.data["payment"]["id"], repeated.data["payment"]["id"])
        with patch(
            "apps.payments.services.MpesaDarajaClient.query",
            return_value={"ResultCode": "0", "Amount": str(case["calculation"].final_premium), "MpesaReceiptNumber": f"RCPT-{case['application'].reference}"},
        ):
            first_callback = self.callback(case, f"dup-{case['application'].reference}", case["calculation"].final_premium, f"RCPT-{case['application'].reference}")
            second_callback = self.callback(case, f"dup-{case['application'].reference}", case["calculation"].final_premium, f"RCPT-{case['application'].reference}")
        self.assertEqual(first_callback.status_code, status.HTTP_200_OK)
        self.assertEqual(second_callback.status_code, status.HTTP_200_OK)
        self.assertEqual(WebhookEvent.objects.filter(provider="mpesa", event_id__startswith=f"dup-{case['application'].reference}").count(), 1)

    def _missing_unverified_or_suspended_config_fails_closed(self, case):
        unverified = self.create_setting(case, status_value=InsurerPaymentSetting.Status.UNVERIFIED)
        response = self.initiate(case, key=f"{case['application'].reference}-unverified")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        unverified.delete()
        self.create_setting(case, status_value=InsurerPaymentSetting.Status.SUSPENDED, enabled=False)
        response = self.initiate(case, key=f"{case['application'].reference}-suspended")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def _incorrect_amount_or_currency_fails_closed(self, case):
        self.create_setting(case)
        state = {
            "status": case["application"].status,
            "allowed_statuses": {case["application"].status},
            "amount": case["calculation"].final_premium,
            "currency": "KES",
            "insurer_id": case["stack"]["insurer"].id,
            "direct": True,
        }
        with self.assertRaises(PaymentError):
            initiate_payment(
                case["application"],
                case["application"].product_version,
                case["stack"]["insurer"],
                Payment.Method.BANK,
                case["calculation"].final_premium + Decimal("1.00"),
                "KES",
                f"{case['application'].reference}-wrong-amount",
                state,
                case["stack"]["customer"],
            )
        with self.assertRaises(PaymentError):
            initiate_payment(
                case["application"],
                case["application"].product_version,
                case["stack"]["insurer"],
                Payment.Method.BANK,
                case["calculation"].final_premium,
                "USD",
                f"{case['application'].reference}-wrong-currency",
                {**state, "currency": "USD"},
                case["stack"]["customer"],
            )

    def _refund_request_has_no_accounting_changes(self, case):
        self.create_setting(case)
        initiated = self.initiate(case, key=f"{case['application'].reference}-refund")
        payment_id = initiated.data["payment"]["id"]
        self.assertEqual(self.verify(case, payment_id, f"BANK-{case['application'].reference}").status_code, status.HTTP_200_OK)
        headers = {"HTTP_IDEMPOTENCY_KEY": f"refund-{case['application'].reference}"}
        first = case["stack"]["provider_client"].post(
            f"/api/v1/payments/{payment_id}/refund/",
            {"amount": "100.00", "reason": "Customer cancellation"},
            content_type="application/json",
            **headers,
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED, first.data)
        ledger_count = LedgerEntry.objects.count()
        refund_count = Refund.objects.filter(payment_id=payment_id).count()
        repeated = case["stack"]["provider_client"].post(
            f"/api/v1/payments/{payment_id}/refund/",
            {"amount": "100.00", "reason": "Customer cancellation"},
            content_type="application/json",
            **headers,
        )
        self.assertEqual(repeated.status_code, status.HTTP_201_CREATED, repeated.data)
        self.assertEqual(repeated.data["id"], first.data["id"])
        self.assertEqual(Refund.objects.filter(payment_id=payment_id).count(), refund_count)
        self.assertEqual(LedgerEntry.objects.count(), ledger_count)

    def _receipt_generated_only_after_success(self, case):
        self.create_setting(case)
        initiated = self.initiate(case, key=f"{case['application'].reference}-receipt")
        payment_id = initiated.data["payment"]["id"]
        pending_receipt = case["stack"]["customer_client"].get(f"/api/v1/payments/{payment_id}/receipt/")
        self.assertEqual(pending_receipt.status_code, status.HTTP_400_BAD_REQUEST)
        self.verify(case, payment_id, f"BANK-{case['application'].reference}")
        succeeded_receipt = case["stack"]["customer_client"].get(f"/api/v1/payments/{payment_id}/receipt/")
        self.assertEqual(succeeded_receipt.status_code, status.HTTP_200_OK, succeeded_receipt.data)
        self.assertTrue(succeeded_receipt.data["receipt_number"])
        self.assertEqual(succeeded_receipt.data["verification_evidence"]["confirmation_source"], "manual_review")

    def _insurer_acceptance_and_policy_issuance_eligibility(self, case):
        self.create_setting(case)
        initiated = self.initiate(case, key=f"{case['application'].reference}-accept")
        payment_id = initiated.data["payment"]["id"]
        self.verify(case, payment_id, f"BANK-{case['application'].reference}")
        acceptance = case["stack"]["provider_client"].post(
            f"/api/v1/payments/{payment_id}/insurer-accept/",
            {"evidence": {"insurer_reference": f"INS-{case['application'].reference}"}},
            content_type="application/json",
        )
        self.assertEqual(acceptance.status_code, status.HTTP_200_OK, acceptance.data)
        payment = Payment.objects.get(id=payment_id)
        self.assertEqual(payment.status, Payment.Status.SUCCEEDED)
        self.assertTrue(payment.verified_at)
        self.assertEqual(payment.confirmation_source, "insurer_acceptance")
        self.assertTrue(acceptance.data["issuance_evidence"]["provider_evidence"])

    def _cross_insurer_isolation(self, case):
        setting = self.create_setting(case)
        other_setting = self.create_setting(case, insurer=self.other_stack["insurer"], status_value=InsurerPaymentSetting.Status.SUSPENDED, enabled=False)
        hijack = self.initiate(case, key=f"{case['application'].reference}-hijack", extra={"payment_setting": str(other_setting.id)})
        self.assertEqual(hijack.status_code, status.HTTP_400_BAD_REQUEST)
        response = self.initiate(case, key=f"{case['application'].reference}-isolated")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        payment = Payment.objects.get(id=response.data["payment"]["id"])
        self.assertEqual(payment.insurer_id, case["stack"]["insurer"].id)
        self.assertEqual(payment.payment_setting_id, setting.id)

    def _run_journey(self, code, scenario):
        case = self.cases[code]
        getattr(self, f"_{scenario}")(case)


SCENARIOS = (
    "configured_bank_initiation",
    "configured_mpesa_initiation",
    "configured_card_initiation",
    "insurer_and_destination_are_exact",
    "pending_failed_and_succeeded_states_exact",
    "invalid_duplicate_and_delayed_callback_safe",
    "missing_unverified_or_suspended_config_fails_closed",
    "incorrect_amount_or_currency_fails_closed",
    "refund_request_has_no_accounting_changes",
    "receipt_generated_only_after_success",
    "insurer_acceptance_and_policy_issuance_eligibility",
    "cross_insurer_isolation",
)


def _make_test(code, scenario):
    def test(self):
        self._run_journey(code, scenario)

    test.__name__ = f"test_{code}_{scenario}"
    return test


for _code in STABLE_CODES:
    for _scenario in SCENARIOS:
        setattr(AllCategoryPhaseTwoJourneyTests, f"test_{_code}_{_scenario}", _make_test(_code, _scenario))
