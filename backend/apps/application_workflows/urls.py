from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import (
    ApplicationWorkflowViewSet,
    CategoryStructuresView,
    CreateApplicationView,
    LegacyMotorApplicationViewSet,
    WorkflowStatusView,
)

router = SimpleRouter()
router.register("workflows", ApplicationWorkflowViewSet, basename="application-workflow")
router.register("motor", LegacyMotorApplicationViewSet, basename="legacy-motor-application")

urlpatterns = [
    path("create/", CreateApplicationView.as_view(), name="application-create"),
    path("categories/", CategoryStructuresView.as_view(), name="application-categories"),
    path("statuses/", WorkflowStatusView.as_view(), name="application-statuses"),
    path("", include(router.urls)),
]
