from django.db.models import Count, Q

from apps.broker_network.models import BrokerProfile, InsurerBrokerAppointment
from apps.customer_attribution.models import CustomerAttribution, CustomerReferral, WorkflowAttribution
from apps.insurance.models import Insurer, Policy, Quotation, QuotationRequest

from .filters import apply_datetime_filter
from .metric_definitions import METRIC_DEFINITIONS
from .phase5_common import chart, kpi, monthly_series, payload, table


def _scoped_broker_ids(scope, insurer_ids, filters=None):
    filters = filters or {}
    if scope.broker_id:
        requested = filters.get("broker")
        if requested and str(requested) != str(scope.broker_id):
            return []
        return [scope.broker_id]
    referrals = CustomerReferral.objects.all()
    workflows = WorkflowAttribution.objects.filter(broker__isnull=False)
    appointments = InsurerBrokerAppointment.objects.all()
    if insurer_ids is not None:
        referrals = referrals.filter(insurer_id__in=insurer_ids)
        workflows = workflows.filter(Q(insurer_id__in=insurer_ids) | Q(application__quotation__insurer_id__in=insurer_ids))
        appointments = appointments.filter(insurer_id__in=insurer_ids)
    ids = set(referrals.values_list("broker_id", flat=True))
    ids.update(workflows.values_list("broker_id", flat=True))
    ids.update(appointments.values_list("broker_id", flat=True))
    if filters.get("broker"):
        requested = str(filters["broker"])
        return [requested] if requested in ids else []
    return sorted(ids)


