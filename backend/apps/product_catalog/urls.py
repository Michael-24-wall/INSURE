from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    CategoryConfigurationViewSet,
    CategoryProfileViewSet,
    CoverageGroupViewSet,
    CoverageItemViewSet,
    CoveragePackageViewSet,
    EligibilityRequirementViewSet,
    InsuranceProductViewSet,
    ProductAddOnViewSet,
    ProductConfigurationViewSet,
    ProductExclusionViewSet,
    PublicCatalogCategoryViewSet,
    PublicCatalogProductViewSet,
    RequiredDocumentViewSet,
)

router = DefaultRouter()
router.register("categories", CategoryProfileViewSet, basename="catalog-category")
router.register("category-configurations", CategoryConfigurationViewSet, basename="catalog-category-configuration")
router.register("products", InsuranceProductViewSet, basename="catalog-product")
router.register("public/categories", PublicCatalogCategoryViewSet, basename="public-catalog-category")
router.register("public/products", PublicCatalogProductViewSet, basename="public-catalog-product")


def nested_routes(prefix, viewset, basename):
    list_view = viewset.as_view({"get": "list", "post": "create"})
    detail_view = viewset.as_view(
        {"get": "retrieve", "put": "update", "patch": "partial_update", "delete": "destroy"}
    )
    base = f"products/<uuid:product_pk>/{prefix}"
    return [
        path(f"{base}/", list_view, name=f"{basename}-list"),
        path(f"{base}/<uuid:pk>/", detail_view, name=f"{basename}-detail"),
    ]


nested_patterns = []
nested_patterns += nested_routes("coverage-groups", CoverageGroupViewSet, "catalog-coverage-group")
nested_patterns += nested_routes("coverage-items", CoverageItemViewSet, "catalog-coverage-item")
nested_patterns += nested_routes("coverage-packages", CoveragePackageViewSet, "catalog-coverage-package")
nested_patterns += nested_routes("exclusions", ProductExclusionViewSet, "catalog-exclusion")
nested_patterns += nested_routes("eligibility", EligibilityRequirementViewSet, "catalog-eligibility")
nested_patterns += nested_routes("documents", RequiredDocumentViewSet, "catalog-document")
nested_patterns += nested_routes("add-ons", ProductAddOnViewSet, "catalog-addon")
nested_patterns += nested_routes("configuration", ProductConfigurationViewSet, "catalog-configuration")
nested_patterns += [
    path(
        "products/<uuid:product_pk>/configuration/schema/",
        ProductConfigurationViewSet.as_view({"get": "active_schema"}),
        name="catalog-configuration-schema",
    )
]

urlpatterns = [path("", include(router.urls))] + nested_patterns
