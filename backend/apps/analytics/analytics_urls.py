from django.urls import path

from .phase5_views import (
    Phase5DashboardView,
    Phase5ReportExportView,
    Phase5ReportListView,
    Phase5ReportView,
)
from .views import DashboardView, FinancialReportView, MarketplaceEventViewSet, ProviderPerformanceView

urlpatterns = [
    path("marketplace-events/", MarketplaceEventViewSet.as_view({"get": "list"}), name="marketplace-events"),
    path("marketplace-events/summary/", MarketplaceEventViewSet.as_view({"get": "summary"}), name="marketplace-event-summary"),
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
    path("reports/financial/", FinancialReportView.as_view(), name="financial-report"),
    path("providers/performance/", ProviderPerformanceView.as_view(), name="provider-performance"),
    path("v2/dashboards/<str:dashboard_type>/", Phase5DashboardView.as_view(), name="phase5-dashboard"),
    path("v2/reports/", Phase5ReportListView.as_view(), name="phase5-report-list"),
    path("v2/reports/<str:report_type>/export/", Phase5ReportExportView.as_view(), name="phase5-report-export"),
    path("v2/reports/<str:report_type>/", Phase5ReportView.as_view(), name="phase5-report"),
]
