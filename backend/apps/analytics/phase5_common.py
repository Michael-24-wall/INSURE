from datetime import timedelta
from decimal import Decimal

from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, OuterRef, Subquery
from django.utils import timezone

from .metric_definitions import METRIC_DEFINITIONS

TERMINAL_APPLICATION_STATUSES = ["approved", "rejected", "policy_issued"]
TERMINAL_CLAIM_STATUSES = ["approved", "rejected", "settled", "closed", "withdrawn"]


def _money(value):
    return str((value or Decimal("0")).quantize(Decimal("0.01")))


def kpi(key, value, label=None):
    definition = METRIC_DEFINITIONS.get(key, {})
    return {
        "key": key,
        "label": label or definition.get("label", key),
        "value": value,
        "definition": definition.get("calculation", ""),
        "source": definition.get("source", ""),
    }


def chart(key, label, chart_type, data):
    return {"key": key, "label": label, "type": chart_type, "data": data}


def table(key, label, columns, rows, drilldown=None):
    return {"key": key, "label": label, "columns": columns, "rows": rows, "drilldown": drilldown}


def payload(scope, start, end, insurer_ids, kpis, charts, tables, drilldowns=None, definitions=None):
    return {
        "meta": {
            "generated_at": timezone.now().isoformat(),
            "start": start.isoformat() if start else None,
            "end": end.isoformat() if end else None,
            "insurer_ids": insurer_ids,
            "is_admin": scope.is_admin,
        },
        "kpis": kpis,
        "charts": charts,
        "tables": tables,
        "drilldowns": drilldowns or {},
        "definitions": definitions or {},
    }


def month_key(value):
    return value.strftime("%Y-%m") if value else "unknown"


def monthly_series(queryset, date_field, count_field="count"):
    from django.db.models.functions import TruncMonth

    rows = (
        queryset.annotate(month=TruncMonth(date_field))
        .values("month")
        .annotate(count=Count("id"))
        .order_by("month")
    )
    return [{"label": month_key(row["month"]), count_field: row["count"]} for row in rows]


def avg_duration_days(base_qs, history_qs, history_relation, start_field, terminal_statuses, history_date_field="occurred_at"):
    terminal = (
        history_qs.filter(**{f"{history_relation}": OuterRef("pk"), "to_status__in": terminal_statuses})
        .order_by(history_date_field)
        .values(history_date_field)[:1]
    )
    annotated = (
        base_qs.filter(**{f"{start_field}__isnull": False})
        .annotate(terminal_at=Subquery(terminal))
        .exclude(terminal_at__isnull=True)
        .annotate(
            duration=ExpressionWrapper(
                F("terminal_at") - F(start_field), output_field=DurationField()
            )
        )
    )
    average = annotated.aggregate(value=Avg("duration"))["value"]
    return round(average.total_seconds() / 86400, 2) if average else None


def empty_payload(scope, start, end, insurer_ids, message="No records are available for this selection."):
    return payload(
        scope,
        start,
        end,
        insurer_ids,
        [kpi("customers_total", 0)],
        [],
        [table("empty", "No data", ["message"], [{"message": message}])],
    )
