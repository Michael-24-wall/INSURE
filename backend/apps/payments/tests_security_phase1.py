from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.common.tests_utils import add_member, auth_client, create_submitted_application, make_insurer, make_org, make_product, make_user
from apps.common.utils import client_ip
from apps.integrations.models import WebhookEvent
from apps.insurance.models import Application
from apps.organizations.models import Membership
from apps.payments.models import InsurerPaymentSetting, Payment, Refund, Transaction
from apps.payments.services import complete_payment, create_refund, fail_payment


class FakeRequest:
    def __init__(self, meta):
        self.META = meta


class Phase1SecurityTests(TestCase):
    def setUp(self):
        self.customer = make_user("phase1-customer@example.com")
        self.provider = make_user("phase1-provider@example.com", role=User.Role.PROVIDER_ADMIN)
        self.admin = make_user("phase1-admin@example.com", role=User.Role.ADMIN)
        self.org = make_org("Phase1 Insurer")
        add_member(self.provider, self.org, Membership.Role.OWNER)
        self.insurer = make_insurer(self.org, "Phase1 Insurer")
        self.product = make_product(self.insurer, code="PHASE1-COMP")
        self.application = create_submitted_application(self.customer, self.insurer, self.product)
        self.customer_client = auth_client(self.customer)
        self.admin_client = auth_client(self.admin)

    @override_settings(TRUSTED_PROXY_CIDRS=[])
    def test_client_ip_ignores_forwarded_for_from_untrusted_peer(self):
        request = FakeRequest(
            {"REMOTE_ADDR": "203.0.113.10", "HTTP_X_FORWARDED_FOR": "198.51.100.9"}
        )
        self.assertEqual(client_ip(request), "203.0.113.10")

    @override_settings(TRUSTED_PROXY_CIDRS=["203.0.113.0/24"])
    def test_client_ip_uses_forwarded_for_from_trusted_proxy(self):
        request = FakeRequest(
            {"REMOTE_ADDR": "203.0.113.10", "HTTP_X_FORWARDED_FOR": "198.51.100.9, 10.0.0.4"}
        )
        self.assertEqual(client_ip(request), "198.51.100.9")

    @override_settings(DEBUG=True, M_PESA_ALLOWED_IPS=[])
    def test_mpesa_callback_fails_closed_even_when_debug_is_enabled(self):
        response = self.client.post(
            "/api/v1/payments/mpesa/callback/", {"Body": {}}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 403)

    @override_settings(DEBUG=True, FLW_WEBHOOK_HASH="")
    def test_card_callback_fails_closed_even_when_debug_is_enabled(self):
        response = self.client.post(
            "/api/v1/payments/card/callback/", {"data": {}}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 403)

    @override_settings(
        M_PESA_CONSUMER_KEY="test-key",
        M_PESA_CONSUMER_SECRET="test-secret",
        M_PESA_SHORTCODE="123456",
        M_PESA_PASSKEY="test-passkey",
        M_PESA_ALLOWED_IPS=["127.0.0.1"],
    )
    @patch("apps.payments.services.MpesaDarajaClient.query")
    def test_mpesa_callback_never_claims_signature_validity(self, query):
        payment = Payment.objects.create(
            user=self.customer,
            purpose=Payment.Purpose.PREMIUM,
            application=self.application,
            amount=self.application.quotation.premium,
            method=Payment.Method.MPESA,
            status=Payment.Status.PROCESSING,
            checkout_request_id="phase1-checkout",
        )
        query.return_value = {
            "ResultCode": "0",
            "Amount": str(payment.amount),
            "MpesaReceiptNumber": "MPESA-PHASE1",
        }
        response = self.client.post(
            "/api/v1/payments/mpesa/callback/",
            {
                "Body": {
                    "stkCallback": {
                        "CheckoutRequestID": payment.checkout_request_id,
                        "ResultCode": 0,
                        "ResultDesc": "Success",
                        "CallbackMetadata": {
                            "Item": [{"Name": "Amount", "Value": str(payment.amount)}]
                        },
                    }
                }
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        event = WebhookEvent.objects.get(provider="mpesa", event_id__startswith="phase1-checkout")
        self.assertFalse(event.signature_valid)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.SUCCEEDED)
        self.assertEqual(payment.confirmation_source, "daraja_query")
        self.assertIsNotNone(payment.reconciled_at)

    @override_settings(FLW_WEBHOOK_HASH="phase1-hash", FLW_SECRET_KEY="phase1-secret")
    @patch("apps.payments.services.FlutterwaveCardGateway.verify")
    def test_card_callback_marks_hash_verified_event(self, verify):
        payment = Payment.objects.create(
            user=self.customer,
            purpose=Payment.Purpose.PREMIUM,
            application=self.application,
            amount=self.application.quotation.premium,
            method=Payment.Method.CARD,
            status=Payment.Status.PROCESSING,
            reference="phase1-card",
        )
        verify.return_value = {
            "data": {
                "status": "successful",
                "amount": str(payment.amount),
                "currency": "KES",
                "flw_ref": "FLW-PHASE1",
            }
        }
        response = self.client.post(
            "/api/v1/payments/card/callback/",
            {"data": {"tx_ref": payment.reference, "status": "successful"}},
            content_type="application/json",
            HTTP_VERIF_HASH="phase1-hash",
        )
        self.assertEqual(response.status_code, 200)
        event = WebhookEvent.objects.get(provider="flutterwave", event_id="card:phase1-card")
        self.assertTrue(event.signature_valid)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.SUCCEEDED)
        self.assertEqual(payment.confirmation_source, "flutterwave_verify")

    def test_failure_callback_is_idempotent(self):
        payment = Payment.objects.create(
            user=self.customer,
            purpose=Payment.Purpose.PREMIUM,
            application=self.application,
            amount=self.application.quotation.premium,
            method=Payment.Method.BANK,
            status=Payment.Status.PROCESSING,
        )
        fail_payment(payment.id, "first failure")
        fail_payment(payment.id, "duplicate failure")
        self.assertEqual(
            Transaction.objects.filter(
                payment=payment,
                type=Transaction.Type.CHARGE,
                status=Transaction.Status.FAILED,
            ).count(),
            1,
        )

    def test_refund_idempotency_key_reuses_the_same_refund(self):
        payment = Payment.objects.create(
            user=self.customer,
            purpose=Payment.Purpose.PREMIUM,
            application=self.application,
            amount=Decimal("1000.00"),
            method=Payment.Method.BANK,
            status=Payment.Status.SUCCEEDED,
            verified_at=timezone.now(),
        )
        first = create_refund(
            payment, Decimal("250.00"), "duplicate-safe", self.provider, idempotency_key="phase1-refund"
        )
        second = create_refund(
            payment, Decimal("250.00"), "duplicate-safe", self.provider, idempotency_key="phase1-refund"
        )
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Refund.objects.filter(payment=payment).count(), 1)

    def test_manual_verification_records_confirmation_and_reconciliation_source(self):
        payment = Payment.objects.create(
            user=self.customer,
            purpose=Payment.Purpose.PREMIUM,
            application=self.application,
            amount=self.application.quotation.premium,
            method=Payment.Method.BANK,
            status=Payment.Status.PROCESSING,
        )
        complete_payment(
            payment.id,
            provider_reference="BANK-PHASE1",
            raw={"notes": "manual check", "manual": True},
            actor=self.provider,
            confirmation_source="manual_review",
            reconciliation_reference="BANK-PHASE1",
            reconciliation_source="manual_review",
        )
        payment.refresh_from_db()
        self.assertEqual(payment.confirmation_source, "manual_review")
        self.assertEqual(payment.reconciliation_reference, "BANK-PHASE1")
        self.assertEqual(payment.reconciliation_source, "manual_review")
        self.assertIsNotNone(payment.reconciled_at)

    def test_direct_payment_records_product_and_destination_snapshot(self):
        InsurerPaymentSetting.objects.create(
            insurer=self.insurer,
            method=InsurerPaymentSetting.Method.BANK,
            status=InsurerPaymentSetting.Status.VERIFIED,
            enabled=True,
            currency="KES",
            bank="Phase1 Bank",
            account="1234567890",
            instructions="Pay at the insurer counter using your payment reference.",
            callback_auth_reference="phase1-callback-guidance",
            callback_ip_allowlist=["203.0.113.0/24"],
        )
        response = self.customer_client.post(
            "/api/v1/payments/direct/initiate/",
            {"application": str(self.application.id), "method": "bank"},
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY="phase1-direct",
        )
        self.assertEqual(response.status_code, 201, response.content)
        payment = Payment.objects.get(id=response.json()["payment"]["id"])
        self.assertEqual(payment.legacy_product_id, self.application.quotation.product_id)
        self.assertEqual(payment.destination_snapshot["method"], "bank")
        self.assertEqual(payment.destination_snapshot["account"], "1234567890")

    def test_platform_admin_cannot_issue_policy_without_verified_payment(self):
        self.application.status = Application.Status.APPROVED
        self.application.reviewed_by = self.provider
        self.application.reviewed_at = timezone.now()
        self.application.save(update_fields=["status", "reviewed_by", "reviewed_at"])
        response = self.admin_client.post(
            f"/api/v1/applications/{self.application.id}/issue-policy/",
            {"provider_reference": "POLICY-PHASE1"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("payment", str(response.data))
