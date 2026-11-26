from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.common.tests_utils import (
    add_member,
    auth_client,
    create_submitted_application,
    make_insurer,
    make_org,
    make_product,
    make_user,
)
from apps.finance.models import JournalEntry
from apps.insurance.models import Policy
from apps.integrations.models import WebhookEvent
from apps.organizations.models import Membership
from apps.payments.models import InsurerPaymentSetting, Payment, Refund, Transaction
from apps.payments.services import PaymentError, verify_card_payment


class PaymentFlowTests(TestCase):
    def setUp(self):
        self.customer = make_user("payer@example.com")
        self.other_customer = make_user("nonpayer@example.com")
        self.provider = make_user("payprovider@example.com", role=User.Role.PROVIDER_ADMIN)
        self.other_provider = make_user("otherprovider@example.com", role=User.Role.PROVIDER_ADMIN)
        self.org = make_org("Payer Insurance")
        self.other_org = make_org("Other Insurance")
        add_member(self.provider, self.org, Membership.Role.OWNER)
        add_member(self.other_provider, self.other_org, Membership.Role.OWNER)
        self.insurer = make_insurer(self.org, "Payer Insurance")
        self.product = make_product(self.insurer, code="PAY-COMP", rate="5.0000")
        self.application = create_submitted_application(self.customer, self.insurer, self.product)
        self.client_auth = auth_client(self.customer)
        self.provider_client = auth_client(self.provider)

    def initiate(self, method="bank", key=None):
        headers = {}
        if key:
            headers["HTTP_IDEMPOTENCY_KEY"] = key
        return self.client_auth.post(
            "/api/v1/payments/initiate/",
            {"application": str(self.application.id), "method": method, "phone": "0712345678"},
            content_type="application/json",
            **headers,
        )

    def test_bank_payment_pending_then_manual_verification(self):
        resp = self.initiate()
        self.assertEqual(resp.status_code, 201, resp.content)
        payment = resp.json()["payment"]
        self.assertEqual(payment["status"], "pending")
        self.assertEqual(Decimal(payment["amount"]), self.application.quotation.premium)

        verify = self.provider_client.post(
            f"/api/v1/payments/{payment['id']}/verify/",
            {"provider_reference": "BANK-REF-777"},
            content_type="application/json",
        )
        self.assertEqual(verify.status_code, 200, verify.content)
        self.assertEqual(verify.json()["status"], "succeeded")
        self.assertTrue(verify.json()["receipt_number"])
        self.assertTrue(Transaction.objects.filter(payment_id=payment["id"], status="succeeded").exists())

    @override_settings(M_PESA_ALLOWED_IPS=["127.0.0.1"])
    @patch("apps.payments.services._check_direct_gateway")
    def test_unverified_mpesa_payment_never_auto_succeeds(self, _check_direct_gateway):
        InsurerPaymentSetting.objects.create(
            insurer=self.insurer, method=InsurerPaymentSetting.Method.MPESA,
            status=InsurerPaymentSetting.Status.VERIFIED, enabled=True, currency="KES",
            paybill="123456", account="POLICYREF", instructions="Pay the insurer M-Pesa paybill.",
            allowlist_documented=True, verified_by=self.provider, verified_at=timezone.now(),
        )
        resp = self.client_auth.post(
            "/api/v1/payments/direct/initiate/",
            {"application": str(self.application.id), "method": "mpesa", "phone": "0712345678"},
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY="unverified-mpesa",
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        payment = resp.json()["payment"]
        self.assertEqual(payment["status"], "pending")
        payment_id = payment["id"]
        Payment.objects.filter(pk=payment_id).update(checkout_request_id="unverified-checkout")
        callback = self.client.post(
            "/api/v1/payments/mpesa/callback/",
            {
                "Body": {
                    "stkCallback": {
                        "CheckoutRequestID": "unverified-checkout",
                        "ResultCode": 0,
                        "ResultDesc": "Success",
                        "CallbackMetadata": {"Item": [{"Name": "Amount", "Value": 1}]},
                    }
                }
            },
            content_type="application/json",
        )
        self.assertEqual(callback.status_code, 200)
        payment = Payment.objects.get(pk=payment_id)
        self.assertEqual(payment.status, Payment.Status.PENDING)
        self.assertNotEqual(payment.status, Payment.Status.SUCCEEDED)
        self.assertIsNone(payment.verified_at)
        self.assertFalse(payment.receipt_number)
        self.assertFalse(Transaction.objects.filter(payment_id=payment_id).exists())
        self.assertTrue(WebhookEvent.objects.filter(provider="mpesa").exists())

    def test_mpesa_callback_fails_closed_without_allowlist(self):
        resp = self.client.post(
            "/api/v1/payments/mpesa/callback/", {"Body": {}}, content_type="application/json"
        )
        self.assertEqual(resp.status_code, 403)

    def test_card_callback_fails_closed_without_signature_config(self):
        resp = self.client.post(
            "/api/v1/payments/card/callback/", {"data": {}}, content_type="application/json"
        )
        self.assertEqual(resp.status_code, 403)

    def test_idempotency_key_reuses_payment(self):
        first = self.initiate(key="idem-123")
        second = self.initiate(key="idem-123")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.json()["payment"]["id"], second.json()["payment"]["id"])
        self.assertEqual(Payment.objects.count(), 1)

    def test_idempotency_key_cannot_return_another_users_payment(self):
        first = self.initiate(key="shared-key")
        self.assertEqual(first.status_code, 201)
        other_application = create_submitted_application(self.other_customer, self.insurer, self.product)
        other_client = auth_client(self.other_customer)
        second = other_client.post(
            "/api/v1/payments/initiate/",
            {"application": str(other_application.id), "method": "bank"},
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY="shared-key",
        )
        self.assertEqual(second.status_code, 400)
        self.assertEqual(Payment.objects.count(), 1)

    def test_commission_amount_cannot_be_patched(self):
        resp = self.provider_client.patch(
            "/api/v1/payments/commissions/00000000-0000-0000-0000-000000000000/",
            {"amount": "999999.00"},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 405)

    def test_duplicate_premium_payment_blocked_after_success(self):
        payment = self.initiate().json()["payment"]
        self.provider_client.post(
            f"/api/v1/payments/{payment['id']}/verify/",
            {"provider_reference": "BANK-1"},
            content_type="application/json",
        )
        again = self.initiate()
        self.assertEqual(again.status_code, 400)

    def test_refund_flow_and_limits(self):
        payment = self.initiate().json()["payment"]
        self.provider_client.post(
            f"/api/v1/payments/{payment['id']}/verify/",
            {"provider_reference": "BANK-2"},
            content_type="application/json",
        )
        refund = self.provider_client.post(
            f"/api/v1/payments/{payment['id']}/refund/",
            {"amount": "1000.00", "reason": "Customer cancelled"},
            content_type="application/json",
        )
        self.assertEqual(refund.status_code, 201, refund.content)
        self.assertTrue(Refund.objects.filter(payment_id=payment["id"], status="completed").exists())
        over = self.provider_client.post(
            f"/api/v1/payments/{payment['id']}/refund/",
            {"amount": "99999999.00", "reason": "Too much"},
            content_type="application/json",
        )
        self.assertEqual(over.status_code, 400)

    def test_customer_cannot_verify_payment(self):
        payment = self.initiate().json()["payment"]
        resp = self.client_auth.post(
            f"/api/v1/payments/{payment['id']}/verify/",
            {"provider_reference": "FAKE"},
            content_type="application/json",
        )
        self.assertIn(resp.status_code, (403, 404))
        self.assertEqual(Payment.objects.get(pk=payment["id"]).status, Payment.Status.PENDING)

    def test_other_provider_cannot_verify(self):
        payment = self.initiate().json()["payment"]
        other = auth_client(self.other_provider)
        resp = other.post(
            f"/api/v1/payments/{payment['id']}/verify/",
            {"provider_reference": "X"},
            content_type="application/json",
        )
        self.assertIn(resp.status_code, (403, 404))

    def test_customer_cannot_initiate_for_other_application(self):
        client = auth_client(self.other_customer)
        resp = client.post(
            "/api/v1/payments/initiate/",
            {"application": str(self.application.id), "method": "bank"},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 404)

    def test_receipt_only_after_success(self):
        payment = self.initiate().json()["payment"]
        before = self.client_auth.get(f"/api/v1/payments/{payment['id']}/receipt/")
        self.assertEqual(before.status_code, 400)
        self.provider_client.post(
            f"/api/v1/payments/{payment['id']}/verify/",
            {"provider_reference": "BANK-3"},
            content_type="application/json",
        )
        after = self.client_auth.get(f"/api/v1/payments/{payment['id']}/receipt/")
        self.assertEqual(after.status_code, 200)
        self.assertIn("receipt_number", after.json())


