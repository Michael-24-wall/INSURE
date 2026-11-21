from decimal import Decimal

from django.db.models import Count, Q, Sum

from apps.analytics.models import MarketplaceEvent
from apps.customer_attribution.models import WorkflowAttribution
from apps.insurance.models import Application, CategoryInterest, Policy, Product, QuotationRequest
from apps.payments.models import Payment

from .filters import apply_datetime_filter
from .metric_definitions import METRIC_DEFINITIONS
from .phase5_common import chart, kpi, monthly_series, payload, table


def _product_qs(scope, insurer_ids, filters=None):
    filters = filters or {}
    qs = Product.objects.alive().select_related("insurer", "line")
    if insurer_ids is not None:
        qs = qs.filter(insurer_id__in=insurer_ids)
    if filters.get("product"):
        qs = qs.filter(id=filters["product"])
    if filters.get("status"):
        qs = qs.filter(status=filters["status"])
    if filters.get("category"):
        qs = qs.filter(category=filters["category"])
    return qs


def product_breakdown(scope, start, end, insurer_ids=None, filters=None):
    insurer_ids = insurer_ids if insurer_ids is not None else scope.insurer_ids
    products = _product_qs(scope, insurer_ids, filters)
    product_ids = list(products.values_list("id", flat=True))
    events = MarketplaceEvent.objects.all()
    if insurer_ids is not None:
        events = events.filter(Q(insurer_id__in=insurer_ids) | Q(product_id__in=product_ids) | Q(deal__product_id__in=product_ids))
    events = apply_datetime_filter(events, "created_at", start, end)

    views = {
        row["product_id"]: row["count"]
        for row in events.filter(event_type=MarketplaceEvent.EventType.PRODUCT_VIEW, product_id__in=product_ids)
        .values("product_id")
        .annotate(count=Count("id"))
    }
    deal_impressions = {
        row["deal__product_id"]: row["count"]
        for row in events.filter(event_type=MarketplaceEvent.EventType.DEAL_VIEW, deal__product_id__in=product_ids)
        .values("deal__product_id")
        .annotate(count=Count("id"))
    }
    quote_rows = QuotationRequest.objects.filter(product_id__in=product_ids)
    quote_rows = apply_datetime_filter(quote_rows, "created_at", start, end)
    quotes = {
        row["product_id"]: row["count"]
        for row in quote_rows.values("product_id").annotate(count=Count("id"))
    }
    applications = Application.objects.filter(quotation__product_id__in=product_ids)
    applications = apply_datetime_filter(applications, "created_at", start, end)
    application_counts = {
        row["quotation__product_id"]: row["count"]
        for row in applications.values("quotation__product_id").annotate(count=Count("id"))
    }
    policies = Policy.objects.filter(product_id__in=product_ids)
    policies = apply_datetime_filter(policies, "issued_at", start, end)
    policy_counts = {
        row["product_id"]: row["count"]
        for row in policies.values("product_id").annotate(count=Count("id"))
    }
    premium = {
        row["product_id"]: row["total"]
        for row in policies.values("product_id").annotate(total=Sum("premium"))
    }
    category_rows = {}
    rows = []
    for product in products:
        quote_count = quotes.get(product.id, 0)
        policy_count = policy_counts.get(product.id, 0)
        conversion = round(policy_count * 100 / quote_count, 2) if quote_count else 0
        rows.append(
            {
                "id": str(product.id),
                "product": product.name,
                "status": product.status,
                "insurer": product.insurer.display_name,
                "category": product.get_category_display(),
                "views": views.get(product.id, 0),
                "deal_impressions": deal_impressions.get(product.id, 0),
                "quote_requests": quote_count,
                "applications": application_counts.get(product.id, 0),
                "policies": policy_count,
                "premium": str(premium.get(product.id) or Decimal("0")),
                "conversion_rate": conversion,
                "drilldown": f"/provider/products?product={product.id}",
            }
        )
        category = product.get_category_display()
        category_row = category_rows.setdefault(category, {"label": category, "products": 0, "applications": 0, "policies": 0})
        category_row["products"] += 1
        category_row["applications"] += application_counts.get(product.id, 0)
        category_row["policies"] += policy_count

    enquiries = events.filter(event_type=MarketplaceEvent.EventType.ENQUIRY).count()
    if insurer_ids is None:
        enquiries += apply_datetime_filter(CategoryInterest.objects.all(), "created_at", start, end).count()
    return {
        "rows": rows,
        "category_rows": list(category_rows.values()),
        "engagement_trend": monthly_series(events, "created_at"),
        "views_total": sum(views.values()),
        "deal_impressions_total": sum(deal_impressions.values()),
        "quotes_total": sum(quotes.values()),
        "applications_total": sum(application_counts.values()),
        "policies_total": sum(policy_counts.values()),
        "enquiries": enquiries,
    }


def product_dashboard(scope, start, end, insurer_ids=None, filters=None):
    insurer_ids = insurer_ids if insurer_ids is not None else scope.insurer_ids
    data = product_breakdown(scope, start, end, insurer_ids, filters)
    conversion = round(data["policies_total"] * 100 / data["quotes_total"], 2) if data["quotes_total"] else 0
    kpis = [
        kpi("product_views", data["views_total"]),
        kpi("deal_impressions", data["deal_impressions_total"]),
        kpi("customer_enquiries", data["enquiries"]),
        kpi("product_quote_requests", data["quotes_total"]),
        kpi("product_applications", data["applications_total"]),
        kpi("product_policies_issued", data["policies_total"]),
        kpi("product_conversion_rate", conversion),
    ]
    charts = [
        chart("product_engagement", "Product engagement trend", "line", data["engagement_trend"]),
        chart("category_performance", "Performance by category", "bar", data["category_rows"]),
        chart(
            "product_applications",
            "Applications by product",
            "bar",
            [{"label": row["product"], "count": row["applications"]} for row in data["rows"][:15]],
        ),
    ]
    tables = [
        table(
            "product_rows",
            "Product performance",
            ["product", "status", "insurer", "category", "views", "deal_impressions", "quote_requests", "applications", "policies", "conversion_rate"],
            data["rows"],
            "/provider/products",
        ),
        table("category_performance", "Performance by category", ["label", "products", "applications", "policies"], data["category_rows"]),
    ]
    return payload(
        scope,
        start,
        end,
        insurer_ids,
        kpis,
        charts,
        tables,
        {"products": "/provider/products", "marketplace_events": "/analytics/marketplace-events/"},
        {key: METRIC_DEFINITIONS[key] for key in ["product_views", "deal_impressions", "product_quote_requests", "product_applications", "product_policies_issued", "product_conversion_rate"]},
    )
