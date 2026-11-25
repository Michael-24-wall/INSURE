from decimal import Decimal

from django.conf import settings
from django.db.models import Q, Sum

from apps.accounts.models import User
from apps.common.models import is_platform_admin, user_org_ids
from apps.common.scoping import user_insurer_ids
from apps.insurance.models import Policy
from apps.payments.models import Payment, Refund
from apps.policy_issuance.services import scoped_policies

from .models import CurrencyConfig, ExchangeRate, PlatformFee

ACCOUNTING_NOTICE = (
    "Cash status only. Verified payments are collections, not recognized income. "
    "Settlement and claim records remain status-only and do not represent completed accounting entries."
)

FINAL_PAYMENT_STATUSES = [Payment.Status.SUCCEEDED, Payment.Status.SETTLED]


def _verified_premiums(*conditions):
    query = Q(purpose=Payment.Purpose.PREMIUM)
    query &= Q(status__in=FINAL_PAYMENT_STATUSES)
    query &= Q(verified_at__isnull=False)
    for condition in conditions:
        query &= condition
    return Payment.objects.filter(query).select_related("user").order_by("-verified_at")


def _cash_totals(payments):
    payment_ids = [payment.id for payment in payments]
    cash = sum((payment.amount for payment in payments), Decimal("0.00"))
    refunds = Refund.objects.filter(payment_id__in=payment_ids, status=Refund.Status.COMPLETED).aggregate(
        total=Sum("amount")
    )["total"] or Decimal("0.00")
    return cash, refunds, cash - refunds


def _status(expected_currency, payments, cash_net, premium_due):
    if not payments:
        return "payment_missing"
    if any(payment.currency != expected_currency for payment in payments):
        return "currency_mismatch"
    if cash_net < 0:
        return "refunds_exceed_cash"
    if cash_net != premium_due:
        return "amount_mismatch"
    return "cash_matched"


def _multiline_rows(user):
    rows = []
    for policy in scoped_policies(user):
        payments = list(
            _verified_premiums(
                Q(dynamic_application_id=policy.application_id) | Q(pk=policy.payment_id)
            )
        )
        cash, refunds, cash_net = _cash_totals(payments)
        handoff = policy.handoff
        rows.append(
            {
                "policy_id": str(policy.id),
                "policy_number": policy.policy_number,
                "policy_kind": "multiline",
                "category_code": policy.category_code,
                "insurer_name": policy.insurer.display_name,
                "customer_name": policy.customer.full_name,
                "premium_due": policy.premium,
                "currency": policy.currency,
                "cash_confirmed": cash,
                "refunds_completed": refunds,
                "cash_net": cash_net,
                "payment_count": len(payments),
                "receipt_status": "verified" if payments else "missing",
                "receipt_number": payments[0].receipt_number if payments else "",
                "verified_at": payments[0].verified_at if payments else None,
                "handoff_status": handoff.status if handoff else None,
                "status": _status(policy.currency, payments, cash_net, policy.premium),
            }
        )
    return rows


def _motor_rows(user):
    queryset = Policy.objects.select_related("application", "customer", "insurer")
    if is_platform_admin(user):
        queryset = queryset.all()
    elif user.role == User.Role.CUSTOMER:
        queryset = queryset.filter(customer=user)
    else:
        queryset = queryset.filter(insurer_id__in=user_insurer_ids(user))

    rows = []
    for policy in queryset:
        payments = list(
            _verified_premiums(
                Q(application_id=policy.application_id) | Q(policy_id=policy.id)
            )
        )
        default_currency = getattr(settings, "DEFAULT_CURRENCY", "KES")
        expected_currency = payments[0].currency if payments else default_currency
        cash, refunds, cash_net = _cash_totals(payments)
        rows.append(
            {
                "policy_id": str(policy.id),
                "policy_number": policy.policy_number,
                "policy_kind": "motor",
                "category_code": "motor",
                "insurer_name": policy.insurer.display_name,
                "customer_name": policy.customer.full_name,
                "premium_due": policy.premium,
                "currency": expected_currency,
                "cash_confirmed": cash,
                "refunds_completed": refunds,
                "cash_net": cash_net,
                "payment_count": len(payments),
                "receipt_status": "verified" if payments else "missing",
                "receipt_number": payments[0].receipt_number if payments else "",
                "verified_at": payments[0].verified_at if payments else None,
                "handoff_status": None,
                "status": _status(expected_currency, payments, cash_net, policy.premium),
            }
        )
    return rows


def cash_policy_rows(user):
    return sorted(
        _multiline_rows(user) + _motor_rows(user),
        key=lambda row: (row["policy_kind"], row["policy_number"]),
    )


def scope_label(user):
    if is_platform_admin(user):
        return "platform"
    if user.role == User.Role.CUSTOMER:
        return "customer"
    return "insurer" if user_insurer_ids(user) or user_org_ids(user) else "restricted"


def cash_policy_summary(user):
    rows = cash_policy_rows(user)
    statuses = {row["status"] for row in rows}
    return {
        "accounting_notice": ACCOUNTING_NOTICE,
        "scope": scope_label(user),
        "policy_count": len(rows),
        "multiline_policy_count": sum(row["policy_kind"] == "multiline" for row in rows),
        "motor_policy_count": sum(row["policy_kind"] == "motor" for row in rows),
        "cash_matched": sum(row["status"] == "cash_matched" for row in rows),
        "amount_mismatch": sum(row["status"] == "amount_mismatch" for row in rows),
        "currency_mismatch": sum(row["status"] == "currency_mismatch" for row in rows),
        "payment_missing": sum(row["status"] == "payment_missing" for row in rows),
        "refunds_exceed_cash": sum(row["status"] == "refunds_exceed_cash" for row in rows),
        "cash_confirmed_total": sum((row["cash_confirmed"] for row in rows), Decimal("0.00")),
        "cash_net_total": sum((row["cash_net"] for row in rows), Decimal("0.00")),
        "statuses": sorted(statuses),
    }


def configuration_status():
    return {
        "accounting_notice": ACCOUNTING_NOTICE,
        "currency_config_count": CurrencyConfig.objects.count(),
        "exchange_rate_count": ExchangeRate.objects.count(),
        "platform_fee_count": PlatformFee.objects.count(),
        "currencies": list(CurrencyConfig.objects.order_by("country").values("country", "default_currency", "supported_currencies")),
        "platform_fees": list(PlatformFee.objects.order_by("code").values("code", "name", "amount", "currency", "is_active")),
        "exchange_rates": list(
            ExchangeRate.objects.order_by("-effective_at").values("from_currency", "to_currency", "rate", "effective_at")[:50]
        ),
        "ledger_balance_view": "platform_admin_only",
    }