def broker_performance(scope, start, end, insurer_ids=None, filters=None):
    insurer_ids = insurer_ids if insurer_ids is not None else scope.insurer_ids
    filters = filters or {}
    broker_ids = _scoped_broker_ids(scope, insurer_ids, filters)
    brokers = BrokerProfile.objects.filter(id__in=broker_ids).select_related("user").order_by("display_name")
    referrals = CustomerReferral.objects.filter(broker_id__in=broker_ids)
    if insurer_ids is not None:
        referrals = referrals.filter(insurer_id__in=insurer_ids)
    referrals = apply_datetime_filter(referrals, "attributed_at", start, end)

    workflows = WorkflowAttribution.objects.filter(broker_id__in=broker_ids)
    if insurer_ids is not None:
        workflows = workflows.filter(
            Q(insurer_id__in=insurer_ids)
            | Q(quotation_request__insurer_id__in=insurer_ids)
            | Q(application__quotation__insurer_id__in=insurer_ids)
        )
    workflows = apply_datetime_filter(workflows, "created_at", start, end)

    quote_requests = QuotationRequest.objects.filter(attribution_record__in=workflows, attribution_record__broker__isnull=False)
    quote_requests = apply_datetime_filter(quote_requests, "created_at", start, end)
    quotations = Quotation.objects.filter(request__attribution_record__in=workflows)
    quotations = apply_datetime_filter(quotations, "created_at", start, end)
    applications = workflows.filter(application__isnull=False).select_related(
        "application", "application__quotation", "application__quotation__product"
    )
    application_ids = list(applications.values_list("application_id", flat=True))
    policies = Policy.objects.filter(application_id__in=application_ids)
    policies = apply_datetime_filter(policies, "issued_at", start, end)

    referral_counts = {
        row["broker_id"]: row["count"] for row in referrals.values("broker_id").annotate(count=Count("id"))
    }
    registered_counts = {
        row["broker_id"]: row["count"]
        for row in referrals.values("broker_id").annotate(count=Count("customer_id", distinct=True))
    }
    quote_counts = {
        row["broker_id"]: row["count"]
        for row in workflows.filter(quotation_request__isnull=False).values("broker_id").annotate(count=Count("id"))
    }
    quotation_counts = {
        row["request__attribution_record__broker_id"]: row["count"]
        for row in quotations.values("request__attribution_record__broker_id").annotate(count=Count("id"))
    }
    application_counts = {
        row["broker_id"]: row["count"]
        for row in applications.values("broker_id").annotate(count=Count("application_id"))
    }
    policy_counts = {
        row["application__attribution_record__broker_id"]: row["count"]
        for row in policies.values("application__attribution_record__broker_id").annotate(count=Count("id"))
    }

    rows = []
    for broker in brokers:
        referrals_count = referral_counts.get(broker.id, 0)
        policies_count = policy_counts.get(broker.id, 0)
        rows.append(
            {
                "id": str(broker.id),
                "broker": broker.display_name,
                "broker_number": broker.broker_number,
                "status": broker.status,
                "referrals": referrals_count,
                "registered_customers": registered_counts.get(broker.id, 0),
                "quotation_requests": quote_counts.get(broker.id, 0),
                "quotations": quotation_counts.get(broker.id, 0),
                "applications": application_counts.get(broker.id, 0),
                "policies": policies_count,
                "conversion_rate": round(policies_count * 100 / referrals_count, 2) if referrals_count else 0,
                "drilldown": f"/broker/analytics?broker={broker.id}",
            }
        )

    insurer_names = {
        str(insurer.id): insurer.display_name
        for insurer in Insurer.objects.filter(
            id__in=list(referrals.values_list("insurer_id", flat=True))
            + list(policies.values_list("insurer_id", flat=True))
        )
    }
    referral_by_insurer = {
        str(row["insurer_id"]): row["count"]
        for row in referrals.values("insurer_id").annotate(count=Count("id"))
    }
    application_by_insurer = {
        str(row["application__quotation__insurer_id"]): row["count"]
        for row in applications.values("application__quotation__insurer_id").annotate(count=Count("id"))
    }
    policy_by_insurer = {
        str(row["insurer_id"]): row["count"]
        for row in policies.values("insurer_id").annotate(count=Count("id"))
    }
    insurer_ids_for_rows = set(str(value) for value in referral_by_insurer if value)
    insurer_ids_for_rows.update(key for key in application_by_insurer if key)
    insurer_ids_for_rows.update(key for key in policy_by_insurer if key)
    insurer_rows = [
        {
            "insurer": insurer_names.get(insurer_id, "Unknown insurer"),
            "referrals": referral_by_insurer.get(insurer_id, 0),
            "applications": application_by_insurer.get(insurer_id, 0),
            "policies": policy_by_insurer.get(insurer_id, 0),
        }
        for insurer_id in sorted(insurer_ids_for_rows)
    ]
    insurer_rows.sort(key=lambda item: (-item["referrals"], item["insurer"]))
    category_rows = {}
    for policy in policies.select_related("product"):
        category = policy.product.get_category_display() if policy.product_id else "Uncategorised"
        row = category_rows.setdefault(category, {"label": category, "applications": 0, "policies": 0})
        row["policies"] += 1
    for application in applications:
        product = application.application.quotation.product if application.application_id and application.application.quotation_id else None
        category = product.get_category_display() if product else "Uncategorised"
        row = category_rows.setdefault(category, {"label": category, "applications": 0, "policies": 0})
        row["applications"] += 1

    progress_rows = [
        {"label": status.replace("_", " ").title(), "count": count}
        for status, count in __status_counts(applications).items()
    ]
    referral_trend = monthly_series(referrals, "attributed_at")
    policy_trend = {row["label"]: row["count"] for row in monthly_series(policies, "issued_at")}
    trend = [
        {"label": row["label"], "referrals": row["count"], "policies": policy_trend.get(row["label"], 0)}
        for row in referral_trend
    ]
    if not trend:
        trend = [
            {"label": row["label"], "referrals": 0, "policies": row["count"]}
            for row in monthly_series(policies, "issued_at")
        ]

    totals = {
        "referrals": sum(row["referrals"] for row in rows),
        "registered_customers": sum(row["registered_customers"] for row in rows),
        "quotation_requests": sum(row["quotation_requests"] for row in rows),
        "quotations": sum(row["quotations"] for row in rows),
        "applications": sum(row["applications"] for row in rows),
        "policies": sum(row["policies"] for row in rows),
    }
    conversion = round(totals["policies"] * 100 / totals["referrals"], 2) if totals["referrals"] else 0
    kpis = [
        kpi("broker_referrals", totals["referrals"]),
        kpi("broker_registered_customers", totals["registered_customers"]),
        kpi("broker_quotations", totals["quotations"]),
        kpi("broker_applications", totals["applications"]),
        kpi("broker_policies_issued", totals["policies"]),
        kpi("broker_conversion_rate", conversion),
    ]
    charts = [
        chart("broker_performance", "Broker funnel", "bar", rows),
        chart("broker_trend", "Referral and policy trend", "line", trend),
        chart("broker_progress", "Application progress", "bar", progress_rows),
        chart("broker_insurer", "Performance by insurer", "bar", insurer_rows),
    ]
    tables = [
        table(
            "broker_rows",
            "Broker performance",
            ["broker", "referrals", "registered_customers", "quotation_requests", "quotations", "applications", "policies", "conversion_rate"],
            rows,
        ),
        table("insurer_performance", "Performance by insurer", ["insurer", "referrals", "applications", "policies"], insurer_rows),
        table("category_performance", "Performance by category", ["label", "applications", "policies"], list(category_rows.values())),
        table("processing_progress", "Application processing progress", ["label", "count"], progress_rows),
    ]
    return payload(
        scope,
        start,
        end,
        insurer_ids,
        kpis,
        charts,
        tables,
        {"referrals": "/broker/referrals", "applications": "/provider/applications"},
        {key: METRIC_DEFINITIONS[key] for key in ["broker_referrals", "broker_registered_customers", "broker_quotations", "broker_applications", "broker_policies_issued", "broker_conversion_rate"]},
    )


def __status_counts(workflows):
    counts = {}
    for workflow in workflows.values("application__status"):
        status = workflow["application__status"] or "unknown"
        counts[status] = counts.get(status, 0) + 1
    return counts
