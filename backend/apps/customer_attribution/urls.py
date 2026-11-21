from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AdminAttributionViewSet,
    AdminChangeRequestViewSet,
    AdminCustomerReferralViewSet,
    AdminValidationAttemptViewSet,
    AttributionChangeRequestViewSet,
    BrokerCustomerReferralViewSet,
    BrokerReferralCodeViewSet,
    CustomerAttributionView,
    PublicReferralDetailView,
    WorkflowAttributionViewSet,
)


router = DefaultRouter()
router.register("referral-codes", BrokerReferralCodeViewSet, basename="broker-referral-codes")
router.register("referrals", BrokerCustomerReferralViewSet, basename="broker-customer-referrals")
router.register("change-requests", AttributionChangeRequestViewSet, basename="attribution-change-requests")
router.register("workflow-attributions", WorkflowAttributionViewSet, basename="workflow-attributions")
router.register("admin/referrals", AdminCustomerReferralViewSet, basename="admin-customer-referrals")
router.register("admin/attributions", AdminAttributionViewSet, basename="admin-customer-attributions")
router.register("admin/change-requests", AdminChangeRequestViewSet, basename="admin-attribution-change-requests")
router.register("admin/validation-attempts", AdminValidationAttemptViewSet, basename="admin-validation-attempts")

urlpatterns = [
    path("me/", CustomerAttributionView.as_view(), name="customer-attribution-me"),
    path(
        "public/referrals/<str:code>/",
        PublicReferralDetailView.as_view(),
        name="public-referral-detail",
    ),
    path("", include(router.urls)),
]
