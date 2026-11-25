from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    MessageViewSet,
    NotificationDeliveryViewSet,
    NotificationPreferenceView,
    NotificationViewSet,
)

router = DefaultRouter()
router.register("messages", MessageViewSet, basename="messages")
router.register("deliveries", NotificationDeliveryViewSet, basename="deliveries")
router.register("", NotificationViewSet, basename="notifications")

urlpatterns = [
    path("preferences/", NotificationPreferenceView.as_view(), name="notification-preference"),
    path("", include(router.urls)),
]
