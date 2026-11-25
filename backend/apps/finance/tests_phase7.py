import ast
from decimal import Decimal
from pathlib import Path

from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.common.tests_utils import (
    add_member,
    auth_client,
    create_multiline_policy,
    create_policy,
    make_insurer,
    make_org,
    make_product,
    make_user,
    make_vehicle,
)
from apps.finance.models import CurrencyConfig, ExchangeRate, JournalEntry, LedgerEntry, PlatformFee, Settlement
from apps.insurance.models import Policy as MotorPolicy
from apps.organizations.models import Membership
from apps.payments.models import Commission, Payment, Refund
from apps.policy_issuance.models import MultilinePolicy

PHASE7_DIR = Path(__file__).resolve().parent


class Phase7ReadOnlyStatusTests(TestCase):
    def setUp(self):
        self.customer = make_user("phase7.customer@example.com")
        self.provider = make_user("phase7.provider@example.com", role=User.Role.PROVIDER_ADMIN)
        self.other_provider = make_user("phase7.other@example.com", role=User.Role.PROVIDER_ADMIN)
        self.admin = make_user("phase7.admin@example.com", role=User.Role.ADMIN)
        self.org = make_org("Phase Seven Insurance")
        self.other_org = make_org("Other Phase Seven Insurance")
        add_member(self.provider, self.org, Membership.Role.OWNER)
        add_member(self.other_provider, self.other_org, Membership.Role.OWNER)
        self.insurer = make_insurer(self.org, "Phase Seven Insurance")
        self.other_insurer = make_insurer(self.other_org, "Other Phase Seven Insurance")
        self.product = make_product(self.insurer, code="PH7-COMP")
        self.vehicle = make_vehicle(self.customer, reg="KPH 007A")
        self.motor_policy = create_policy(self.customer, self.insurer, self.product, self.vehicle)
        self.multiline_policy = create_multiline_policy(
            self.customer, self.insurer, self.provider, sum_insured="500000.00", code="PH7-ML"
        )
        self.customer_client = auth_client(self.customer)
        self.provider_client = auth_client(self.provider)
        self.other_provider_client = auth_client(self.other_provider)
        self.admin_client = auth_client(self.admin)
        self.urls = [
            "/api/v1/finance/phase7/cash-policy-status/",
            "/api/v1/finance/phase7/summary/",
            "/api/v1/finance/phase7/configuration-status/",
        ]

    @staticmethod
    def snapshot():
        return {
            "journal_entries": JournalEntry.objects.count(),
            "ledger_entries": LedgerEntry.objects.count(),
            "settlements": Settlement.objects.count(),
            "payments": Payment.objects.count(),
            "refunds": Refund.objects.count(),
            "commissions": Commission.objects.count(),
            "multiline_policies": MultilinePolicy.objects.count(),
            "motor_policies": MotorPolicy.objects.count(),
            "currency_configs": CurrencyConfig.objects.count(),
            "exchange_rates": ExchangeRate.objects.count(),
            "platform_fees": PlatformFee.objects.count(),
        }

    def verified_payment(self, amount, currency="KES", **links):
        return Payment.objects.create(
            user=self.customer,
            purpose=Payment.Purpose.PREMIUM,
            method=Payment.Method.CARD,
            amount=Decimal(amount),
            currency=currency,
            status=Payment.Status.SUCCEEDED,
            verified_at=timezone.now(),
            receipt_number=f"RCP-{Payment.objects.count() + 1}",
            **links,
        )

    def test_endpoints_are_get_only_and_do_not_change_records(self):
        before = self.snapshot()
        for url in self.urls:
            self.assertEqual(self.customer_client.get(url).status_code, 200 if "configuration" not in url else 403)
            self.assertEqual(self.provider_client.get(url).status_code, 200 if "configuration" not in url else 403)
            self.assertEqual(self.admin_client.get(url).status_code, 200)

            for method in ["post", "put", "patch", "delete"]:
                response = self.admin_client.generic(method, url, "{}", content_type="application/json")
                self.assertEqual(response.status_code, 405, f"{method} {url}")
        self.assertEqual(self.snapshot(), before)

    def test_multiline_cash_status_matches_and_flags_amounts(self):
        payment = self.verified_payment(
            "1000.00",
            dynamic_application=self.multiline_policy.application,
            policy=None,
        )
        response = self.customer_client.get("/api/v1/finance/phase7/cash-policy-status/")
        self.assertEqual(response.status_code, 200, response.content)
        row = next(item for item in response.json() if item["policy_kind"] == "multiline")
        self.assertEqual(row["status"], "cash_matched")
        self.assertEqual(Decimal(row["cash_net"]), Decimal("1000.00"))
        self.assertEqual(row["payment_count"], 1)
        self.assertEqual(row["receipt_status"], "verified")
        self.assertIsNone(row["handoff_status"])

        self.verified_payment(
            "500.00",
            dynamic_application=self.multiline_policy.application,
            policy=None,
        )
        response = self.customer_client.get("/api/v1/finance/phase7/cash-policy-status/")
        row = next(item for item in response.json() if item["policy_id"] == str(self.multiline_policy.id))
        self.assertEqual(row["status"], "amount_mismatch")
        self.assertEqual(Decimal(row["cash_net"]), Decimal("1500.00"))
        self.assertIsNotNone(payment)

    def test_motor_policy_cash_status_uses_application_and_policy_links(self):
        premium = self.motor_policy.premium
        self.verified_payment(
            str(premium),
            application=self.motor_policy.application,
            policy=self.motor_policy,
        )
        response = self.provider_client.get("/api/v1/finance/phase7/cash-policy-status/")
        self.assertEqual(response.status_code, 200, response.content)
        row = next(item for item in response.json() if item["policy_kind"] == "motor")
        self.assertEqual(row["status"], "cash_matched")
        self.assertEqual(Decimal(row["premium_due"]), premium)

    def test_summary_and_configuration_status_are_scope_aware(self):
        summary = self.customer_client.get("/api/v1/finance/phase7/summary/")
        self.assertEqual(summary.status_code, 200, summary.content)
        data = summary.json()
        self.assertEqual(data["scope"], "customer")
        self.assertIn("accounting_notice", data)
        self.assertNotIn("premium_earned_recognized", data)

        CurrencyConfig.objects.create(country="Kenya", default_currency="KES", supported_currencies=["KES"])
        PlatformFee.objects.create(code="PF-1", name="Platform fee", amount=Decimal("10.00"), currency="KES")
        ExchangeRate.objects.create(
            from_currency="USD",
            to_currency="KES",
            rate=Decimal("130.000000"),
            effective_at=timezone.now(),
        )
        config = self.admin_client.get("/api/v1/finance/phase7/configuration-status/")
        self.assertEqual(config.status_code, 200, config.content)
        data = config.json()
        self.assertEqual(data["currency_config_count"], 1)
        self.assertEqual(data["platform_fee_count"], 1)
        self.assertEqual(data["exchange_rate_count"], 1)
        self.assertEqual(data["ledger_balance_view"], "platform_admin_only")

    def test_other_provider_cannot_see_insurer_policy_status(self):
        response = self.other_provider_client.get("/api/v1/finance/phase7/cash-policy-status/")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), [])

    def test_static_guardrail_forbids_persistence_and_posting_imports(self):
        forbidden_calls = {
            "save", "create", "update", "delete", "bulk_create", "bulk_update",
            "get_or_create", "update_or_create",
        }
        forbidden_imports = {
            "post_journal_entry", "reverse_journal_entry", "create_settlement_from_verified_payments",
            "mark_payment_settled", "reconcile_settlement",
        }
        forbidden_keys = {
            "premium_earned_recognized", "revenue", "journal", "posting",
            "account_mapping", "reclassified",
        }
        sources = {}
        for name in ["phase7_services.py", "phase7_serializers.py", "phase7_views.py"]:
            path = PHASE7_DIR / name
            sources[name] = path.read_text(encoding="utf-8")
            tree = ast.parse(sources[name])
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    self.assertNotIn(node.func.attr, forbidden_calls, f"{name}: {node.func.attr}")
                if isinstance(node, ast.ImportFrom):
                    for alias in node.names:
                        self.assertNotIn(alias.name, forbidden_imports, f"{name}: {alias.name}")
                if isinstance(node, ast.FunctionDef):
                    self.assertNotIn(node.name, {"create", "update"}, f"{name}: {node.name}")
        for name, source in sources.items():
            for key in forbidden_keys:
                self.assertNotIn(f'"{key}"', source, f"{name}: {key}")
