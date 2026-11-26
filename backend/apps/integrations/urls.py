from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    IntegrationViewSet,
    KraPinByIdLookupView,
    KraPinVerifyView,
    KraTestAuthView,
    KraVerifyIdentityView,
    WebhookEventViewSet,
)

router = DefaultRouter()
router.register("webhook-events", WebhookEventViewSet, basename="webhook-events")
router.register("", IntegrationViewSet, basename="integrations")

urlpatterns = [
    path("kra/test-auth/", KraTestAuthView.as_view(), name="kra-test-auth"),
    path("kra/verify-pin/", KraPinVerifyView.as_view(), name="kra-verify-pin"),
    path("kra/lookup-pin-by-id/", KraPinByIdLookupView.as_view(), name="kra-lookup-pin-by-id"),
    path("kra/verify-identity/", KraVerifyIdentityView.as_view(), name="kra-verify-identity"),
    path("", include(router.urls)),
]
