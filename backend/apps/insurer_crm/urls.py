from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    ApplicationCRMViewSet,
    ApplicationDocumentRequestViewSet,
    AssignableEmployeesView,
    CustomerDetailView,
    CustomerDocumentRequestDetailView,
    CustomerDocumentRequestListView,
    CustomerJourneyView,
    CustomersView,
    DashboardView,
    MyWorkView,
    TeamWorkloadView,
)

router = DefaultRouter()
router.register("applications", ApplicationCRMViewSet, basename="application")
router.register("documents", ApplicationDocumentRequestViewSet, basename="document")

urlpatterns = [
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
    path("customers/", CustomersView.as_view(), name="customers"),
    path("customers/<uuid:pk>/", CustomerDetailView.as_view(), name="customer-detail"),
    path("employees/assignable/", AssignableEmployeesView.as_view(), name="assignable-employees"),
    path("team/workload/", TeamWorkloadView.as_view(), name="team-workload"),
    path("my-work/", MyWorkView.as_view(), name="my-work"),
    path(
        "customer/applications/<uuid:pk>/journey/",
        CustomerJourneyView.as_view(),
        name="customer-journey",
    ),
    path(
        "customer/documents/",
        CustomerDocumentRequestListView.as_view(),
        name="customer-documents",
    ),
    path(
        "customer/documents/<uuid:pk>/submit/",
        CustomerDocumentRequestDetailView.as_view(),
        name="customer-document-submit",
    ),
    path("", include(router.urls)),
]
