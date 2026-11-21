from django.urls import path

from .views import DashboardView, FinancialReportView, MarketplaceEventViewSet, ProviderPerformanceView
from .views import DashboardView, FinancialReportView, ProviderPerformanceView

urlpatterns = [
    path("marketplace-events/", MarketplaceEventViewSet.as_view({"get": "list"}), name="marketplace-events"),
    path("marketplace-events/summary/", MarketplaceEventViewSet.as_view({"get": "summary"}), name="marketplace-event-summary"),
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
    path("reports/financial/", FinancialReportView.as_view(), name="financial-report"),
    path("providers/performance/", ProviderPerformanceView.as_view(), name="provider-performance"),
]
