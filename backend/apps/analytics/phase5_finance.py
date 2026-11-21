from decimal import Decimal

from django.db.models import Count, Q, Sum

from apps.finance.models import LedgerEntry
from apps.insurance.models import Insurer
from apps.payments.models import Commission, Payment, Refund

from .filters import apply_datetime_filter
from .metric_definitions import METRIC_DEFINITIONS
from .phase5_common import chart, kpi, monthly_series, payload, table


FINAL_PAYMENT_STATUSES = [Payment.Status.SUCCEEDED, Payment.Status.SETTLED]


def _payment_qs(scope, insurer_ids, start, end, filters=None):
    filters = filters or {}
    qs = Payment.objects.all().select_related(
        "application", "application__quotation", "policy", "claim", "claim__policy"
    )
    if insurer_ids is not None:
        qs = qs.filter(
            Q(application__quotation__insurer_id__in=insurer_ids)
            | Q(policy__insurer_id__in=insurer_ids)
            | Q(claim__policy__insurer_id__in=insurer_ids)
        )
    qs = apply_datetime_filter(qs, "created_at", start, end)
    if filters.get("status"):
        qs = qs.filter(status=filters["status"])
    if filters.get("method"):
        qs = qs.filter(method=filters["method"])
    if filters.get("purpose"):
        qs = qs.filter(purpose=filters["purpose"])
    if filters.get("insurer"):
        qs = qs.filter(
            Q(application__quotation__insurer_id=filters["insurer"])
            | Q(policy__insurer_id=filters["insurer"])
            | Q(claim__policy__insurer_id=filters["insurer"])
        )
    return qs


def _insurer_name_map():
    return {str(insurer.id): insurer.display_name for insurer in Insurer.objects.all()}