class PaymentAutomationTests(TestCase):
    def setUp(self):
        self.customer = make_user("autopay@example.com")
        self.org = make_org("Auto Insurer")
        self.insurer = make_insurer(self.org, "Auto Insurer")
        self.product = make_product(self.insurer, code="AUTO-COMP")
        self.application = create_submitted_application(self.customer, self.insurer, self.product)

    def test_card_payment_requires_gateway(self):
        resp = auth_client(self.customer).post(
            "/api/v1/payments/initiate/",
            {"application": str(self.application.id), "method": "card"},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)

    def test_timeout_stale_bank_payment(self):
        payment = Payment.objects.create(
            user=self.customer,
            purpose=Payment.Purpose.PREMIUM,
            application=self.application,
            amount=self.application.quotation.premium,
            method=Payment.Method.BANK,
            status=Payment.Status.PENDING,
        )
        Payment.objects.filter(pk=payment.pk).update(created_at=timezone.now() - timedelta(days=10))

        from apps.payments.tasks import timeout_stale_payments

        failed = timeout_stale_payments()
        self.assertGreaterEqual(failed, 1)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.FAILED)

    @override_settings(M_PESA_ALLOWED_IPS=["1.2.3.4"])
    def test_mpesa_callback_rejects_non_allowlisted_ip(self):
        resp = self.client.post(
            "/api/v1/payments/mpesa/callback/",
            {"Body": {"stkCallback": {"CheckoutRequestID": "x", "ResultCode": 0}}},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 403)

    @override_settings(M_PESA_ALLOWED_IPS=["127.0.0.1"])
    def test_mpesa_callback_accepts_allowlisted_ip(self):
        resp = self.client.post(
            "/api/v1/payments/mpesa/callback/",
            {"Body": {"stkCallback": {"CheckoutRequestID": "x", "ResultCode": 0}}},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)

    @override_settings(M_PESA_ALLOWED_IPS=["10.0.0.5"], M_PESA_TRUST_FORWARDED_FOR=False)
    def test_mpesa_callback_rejects_spoofed_forwarded_for(self):
        resp = self.client.post(
            "/api/v1/payments/mpesa/callback/",
            {"Body": {"stkCallback": {"CheckoutRequestID": "x", "ResultCode": 0}}},
            content_type="application/json",
            HTTP_X_FORWARDED_FOR="10.0.0.5",
        )
        self.assertEqual(resp.status_code, 403)

    @override_settings(M_PESA_ALLOWED_IPS=["10.0.0.5"], M_PESA_TRUST_FORWARDED_FOR=True)
    def test_mpesa_callback_accepts_trusted_proxy_forwarded_for(self):
        resp = self.client.post(
            "/api/v1/payments/mpesa/callback/",
            {"Body": {"stkCallback": {"CheckoutRequestID": "x", "ResultCode": 0}}},
            content_type="application/json",
            HTTP_X_FORWARDED_FOR="10.0.0.5",
        )
        self.assertEqual(resp.status_code, 200)

    @override_settings(FLW_WEBHOOK_HASH="test-webhook-secret")
    def test_card_callback_rejects_invalid_or_missing_signature(self):
        payload = {"data": {"tx_ref": "card-ref-1", "status": "successful"}}
        missing = self.client.post(
            "/api/v1/payments/card/callback/", payload, content_type="application/json"
        )
        wrong = self.client.post(
            "/api/v1/payments/card/callback/",
            payload,
            content_type="application/json",
            HTTP_VERIF_HASH="wrong-secret",
        )
        self.assertEqual(missing.status_code, 403)
        self.assertEqual(wrong.status_code, 403)
        self.assertFalse(WebhookEvent.objects.filter(provider="flutterwave").exists())

    @override_settings(FLW_WEBHOOK_HASH="test-webhook-secret")
    def test_card_callback_accepts_valid_signature_and_is_idempotent(self):
        payload = {"data": {"tx_ref": "card-ref-2", "status": "successful"}}
        for _ in range(2):
            resp = self.client.post(
                "/api/v1/payments/card/callback/",
                payload,
                content_type="application/json",
                HTTP_VERIF_HASH="test-webhook-secret",
            )
            self.assertEqual(resp.status_code, 200)
        self.assertEqual(
            WebhookEvent.objects.filter(provider="flutterwave", event_id="card:card-ref-2").count(), 1
        )

    @override_settings(
        M_PESA_CONSUMER_KEY="test-key",
        M_PESA_CONSUMER_SECRET="test-secret",
        M_PESA_SHORTCODE="123456",
        M_PESA_PASSKEY="test-passkey",
        M_PESA_ALLOWED_IPS=["127.0.0.1"],
    )
    @patch("apps.payments.services.MpesaDarajaClient.query")
    def test_stk_callback_rejects_query_amount_mismatch(self, query):
        query.return_value = {"ResultCode": "0", "Amount": 1, "MpesaReceiptNumber": "REC-1"}
        payment = Payment.objects.create(
            user=self.customer,
            purpose=Payment.Purpose.PREMIUM,
            application=self.application,
            amount=self.application.quotation.premium,
            method=Payment.Method.MPESA,
            status=Payment.Status.PROCESSING,
            checkout_request_id="checkout-amount-mismatch",
        )
        resp = self.client.post(
            "/api/v1/payments/mpesa/callback/",
            {
                "Body": {
                    "stkCallback": {
                        "CheckoutRequestID": payment.checkout_request_id,
                        "ResultCode": 0,
                        "ResultDesc": "Success",
                        "CallbackMetadata": {"Item": [{"Name": "Amount", "Value": str(payment.amount)}]},
                    }
                }
            },
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        payment.refresh_from_db()
        self.assertNotEqual(payment.status, Payment.Status.SUCCEEDED)
        self.assertTrue(WebhookEvent.objects.filter(provider="mpesa", error__icontains="amount").exists())

    @override_settings(
        M_PESA_CONSUMER_KEY="test-key",
        M_PESA_CONSUMER_SECRET="test-secret",
        M_PESA_SHORTCODE="123456",
        M_PESA_PASSKEY="test-passkey",
        M_PESA_ALLOWED_IPS=["127.0.0.1"],
    )
    @patch("apps.payments.services.MpesaDarajaClient.query")
    def test_stk_callback_success_marks_payment_without_issuing_policy(self, query):
        payment = Payment.objects.create(
            user=self.customer,
            purpose=Payment.Purpose.PREMIUM,
            application=self.application,
            amount=self.application.quotation.premium,
            method=Payment.Method.MPESA,
            status=Payment.Status.PROCESSING,
            checkout_request_id="checkout-policy-boundary",
        )
        query.return_value = {
            "ResultCode": "0",
            "Amount": str(payment.amount),
            "MpesaReceiptNumber": "REC-POLICY",
        }
        resp = self.client.post(
            "/api/v1/payments/mpesa/callback/",
            {
                "Body": {
                    "stkCallback": {
                        "CheckoutRequestID": payment.checkout_request_id,
                        "ResultCode": 0,
                        "ResultDesc": "Success",
                        "CallbackMetadata": {"Item": [{"Name": "Amount", "Value": str(payment.amount)}]},
                    }
                }
            },
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.SUCCEEDED)
        self.assertEqual(Policy.objects.filter(application=self.application).count(), 0)

    @override_settings(FLW_WEBHOOK_HASH="test-webhook-secret", FLW_SECRET_KEY="test-secret")
    @patch("apps.payments.services.FlutterwaveCardGateway.verify")
    def test_card_callback_success_marks_payment_without_issuing_policy(self, verify):
        verify.return_value = {
            "data": {
                "status": "successful",
                "amount": str(self.application.quotation.premium),
                "currency": "KES",
                "flw_ref": "FLW-POLICY",
            }
        }
        payment = Payment.objects.create(
            user=self.customer,
            purpose=Payment.Purpose.PREMIUM,
            application=self.application,
            amount=self.application.quotation.premium,
            method=Payment.Method.CARD,
            status=Payment.Status.PROCESSING,
            reference="card-policy-ref",
        )
        resp = self.client.post(
            "/api/v1/payments/card/callback/",
            {"data": {"tx_ref": payment.reference, "status": "successful"}},
            content_type="application/json",
            HTTP_VERIF_HASH="test-webhook-secret",
        )
        self.assertEqual(resp.status_code, 200)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.SUCCEEDED)
        self.assertEqual(Policy.objects.filter(application=self.application).count(), 0)

    @override_settings(FLW_SECRET_KEY="test-secret")
    @patch("apps.payments.services.FlutterwaveCardGateway.verify")
    def test_card_verification_rejects_amount_mismatch(self, verify):
        verify.return_value = {
            "data": {"status": "successful", "amount": 1, "currency": "KES", "flw_ref": "FLW-1"}
        }
        payment = Payment.objects.create(
            user=self.customer,
            purpose=Payment.Purpose.PREMIUM,
            application=self.application,
            amount=self.application.quotation.premium,
            method=Payment.Method.CARD,
            status=Payment.Status.PROCESSING,
        )
        with self.assertRaises(PaymentError):
            verify_card_payment(payment.id)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PROCESSING)


