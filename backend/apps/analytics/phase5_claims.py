from django.db.models import Count, Q, Sum

from apps.accounts.models import User
from apps.claims.models import Claim, ClaimStatusHistory

from .filters import apply_datetime_filter
from .metric_definitions import METRIC_DEFINITIONS
from .phase5_common import (
    TERMINAL_CLAIM_STATUSES,
    avg_duration_days,
    chart,
    kpi,
    monthly_series,
    payload,
    table,
)


def _claim_qs(scope, insurer_ids, start, end, filters=None):
    filters = filters or {}
    qs = Claim.objects.all().select_related("policy", "policy__insurer", "policy__product", "customer")
    if insurer_ids is not None:
        qs = qs.filter(policy__insurer_id__in=insurer_ids)
    qs = apply_datetime_filter(qs, "created_at", start, end)
    if filters.get("status"):
        qs = qs.filter(status=filters["status"])
    if filters.get("employee"):
        qs = qs.filter(officer_id=filters["employee"])
    if filters.get("category"):
        qs = qs.filter(policy__product__category=filters["category"])
    return qs


def claims_dashboard(scope, start, end, insurer_ids=None, filters=None):
    insurer_ids = insurer_ids if insurer_ids is not None else scope.insurer_ids
    claims = _claim_qs(scope, insurer_ids, start, end, filters)
    history = ClaimStatusHistory.objects.filter(claim__in=claims)
    history = apply_datetime_filter(history, "created_at", start, end)
    duration = avg_duration_days(
        claims.filter(created_at__isnull=False),
        history,
        "claim_id",
        "created_at",
        TERMINAL_CLAIM_STATUSES,
        "created_at",
    )
    status_rows = list(claims.values("status").annotate(count=Count("id")).order_by("status"))
    category_rows = list(
        claims.values("policy__product__category")
        .annotate(count=Count("id"), approved=Count("id", filter=Q(status=Claim.Status.APPROVED)))
        .order_by("-count")
    )
    workload_rows = list(
        claims.filter(officer__isnull=False)
        .values("officer_id", "officer__email")
        .annotate(total=Count("id"), open_count=Count("id", filter=~Q(status__in=[Claim.Status.CLOSED, Claim.Status.REJECTED, Claim.Status.WITHDRAWN, Claim.Status.SETTLED])))
        .order_by("-open_count")[:15]
    )
    trend = monthly_series(claims, "created_at")
    settled_amount = claims.filter(settled_at__isnull=False).aggregate(total=Sum("settled_amount"))["total"]
    kpis = [
        kpi("claims_total", claims.count()),
        kpi("claims_new", claims.filter(status=Claim.Status.SUBMITTED).count()),
        kpi(
            "claims_under_review",
            claims.filter(
                status__in=[
                    Claim.Status.UNDER_REVIEW,
                    Claim.Status.INSPECTION_SCHEDULED,
                    Claim.Status.ASSESSMENT,
                ]
            ).count(),
        ),
        kpi("claims_awaiting_documents", claims.filter(status=Claim.Status.INFO_REQUIRED).count()),
        kpi("claims_assigned", claims.filter(officer__isnull=False).count()),
        kpi("claims_approved", claims.filter(status=Claim.Status.APPROVED).count()),
        kpi("claims_rejected", claims.filter(status=Claim.Status.REJECTED).count()),
        kpi("claims_closed", claims.filter(status=Claim.Status.CLOSED).count()),
        kpi("claims_settled", claims.filter(settled_at__isnull=False).count()),
        kpi("claims_average_processing_days", duration),
    ]
    charts = [
        chart("claims_status", "Claims by status", "bar", status_rows),
        chart("claims_category", "Claims by category", "pie", category_rows),
        chart("claims_trend", "Claims created by month", "line", trend),
        chart(
            "claims_workload",
            "Claims workload by employee",
            "bar",
            [{"label": row["officer__email"], "count": row["open_count"]} for row in workload_rows],
        ),
    ]
    tables = [
        table("status_distribution", "Claims by status", ["status", "count"], status_rows, "/claims"),
        table(
            "category_distribution",
            "Claims by category",
            ["category", "count", "approved"],
            [
                {
                    "category": row["policy__product__category"] or "Uncategorised",
                    "count": row["count"],
                    "approved": row["approved"],
                }
                for row in category_rows
            ],
        ),
        table(
            "employee_workload",
            "Claims workload by employee",
            ["email", "total", "open"],
            [{"email": row["officer__email"], "total": row["total"], "open": row["open_count"]} for row in workload_rows],
        ),
        table(
            "settlement_summary",
            "Settlement distinction",
            ["metric", "value", "definition"],
            [
                {
                    "metric": "Approved claims",
                    "value": claims.filter(status=Claim.Status.APPROVED).count(),
                    "definition": METRIC_DEFINITIONS["claims_approved"]["calculation"],
                },
                {
                    "metric": "Settled claims",
                    "value": claims.filter(settled_at__isnull=False).count(),
                    "definition": METRIC_DEFINITIONS["claims_settled"]["calculation"],
                },
                {
                    "metric": "Settled amount",
                    "value": str(settled_amount or 0),
                    "definition": "Explicit claim payout amount recorded on claims settled in the selected range; not a finance settlement entry.",
                },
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
        {"claims": "/claims"},
        {key: METRIC_DEFINITIONS[key] for key in ["claims_total", "claims_new", "claims_under_review", "claims_awaiting_documents", "claims_assigned", "claims_approved", "claims_rejected", "claims_closed", "claims_settled", "claims_average_processing_days"]},
    )
