from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AssessmentViewSet,
    AuthorityViewSet,
    ConditionViewSet,
    DocumentRequirementViewSet,
    ModuleViewSet,
    RuleSetViewSet,
)

router = DefaultRouter()
router.register("rule-sets", RuleSetViewSet, basename="underwriting-rule-set")
router.register("modules", ModuleViewSet, basename="underwriting-module")
router.register("authorities", AuthorityViewSet, basename="underwriting-authority")
router.register("assessments", AssessmentViewSet, basename="underwriting-assessment")
router.register("document-requirements", DocumentRequirementViewSet, basename="underwriting-document-requirement")
router.register("conditions", ConditionViewSet, basename="underwriting-condition")

urlpatterns = [path("", include(router.urls))]
