from .metric_definitions import REPORT_DEFINITIONS, definitions_for
from .phase5_broker import broker_performance
from .phase5_claims import claims_dashboard
from .phase5_employee import employee_dashboard
from .phase5_executive import executive_dashboard
from .phase5_finance import financial_dashboard
from .phase5_platform import platform_dashboard
from .phase5_product import product_dashboard


REPORT_TABLE_KEYS = {
    "customer_acquisition": [],
    "applications": ["status_distribution"],
    "policy_issuance": ["product_performance"],
    "broker_performance": ["broker_rows"],
    "employee_productivity": ["employee_rows"],
    "product_performance": ["product_rows"],
    "claims_operations": ["status_distribution"],
    "payment_activity": ["method_breakdown"],
    "marketplace_performance": ["organization_comparison"],
}


def _table_rows(dashboard, keys):
    lookup = {table["key"]: table for table in dashboard.get("tables", [])}
    rows = []
    for key in keys:
        table = lookup.get(key)
        if table:
            rows.extend(table["rows"])
    return rows


def _chart_rows(dashboard, key):
    for chart in dashboard.get("charts", []):
        if chart["key"] == key:
            return chart["data"]
    return []


def _columns(rows, fallback=None):
    columns = []
    for row in rows:
        for key in row.keys():
            if key not in columns:
                columns.append(key)
    return columns or list(fallback or ["message"])


def _dashboard_for(report_type, scope, start, end, insurer_ids, filters):
    return {
        "customer_acquisition": executive_dashboard,
        "applications": executive_dashboard,
        "policy_issuance": executive_dashboard,
        "broker_performance": broker_performance,
        "employee_productivity": employee_dashboard,
        "product_performance": product_dashboard,
        "claims_operations": claims_dashboard,
        "payment_activity": financial_dashboard,
        "marketplace_performance": platform_dashboard,
    }[report_type](scope, start, end, insurer_ids, filters) if report_type in {
        "broker_performance",
        "employee_productivity",
        "product_performance",
        "claims_operations",
        "payment_activity",
        "marketplace_performance",
    } else executive_dashboard(scope, start, end, insurer_ids)


def build_report(report_type, scope, start, end, insurer_ids=None, filters=None):
    definition = REPORT_DEFINITIONS.get(report_type)
    if not definition:
        return None
    dashboard = _dashboard_for(report_type, scope, start, end, insurer_ids, filters)
    if report_type == "customer_acquisition":
        rows = _chart_rows(dashboard, "acquisition_trend")
    else:
        rows = _table_rows(dashboard, REPORT_TABLE_KEYS.get(report_type, []))
    columns = _columns(rows)
    return {
        "report_type": report_type,
        "label": definition["label"],
        "description": definition["description"],
        "meta": dashboard["meta"],
        "columns": columns,
        "rows": rows,
        "kpis": dashboard["kpis"],
        "charts": dashboard["charts"],
        "definitions": definitions_for(report_type),
    }
