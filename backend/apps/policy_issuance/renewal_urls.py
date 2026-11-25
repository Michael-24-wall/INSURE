from rest_framework.routers import DefaultRouter

from .renewal_views import MultilineRenewalCaseViewSet


router = DefaultRouter()
router.register("renewal-cases", MultilineRenewalCaseViewSet, basename="multiline-renewal-case")

urlpatterns = router.urls
