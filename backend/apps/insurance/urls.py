from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .onboarding_views import InsurerApplicationViewSet, InsurerCategoryAuthorisationViewSet
from .renewal_views import RenewalCaseViewSet
from .public_views import (
    PublicCategoryViewSet,
    PublicDealViewSet,
    PublicInsurerViewSet,
    PublicMarketplaceSummaryView,
    PublicProductViewSet,
)
from .views import (
    ApplicationViewSet,
    CategoryInterestViewSet,
    InsuranceCategoryViewSet,
    InsurerViewSet,
    PolicyViewSet,
    ProductDealViewSet,
    ProductViewSet,
    QuotationRequestViewSet,
    QuotationViewSet,
)

router = DefaultRouter()
router.register("insurance-categories", InsuranceCategoryViewSet, basename="insurance-categories")
router.register("category-interests", CategoryInterestViewSet, basename="category-interests")
router.register("insurer-applications", InsurerApplicationViewSet, basename="insurer-applications")
router.register(
    "insurer-category-authorisations",
    InsurerCategoryAuthorisationViewSet,
    basename="insurer-category-authorisations",
)
router.register("insurers", InsurerViewSet, basename="insurers")
router.register("products", ProductViewSet, basename="products")
router.register("product-deals", ProductDealViewSet, basename="product-deals")
router.register("quotations", QuotationViewSet, basename="quotations")
router.register("quotation-requests", QuotationRequestViewSet, basename="quotation-requests")
router.register("applications", ApplicationViewSet, basename="applications")
router.register("policies", PolicyViewSet, basename="policies")
router.register("renewal-cases", RenewalCaseViewSet, basename="renewal-cases")
router.register("public/categories", PublicCategoryViewSet, basename="public-categories")
router.register("public/insurers", PublicInsurerViewSet, basename="public-insurers")
router.register("public/products", PublicProductViewSet, basename="public-products")
router.register("public/deals", PublicDealViewSet, basename="public-deals")

urlpatterns = [
    path(
        "public/marketplace/summary/",
        PublicMarketplaceSummaryView.as_view(),
        name="public-marketplace-summary",
    ),
    path("", include(router.urls)),
]
