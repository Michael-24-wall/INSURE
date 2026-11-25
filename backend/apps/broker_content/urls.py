from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    BrokerContentViewSet,
    CustomerContentEnquiryViewSet,
    CustomerFollowedPublisherViewSet,
    CustomerSavedContentViewSet,
)

router = DefaultRouter()
router.register("content", BrokerContentViewSet, basename="broker-content")
router.register("saved", CustomerSavedContentViewSet, basename="broker-content-saved")
router.register("follows", CustomerFollowedPublisherViewSet, basename="broker-content-follows")
router.register("enquiries", CustomerContentEnquiryViewSet, basename="broker-content-enquiries")

urlpatterns = [path("", include(router.urls))]
