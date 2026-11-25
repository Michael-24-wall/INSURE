from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import InspectionViewSet, MultilineAssessmentViewSet

router = DefaultRouter()
router.register("multiline-assessments", MultilineAssessmentViewSet, basename="multiline-assessments")
router.register("", InspectionViewSet, basename="inspections")

urlpatterns = [path("", include(router.urls))]