@override_settings(
    M_PESA_CONSUMER_KEY="",
    M_PESA_CONSUMER_SECRET="",
    M_PESA_SHORTCODE="",
    M_PESA_PASSKEY="",
    FLW_SECRET_KEY="",
)
class DirectInsurerPaymentTests(TestCase):
    def setUp(self):
        self.customer = make_user("directpayer@example.com")
        self.provider = make_user("directprovider@example.com", role=User.Role.PROVIDER_ADMIN)
        self.other_provider = make_user("otherdirectprovider@example.com", role=User.Role.PROVIDER_ADMIN)
        self.admin = make_user("directadmin@example.com", role=User.Role.ADMIN)
        self.org = make_org("Direct Insurer")
        self.other_org = make_org("Other Direct Insurer")
        add_member(self.provider, self.org, Membership.Role.OWNER)
        add_member(self.other_provider, self.other_org, Membership.Role.OWNER)
        self.insurer = make_insurer(self.org, "Direct Insurer")
        self.other_insurer = make_insurer(self.other_org, "Other Direct Insurer")
        self.product = make_product(self.insurer, code="DIRECT-COMP")
        self.application = create_submitted_application(self.customer, self.insurer, self.product)
        self.customer_client = auth_client(self.customer)
        self.provider_client = auth_client(self.provider)
        self.other_provider_client = auth_client(self.other_provider)
        self.admin_client = auth_client(self.admin)

    def setting_payload(self, method="bank", **overrides):
        payload = {
            "insurer": str(self.insurer.id),
            "method": method,
            "enabled": True,
            "currency": "KES",
            "instructions": "Pay at the insurer counter using your payment reference.",
            "secret_reference": "insurer-vault-ref-1",
        }
        if method == "bank":
            payload.update(bank="Direct Bank", account="1234567890")
        elif method == "mpesa":
            payload.update(paybill="123456", account="POLICYREF", allowlist_documented=True)
        elif method == "card":
            payload.update(
                checkout_url="https://pay.example.com/direct",
                account="MERCHANT-1",
                allowlist_documented=True,
            )
        payload.update(overrides)
        return payload

    def make_setting(self, method="bank", insurer=None, status=InsurerPaymentSetting.Status.UNVERIFIED, enabled=True, **overrides):
        payload = self.setting_payload(method, **overrides)
        payload["insurer"] = insurer or self.insurer
        payload["status"] = status
        payload["enabled"] = enabled
        return InsurerPaymentSetting.objects.create(**payload)

    def response_items(self, response):
        data = response.json()
        return data.get("results", data) if isinstance(data, dict) else data

    def verify_setting(self, setting, client=None):
        return (client or self.admin_client).post(
            f"/api/v1/payments/admin/insurer-settings/{setting.pk}/verify/",
            {"reviewer": str(self.admin.id)},
            content_type="application/json",
        )

    def direct_initiate(self, method="bank", key="direct-key", extra=None, client=None):
        data = {"application": str(self.application.id), "method": method}
        data.update(extra or {})
        return (client or self.customer_client).post(
            "/api/v1/payments/direct/initiate/",
            data,
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=key,
        )

    def test_provider_can_crud_own_insurer_settings(self):
        resp = self.provider_client.post(
            "/api/v1/payments/insurer-settings/", self.setting_payload(), content_type="application/json"
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        body = resp.json()
        self.assertEqual(body["status"], "unverified")
        self.assertEqual(body["insurer"], str(self.insurer.id))
        setting = InsurerPaymentSetting.objects.get(pk=body["id"])

        InsurerPaymentSetting.objects.filter(pk=setting.pk).update(
            status=InsurerPaymentSetting.Status.VERIFIED,
            verified_by=self.admin,
            verified_at=timezone.now(),
        )
        listed = self.provider_client.get("/api/v1/payments/insurer-settings/")
        self.assertEqual(listed.status_code, 200)
        self.assertIn(str(setting.pk), [item["id"] for item in self.response_items(listed)])

        detail = self.provider_client.get(f"/api/v1/payments/insurer-settings/{setting.pk}/")
        self.assertEqual(detail.status_code, 200)

        patched = self.provider_client.patch(
            f"/api/v1/payments/insurer-settings/{setting.pk}/",
            {"enabled": False},
            content_type="application/json",
        )
        self.assertEqual(patched.status_code, 200, patched.content)
        setting.refresh_from_db()
        self.assertFalse(setting.enabled)
        self.assertEqual(setting.status, InsurerPaymentSetting.Status.UNVERIFIED)
        self.assertIsNone(setting.verified_by)
        self.assertIsNone(setting.verified_at)

        deleted = self.provider_client.delete(f"/api/v1/payments/insurer-settings/{setting.pk}/")
        self.assertEqual(deleted.status_code, 204)
        self.assertFalse(InsurerPaymentSetting.objects.filter(pk=setting.pk).exists())

    def test_provider_cannot_access_other_insurer_settings(self):
        other = self.make_setting(insurer=self.other_insurer)

        listed = self.provider_client.get("/api/v1/payments/insurer-settings/")
        self.assertEqual(listed.status_code, 200)
        self.assertNotIn(str(other.pk), [item["id"] for item in self.response_items(listed)])

        detail = self.provider_client.get(f"/api/v1/payments/insurer-settings/{other.pk}/")
        self.assertEqual(detail.status_code, 404)

        create = self.provider_client.post(
            "/api/v1/payments/insurer-settings/",
            self.setting_payload(
                method="mpesa", insurer=str(self.other_insurer.id),
                paybill="654321", account="OTHER-REF", allowlist_documented=True,
            ),
            content_type="application/json",
        )
        self.assertEqual(create.status_code, 403, create.content)

        patched = self.provider_client.patch(
            f"/api/v1/payments/insurer-settings/{other.pk}/",
            {"enabled": False},
            content_type="application/json",
        )
        self.assertEqual(patched.status_code, 404)

        deleted = self.provider_client.delete(f"/api/v1/payments/insurer-settings/{other.pk}/")
        self.assertEqual(deleted.status_code, 404)

    def test_platform_review_actions_and_audit(self):
        setting = self.make_setting(status=InsurerPaymentSetting.Status.UNVERIFIED)

        provider_list = self.provider_client.get("/api/v1/payments/admin/insurer-settings/")
        self.assertEqual(provider_list.status_code, 403)

        missing_reviewer = self.admin_client.post(
            f"/api/v1/payments/admin/insurer-settings/{setting.pk}/verify/",
            {},
            content_type="application/json",
        )
        self.assertEqual(missing_reviewer.status_code, 400)

        wrong_reviewer = self.admin_client.post(
            f"/api/v1/payments/admin/insurer-settings/{setting.pk}/verify/",
            {"reviewer": str(self.provider.id)},
            content_type="application/json",
        )
        self.assertEqual(wrong_reviewer.status_code, 400)

        verified = self.verify_setting(setting)
        self.assertEqual(verified.status_code, 200, verified.content)
        setting.refresh_from_db()
        self.assertEqual(setting.status, InsurerPaymentSetting.Status.VERIFIED)
        self.assertEqual(setting.verified_by_id, self.admin.id)
        self.assertTrue(AuditLog.objects.filter(
            action="insurer_payment_setting.verified", entity_id=str(setting.pk)
        ).exists())

        suspended = self.admin_client.post(
            f"/api/v1/payments/admin/insurer-settings/{setting.pk}/suspend/",
            {"reviewer": str(self.admin.id)},
            content_type="application/json",
        )
        self.assertEqual(suspended.status_code, 200, suspended.content)
        setting.refresh_from_db()
        self.assertEqual(setting.status, InsurerPaymentSetting.Status.SUSPENDED)
        self.assertFalse(setting.enabled)
        self.assertIsNone(setting.verified_at)
        self.assertTrue(AuditLog.objects.filter(
            action="insurer_payment_setting.suspended", entity_id=str(setting.pk)
        ).exists())

        activated = self.admin_client.post(
            f"/api/v1/payments/admin/insurer-settings/{setting.pk}/activate/",
            {"reviewer": str(self.admin.id)},
            content_type="application/json",
        )
        self.assertEqual(activated.status_code, 200, activated.content)
        setting.refresh_from_db()
        self.assertEqual(setting.status, InsurerPaymentSetting.Status.VERIFIED)
        self.assertTrue(setting.enabled)
        self.assertTrue(AuditLog.objects.filter(
            action="insurer_payment_setting.activated", entity_id=str(setting.pk)
        ).exists())

        incomplete = self.make_setting(
            method="card", status=InsurerPaymentSetting.Status.UNVERIFIED,
            account="", secret_reference="ref-1",
        )
        incomplete_verify = self.verify_setting(incomplete)
        self.assertEqual(incomplete_verify.status_code, 400)

        mpesa = self.make_setting(method="mpesa", status=InsurerPaymentSetting.Status.UNVERIFIED, allowlist_documented=False)
        mpesa_verify = self.verify_setting(mpesa)
        self.assertEqual(mpesa_verify.status_code, 400)

    def test_customer_discovers_only_enabled_verified_methods(self):
        visible = self.make_setting()
        self.verify_setting(visible)
        self.make_setting(method="mpesa", status=InsurerPaymentSetting.Status.UNVERIFIED)
        self.make_setting(method="card", status=InsurerPaymentSetting.Status.VERIFIED, enabled=False)
        self.make_setting(insurer=self.other_insurer)

        resp = self.customer_client.get(
            f"/api/v1/payments/direct/methods/?insurer={self.insurer.id}"
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual([item["method"] for item in resp.json()], ["bank"])
        self.assertEqual(resp.json()[0]["currency"], "KES")
        self.assertIn("instructions", resp.json()[0])
        allowed = {"method", "currency", "paybill", "bank", "account", "checkout_url", "instructions"}
        self.assertTrue(set(resp.json()[0]).issubset(allowed))
        self.assertNotIn("secret_reference", str(resp.json()))
        self.assertNotIn("callback_url_hint", str(resp.json()))

        unknown = self.customer_client.get(
            "/api/v1/payments/direct/methods/?insurer=00000000-0000-0000-0000-000000000000"
        )
        self.assertEqual(unknown.status_code, 200)
        self.assertEqual(unknown.json(), [])

        self.insurer.is_active = False
        self.insurer.save(update_fields=["is_active"])
        inactive = self.customer_client.get(
            f"/api/v1/payments/direct/methods/?insurer={self.insurer.id}"
        )
        self.assertEqual(inactive.json(), [])

        missing = self.customer_client.get("/api/v1/payments/direct/methods/")
        self.assertEqual(missing.status_code, 400)

    def test_direct_bank_initiation_creates_payment_with_insurer_metadata(self):
        setting = self.make_setting()
        self.verify_setting(setting)
        journals_before = JournalEntry.objects.count()

        resp = self.direct_initiate(key="direct-bank-1")
        self.assertEqual(resp.status_code, 201, resp.content)
        body = resp.json()["payment"]
        self.assertEqual(body["status"], "pending")
        self.assertTrue(body["direct_to_insurer"])
        self.assertEqual(body["insurer"], str(self.insurer.id))
        self.assertEqual(body["insurer_name"], self.insurer.display_name)

        payment = Payment.objects.get(pk=body["id"])
        self.assertEqual(payment.insurer_id, self.insurer.id)
        self.assertEqual(payment.payment_setting_id, setting.pk)
        metadata = payment.metadata
        self.assertTrue(metadata["direct_to_insurer"])
        self.assertEqual(metadata["insurer_id"], str(self.insurer.id))
        self.assertEqual(metadata["payment_setting_id"], str(setting.pk))
        self.assertEqual(metadata["destination"]["bank"], "Direct Bank")
        self.assertEqual(metadata["destination"]["instructions"], setting.instructions)
        self.assertNotIn("secret_reference", metadata)
        self.assertNotIn("callback_url_hint", metadata)
        self.assertNotIn("allowlist_documented", metadata)
        self.assertEqual(JournalEntry.objects.count(), journals_before)
        self.assertFalse(JournalEntry.objects.filter(payment=payment).exists())

    def test_missing_or_unverified_setting_fails_without_payment(self):
        self.assertEqual(self.direct_initiate(key="missing-setting").status_code, 400)

        setting = self.make_setting(status=InsurerPaymentSetting.Status.UNVERIFIED)
        self.assertEqual(self.direct_initiate(key="unverified-setting").status_code, 400)

        setting.status = InsurerPaymentSetting.Status.VERIFIED
        setting.enabled = False
        setting.save(update_fields=["status", "enabled"])
        self.assertEqual(self.direct_initiate(key="disabled-setting").status_code, 400)
        self.assertEqual(Payment.objects.count(), 0)

    def test_cross_insurer_tampering_is_rejected(self):
        foreign = self.make_setting(insurer=self.other_insurer)
        self.verify_setting(foreign)

        tampered = self.direct_initiate(
            key="tampered",
            extra={
                "insurer": str(self.other_insurer.id),
                "payment_setting": str(foreign.pk),
                "metadata": {"direct_to_insurer": False},
            },
        )
        self.assertEqual(tampered.status_code, 400)

        wrong_insurer = self.direct_initiate(key="wrong-insurer")
        self.assertEqual(wrong_insurer.status_code, 400)
        self.assertEqual(Payment.objects.count(), 0)

    def test_idempotency_reuse_and_reuse_for_different_payment_fails(self):
        setting = self.make_setting()
        self.verify_setting(setting)

        first = self.direct_initiate(key="direct-idem")
        second = self.direct_initiate(key="direct-idem")
        self.assertEqual(first.status_code, 201, first.content)
        self.assertEqual(second.status_code, 200, second.content)
        self.assertEqual(first.json()["payment"]["id"], second.json()["payment"]["id"])
        self.assertEqual(Payment.objects.count(), 1)

        other_application = create_submitted_application(
            self.customer, self.insurer, self.product, vehicle=self.application.vehicle
        )
        reused = self.customer_client.post(
            "/api/v1/payments/direct/initiate/",
            {"application": str(other_application.id), "method": "bank"},
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY="direct-idem",
        )
        self.assertEqual(reused.status_code, 400)
        self.assertEqual(Payment.objects.count(), 1)

    def test_no_secrets_accepted_or_exposed(self):
        bad_fields = self.provider_client.post(
            "/api/v1/payments/insurer-settings/",
            {**self.setting_payload(), "consumer_secret": "raw-secret"},
            content_type="application/json",
        )
        self.assertEqual(bad_fields.status_code, 400)

        bad_value = self.provider_client.post(
            "/api/v1/payments/insurer-settings/",
            self.setting_payload(secret_reference="sk_live_abcdefgh1234"),
            content_type="application/json",
        )
        self.assertEqual(bad_value.status_code, 400)

        bad_claim = self.provider_client.post(
            "/api/v1/payments/insurer-settings/",
            self.setting_payload(instructions="Platform verified account"),
            content_type="application/json",
        )
        self.assertEqual(bad_claim.status_code, 400)

        bad_regulatory_claim = self.provider_client.post(
            "/api/v1/payments/insurer-settings/",
            self.setting_payload(instructions="Regulatory approved destination"),
            content_type="application/json",
        )
        self.assertEqual(bad_regulatory_claim.status_code, 400)
        self.assertEqual(InsurerPaymentSetting.objects.count(), 0)

        created = self.provider_client.post(
            "/api/v1/payments/insurer-settings/", self.setting_payload(), content_type="application/json"
        )
        self.assertEqual(created.status_code, 201, created.content)
        self.assertNotIn("consumer_secret", str(created.json()))
        self.assertNotIn("sk_live_", str(created.json()))

        admin_list = self.admin_client.get("/api/v1/payments/admin/insurer-settings/")
        self.assertNotIn("consumer_secret", str(admin_list.json()))
        self.assertNotIn("passkey", str(admin_list.json()))

        self.verify_setting(InsurerPaymentSetting.objects.get(pk=created.json()["id"]))
        methods = self.customer_client.get(
            f"/api/v1/payments/direct/methods/?insurer={self.insurer.id}"
        )
        self.assertNotIn("secret_reference", str(methods.json()))
        self.assertNotIn("callback_url_hint", str(methods.json()))

    def test_mpesa_fails_closed_without_gateway(self):
        setting = self.make_setting(method="mpesa")
        self.verify_setting(setting)

        closed = self.direct_initiate(method="mpesa", key="mpesa-closed")
        self.assertEqual(closed.status_code, 400)
        self.assertEqual(Payment.objects.count(), 0)

    @override_settings(
        M_PESA_CONSUMER_KEY="test-key",
        M_PESA_CONSUMER_SECRET="test-secret",
        M_PESA_SHORTCODE="123456",
        M_PESA_PASSKEY="test-passkey",
    )
    @patch("apps.payments.services.MpesaDarajaClient.stk_push")
    def test_mpesa_reuses_gateway_when_configured(self, stk_push):
        setting = self.make_setting(method="mpesa")
        self.verify_setting(setting)
        stk_push.return_value = {"CheckoutRequestID": "checkout-direct", "MerchantRequestID": "merchant-direct"}

        opened = self.direct_initiate(
            method="mpesa", key="mpesa-open", extra={"phone": "0712345678"}
        )
        self.assertEqual(opened.status_code, 201, opened.content)
        payment = Payment.objects.get(pk=opened.json()["payment"]["id"])
        self.assertEqual(payment.status, Payment.Status.PROCESSING)
        self.assertEqual(payment.payment_setting_id, setting.pk)
        self.assertEqual(payment.metadata["gateway"], "daraja")
        self.assertTrue(payment.metadata["direct_to_insurer"])
        self.assertEqual(payment.metadata["destination"]["paybill"], "123456")
        self.assertNotIn("secret_reference", payment.metadata)
        stk_push.assert_called_once()

    def test_card_fails_closed_without_gateway(self):
        setting = self.make_setting(method="card")
        self.verify_setting(setting)

        closed = self.direct_initiate(method="card", key="card-closed")
        self.assertEqual(closed.status_code, 400)
        self.assertEqual(Payment.objects.count(), 0)

    @override_settings(FLW_SECRET_KEY="test-secret")
    @patch("apps.payments.services.FlutterwaveCardGateway.initiate")
    def test_card_reuses_gateway_when_configured(self, initiate):
        setting = self.make_setting(method="card")
        self.verify_setting(setting)
        initiate.return_value = "https://pay.example.com/checkout"

        opened = self.direct_initiate(method="card", key="card-open")
        self.assertEqual(opened.status_code, 201, opened.content)
        payment = Payment.objects.get(pk=opened.json()["payment"]["id"])
        self.assertEqual(payment.status, Payment.Status.PROCESSING)
        self.assertEqual(payment.payment_setting_id, setting.pk)
        self.assertEqual(payment.metadata["gateway"], "flutterwave")
        self.assertTrue(payment.metadata["direct_to_insurer"])
        self.assertEqual(payment.metadata["destination"]["checkout_url"], "https://pay.example.com/direct")
        self.assertNotIn("secret_reference", payment.metadata)
        initiate.assert_called_once()

    def test_direct_bank_initiation_from_dynamic_application(self):
        from apps.dynamic_quotation.models import (
            DynamicApplication,
            DynamicQuotation,
            PremiumCalculation,
            QuestionnaireSchema,
        )
        from apps.product_catalog.models import CategoryProfile, InsuranceProduct, ProductVersion

        setting = self.make_setting()
        self.verify_setting(setting)
        profile = CategoryProfile.objects.get(stable_code="motor")
        product = InsuranceProduct.objects.create(
            insurer=self.insurer,
            category_profile=profile,
            name="Direct Dynamic Product",
            code="DIRECT-DYN",
            status=InsuranceProduct.Status.PUBLISHED,
            is_active=True,
        )
        version = ProductVersion.objects.create(
            product=product, version_number=1, status="approved", snapshot={}
        )
        schema = QuestionnaireSchema.objects.create(
            insurer=self.insurer,
            product=product,
            category_profile=profile,
            version=1,
            status="approved",
            definition={
                "title": "Direct questionnaire",
                "version": 1,
                "groups": [
                    {
                        "key": "basics",
                        "label": "Basics",
                        "questions": [
                            {"key": "full_name", "label": "Full name", "type": "text", "required": True}
                        ],
                    }
                ],
            },
        )
        quotation = DynamicQuotation.objects.create(
            customer=self.customer,
            category_profile=profile,
            insurer=self.insurer,
            product=product,
            product_version=version,
            questionnaire_schema=schema,
            status=DynamicQuotation.Status.QUOTED,
            currency="KES",
            answers={"full_name": self.customer.full_name or self.customer.email},
            submitted_at=timezone.now(),
        )
        calculation = PremiumCalculation.objects.create(
            quotation=quotation,
            insurer=self.insurer,
            product_version=version,
            strategy="fixed_premium",
            currency="KES",
            base_premium=Decimal("2500.00"),
            final_premium=Decimal("2500.00"),
        )
        application = DynamicApplication.objects.create(
            quotation=quotation,
            customer=self.customer,
            insurer=self.insurer,
            product=product,
            product_version=version,
            premium_calculation=calculation,
            status=DynamicApplication.Status.APPROVED,
            submitted_at=timezone.now(),
        )

        resp = self.customer_client.post(
            "/api/v1/payments/direct/initiate/",
            {"dynamic_application": str(application.id), "method": "bank"},
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY="direct-dynamic-1",
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        payment = Payment.objects.get(pk=resp.json()["payment"]["id"])
        self.assertEqual(payment.dynamic_application_id, application.id)
        self.assertEqual(payment.insurer_id, self.insurer.id)
        self.assertEqual(payment.payment_setting_id, setting.pk)
        self.assertTrue(payment.metadata["direct_to_insurer"])
