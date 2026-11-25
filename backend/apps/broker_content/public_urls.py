from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import PublicContentReportView, PublicContentViewSet, PublicPublisherViewSet

router = DefaultRouter()
router.register("content", PublicContentViewSet, basename="public-broker-content")
router.register("publishers", PublicPublisherViewSet, basename="public-broker-publisher")

urlpatterns = [
    path("reports/", PublicContentReportView.as_view(), name="public-broker-content-report"),
    path("", include(router.urls)),
]
