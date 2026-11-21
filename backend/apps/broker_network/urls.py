from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    BrokerApplicationViewSet,
    BrokerDashboardView,
    BrokerDocumentViewSet,
    BrokerInsurerViewSet,
    BrokerProfileViewSet,
    BrokerReferralEligibilityView,
    InsurerBrokerAppointmentViewSet,
)

router = DefaultRouter()
router.register("brokers", BrokerProfileViewSet, basename="broker-profiles")
router.register("documents", BrokerDocumentViewSet, basename="broker-documents")
router.register("insurers", BrokerInsurerViewSet, basename="broker-insurers")
router.register("applications", BrokerApplicationViewSet, basename="broker-applications")
router.register("appointments", InsurerBrokerAppointmentViewSet, basename="broker-appointments")

urlpatterns = [
    path("dashboard/", BrokerDashboardView.as_view(), name="broker-dashboard"),
    path("referral-eligibility/", BrokerReferralEligibilityView.as_view(), name="broker-referral-eligibility"),
    path("", include(router.urls)),
]
