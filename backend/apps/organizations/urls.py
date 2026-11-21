from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    MyOrganizationsView,
    OrganizationDepartmentViewSet,
    OrganizationInvitationViewSet,
    OrganizationViewSet,
)

router = DefaultRouter()
router.register("departments", OrganizationDepartmentViewSet, basename="organization-departments")
router.register("invitations", OrganizationInvitationViewSet, basename="organization-invitations")
router.register("", OrganizationViewSet, basename="organizations")
router.register("mine/list", MyOrganizationsView, basename="my-organizations")

urlpatterns = [path("", include(router.urls))]