def financial_dashboard(scope, start, end, insurer_ids=None, filters=None):
    insurer_ids = insurer_ids if insurer_ids is not None else scope.insurer_ids
    payments = _payment_qs(scope, insurer_ids, start, end, filters)
    received = payments.filter(status__in=FINAL_PAYMENT_STATUSES)
    verified = payments.filter(status__in=FINAL_PAYMENT_STATUSES, verified_at__isnull=False)
    verified_in_range = apply_datetime_filter(verified, "verified_at", start, end)
    pending = payments.filter(status__in=[Payment.Status.PENDING, Payment.Status.PROCESSING])
    failed = payments.filter(status=Payment.Status.FAILED)
    premium_qs = verified_in_range.filter(purpose=Payment.Purpose.PREMIUM)
    refunds = Refund.objects.filter(status=Refund.Status.COMPLETED)
    if insurer_ids is not None:
        refunds = refunds.filter(
            Q(payment__application__quotation__insurer_id__in=insurer_ids)
            | Q(payment__policy__insurer_id__in=insurer_ids)
            | Q(payment__claim__policy__insurer_id__in=insurer_ids)
        )
    refunds = apply_datetime_filter(refunds, "completed_at", start, end)

    commissions = Commission.objects.all()
    if insurer_ids is not None:
        commissions = commissions.filter(
            Q(organization__insurer_profile__id__in=insurer_ids) | Q(policy__insurer_id__in=insurer_ids)
        )
    commissions = apply_datetime_filter(commissions, "created_at", start, end)
    commission_rows = list(
        commissions.values("status").annotate(count=Count("id"), amount=Sum("amount")).order_by("status")
    )

    method_rows = list(
        received.values("method").annotate(count=Count("id"), amount=Sum("amount")).order_by("method")
    )
    insurer_names = _insurer_name_map()
    insurer_rows_map = {}
    category_rows_map = {}
    for payment in verified_in_range.select_related("application__quotation__product", "policy__product", "claim__policy__product"):
        insurer = None
        product = None
        if payment.application_id and payment.application.quotation_id:
            insurer = payment.application.quotation.insurer_id
            product = payment.application.quotation.product
        elif payment.policy_id:
            insurer = payment.policy.insurer_id
            product = payment.policy.product
        elif payment.claim_id:
            insurer = payment.claim.policy.insurer_id
            product = payment.claim.policy.product
        insurer_key = str(insurer) if insurer else "unknown"
        insurer_row = insurer_rows_map.setdefault(
            insurer_key,
            {"insurer": insurer_names.get(insurer_key, "Unknown insurer"), "count": 0, "amount": Decimal("0")},
        )
        insurer_row["count"] += 1
        insurer_row["amount"] += payment.amount or Decimal("0")
        category = product.get_category_display() if product else "Uncategorised"
        category_row = category_rows_map.setdefault(
            category, {"category": category, "count": 0, "amount": Decimal("0")}
        )
        category_row["count"] += 1
        category_row["amount"] += payment.amount or Decimal("0")
    insurer_rows = sorted(insurer_rows_map.values(), key=lambda row: -row["amount"])
    category_rows = sorted(category_rows_map.values(), key=lambda row: -row["amount"])

    ledger_rows = []
    ledger_note = "Ledger balances are platform-admin only to preserve accounting controls."
    if scope.is_admin:
        entries = LedgerEntry.objects.filter(
            journal_entry__status="posted", journal_entry__reversal_of__isnull=True
        )
        ledger_rows = list(
            entries.values("account__code", "account__name", "direction")
            .annotate(amount=Sum("amount"))
            .order_by("account__code", "direction")
        )
        ledger_note = "Posted, non-reversed ledger entries by account and direction; snapshot, not date-filtered."

    trend = monthly_series(verified_in_range, "verified_at")
    received_total = received.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    verified_total = verified_in_range.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    premium_total = premium_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    refund_total = refunds.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    kpis = [
        kpi("payments_received", str(received_total)),
        kpi("payments_verified", str(verified_total)),
        kpi("payments_pending", pending.count()),
        kpi("payments_failed", failed.count()),
        kpi("refunds", str(refund_total)),
        kpi("premiums_collected", str(premium_total)),
        kpi("commissions", len(commissions)),
    ]
    charts = [
        chart("payment_trend", "Verified payment trend", "line", trend),
        chart("payment_methods", "Payment method breakdown", "bar", method_rows),
        chart("payments_by_insurer", "Payment activity by insurer", "bar", insurer_rows),
        chart("payments_by_category", "Payment activity by category", "bar", category_rows),
    ]
    tables = [
        table(
            "method_breakdown",
            "Payment method breakdown",
            ["method", "count", "amount"],
            [{"method": row["method"], "count": row["count"], "amount": str(row["amount"] or Decimal("0"))} for row in method_rows],
        ),
        table(
            "insurer_activity",
            "Payment activity by insurer",
            ["insurer", "count", "amount"],
            [{"insurer": row["insurer"], "count": row["count"], "amount": str(row["amount"])} for row in insurer_rows],
        ),
        table(
            "category_activity",
            "Payment activity by category",
            ["category", "count", "amount"],
            [{"category": row["category"], "count": row["count"], "amount": str(row["amount"])} for row in category_rows],
        ),
        table(
            "commission_records",
            "Existing commission records",
            ["status", "count", "amount"],
            [{"status": row["status"], "count": row["count"], "amount": str(row["amount"] or Decimal("0"))} for row in commission_rows],
        ),
        table(
            "ledger_balances",
            "Existing ledger balances",
            ["account_code", "account", "direction", "amount"],
            [
                {
                    "account_code": row["account__code"],
                    "account": row["account__name"],
                    "direction": row["direction"],
                    "amount": str(row["amount"] or Decimal("0")),
                }
                for row in ledger_rows
            ],
        ),
        table(
            "accounting_notice",
            "Accounting treatment notice",
            ["topic", "statement"],
            [
                {
                    "topic": "Revenue recognition",
                    "statement": "Payment collection and premium collection are cash-record metrics only. They are not recognized as earned revenue.",
                },
                {
                    "topic": "Settlement",
                    "statement": "Claim payouts, payment settlement status and finance insurer settlement records are distinct and are not combined.",
                },
                {
                    "topic": "Commissions",
                    "statement": "Only existing commission records are displayed; no accrual or payout is created by this report.",
                },
                {"topic": "Ledger", "statement": ledger_note},
            ],
        ),
    ]
    return payload(
        scope,
        start,
        end,
        insurer_ids,
        kpis,
        charts,
        tables,
        {"payments": "/provider/payments", "commissions": "/agent/commissions"},
        {key: METRIC_DEFINITIONS[key] for key in ["payments_received", "payments_verified", "payments_pending", "payments_failed", "refunds", "premiums_collected", "commissions", "ledger_balances"]},
    )
