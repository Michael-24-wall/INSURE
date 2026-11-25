from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AdminBrokerContentViewSet,
    AdminContentEnquiryViewSet,
    AdminContentReportViewSet,
    AdminContentTakedownViewSet,
)

router = DefaultRouter()
router.register("content", AdminBrokerContentViewSet, basename="admin-broker-content")
router.register("reports", AdminContentReportViewSet, basename="admin-broker-content-report")
router.register("takedowns", AdminContentTakedownViewSet, basename="admin-broker-content-takedown")
router.register("enquiries", AdminContentEnquiryViewSet, basename="admin-broker-content-enquiry")

urlpatterns = [path("", include(router.urls))]
