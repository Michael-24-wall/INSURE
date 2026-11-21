from uuid import UUID

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import HttpResponse
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .filters import parse_date_range, selected_insurer_ids
from .metric_definitions import REPORT_DEFINITIONS
from .phase5_broker import broker_performance
from .phase5_claims import claims_dashboard
from .phase5_employee import employee_dashboard
from .phase5_executive import executive_dashboard
from .phase5_exports import build_export
from .phase5_finance import financial_dashboard
from .phase5_platform import platform_dashboard
from .phase5_product import product_dashboard
from .phase5_reports import build_report
from .scope import (
    broker_scope,
    claims_scope,
    employee_scope,
    executive_scope,
    finance_scope,
    platform_scope,
    product_scope,
    scope_for_report,
)


DASHBOARD_SCOPES = {
    "executive": executive_scope,
    "finance": finance_scope,
    "claims": claims_scope,
    "product": product_scope,
    "broker": broker_scope,
    "employee": employee_scope,
    "platform": platform_scope,
}

DASHBOARD_SERVICES = {
    "executive": executive_dashboard,
    "finance": financial_dashboard,
    "claims": claims_dashboard,
    "product": product_dashboard,
    "broker": broker_performance,
    "employee": employee_dashboard,
    "platform": platform_dashboard,
}

UUID_FILTERS = {"employee", "product", "broker"}


def _scope_for(user, key):
    try:
        return DASHBOARD_SCOPES[key](user)
    except DjangoPermissionDenied as exc:
        raise PermissionDenied(str(exc)) from exc


def _report_scope(user, report_type):
    try:
        return scope_for_report(user, report_type)
    except DjangoPermissionDenied as exc:
        raise PermissionDenied(str(exc)) from exc


def _filters(params):
    result = {}
    for key in ["employee", "role", "department", "status", "product", "category", "method", "purpose", "broker"]:
        value = params.get(key)
        if not value:
            continue
        if key in UUID_FILTERS:
            try:
                value = str(UUID(value))
            except (TypeError, ValueError):
                raise ValidationError({key: f"Use a valid {key} id."})
        result[key] = value
    return result


class Phase5DashboardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, dashboard_type):
        if dashboard_type not in DASHBOARD_SERVICES:
            raise ValidationError({"dashboard_type": "Unknown dashboard type."})
        start, end = parse_date_range(request.query_params)
        scope = _scope_for(request.user, dashboard_type)
        insurer_ids = selected_insurer_ids(request.query_params, scope)
        params = _filters(request.query_params)
        service = DASHBOARD_SERVICES[dashboard_type]
        if dashboard_type == "executive":
            data = service(scope, start, end, insurer_ids)
        else:
            data = service(scope, start, end, insurer_ids, params)
        return Response(data)


class Phase5ReportListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(
            [
                {
                    "report_type": key,
                    "label": value["label"],
                    "description": value["description"],
                    "metrics": value["metrics"],
                }
                for key, value in REPORT_DEFINITIONS.items()
            ]
        )


class _Phase5ReportBase(APIView):
    permission_classes = [IsAuthenticated]

    def _report(self, request, report_type):
        if report_type not in REPORT_DEFINITIONS:
            raise ValidationError({"report_type": "Unknown report type."})
        start, end = parse_date_range(request.query_params)
        scope = _report_scope(request.user, report_type)
        insurer_ids = selected_insurer_ids(request.query_params, scope)
        report = build_report(report_type, scope, start, end, insurer_ids, _filters(request.query_params))
        if report is None:
            raise ValidationError({"report_type": "Unknown report type."})
        return report


class Phase5ReportView(_Phase5ReportBase):
    def get(self, request, report_type):
        return Response(self._report(request, report_type))


class Phase5ReportExportView(_Phase5ReportBase):
    def get(self, request, report_type):
        export_format = request.query_params.get("export_format", "csv").lower()
        report = self._report(request, report_type)
        exported = build_export(report, export_format)
        if exported is None:
            raise ValidationError({"export_format": "Use csv, xlsx or pdf."})
        filename, content, content_type = exported
        response = HttpResponse(content, content_type=content_type)
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
