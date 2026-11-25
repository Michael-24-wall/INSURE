from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .renewal_urls import router as renewal_router
from .views import MultilinePolicyViewSet

router = DefaultRouter()
router.register("policies", MultilinePolicyViewSet, basename="multiline-policy")

urlpatterns = [
    path("", include(renewal_router.urls)),
    path("", include(router.urls)),
]
