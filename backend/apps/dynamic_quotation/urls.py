from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    DynamicApplicationViewSet,
    DynamicQuotationViewSet,
    EligibilityRuleSetViewSet,
    PricingConfigurationViewSet,
    PublicQuotationDefinitionView,
    PublicQuotationProductViewSet,
    QuotationDocumentViewSet,
    QuestionnaireSchemaViewSet,
)

router = DefaultRouter()
router.register("questionnaire-schemas", QuestionnaireSchemaViewSet, basename="dynamic-questionnaire-schema")
router.register("pricing-configurations", PricingConfigurationViewSet, basename="dynamic-pricing-configuration")
router.register("eligibility-rule-sets", EligibilityRuleSetViewSet, basename="dynamic-eligibility-rule-set")
router.register("public/products", PublicQuotationProductViewSet, basename="public-dynamic-quotation-product")
router.register("quotations", DynamicQuotationViewSet, basename="dynamic-quotation")
router.register("applications", DynamicApplicationViewSet, basename="dynamic-application")

document_list = QuotationDocumentViewSet.as_view({"get": "list", "post": "create"})
document_detail = QuotationDocumentViewSet.as_view(
    {"get": "retrieve", "put": "update", "patch": "partial_update", "delete": "destroy"}
)
document_download = QuotationDocumentViewSet.as_view({"get": "download"})

urlpatterns = [
    path(
        "public/products/<uuid:pk>/definition/",
        PublicQuotationDefinitionView.as_view(),
        name="public-dynamic-quotation-definition",
    ),
    path("quotations/<uuid:quotation_pk>/documents/", document_list, name="dynamic-quotation-document-list"),
    path(
        "quotations/<uuid:quotation_pk>/documents/<uuid:pk>/",
        document_detail,
        name="dynamic-quotation-document-detail",
    ),
    path(
        "quotations/<uuid:quotation_pk>/documents/<uuid:pk>/download/",
        document_download,
        name="dynamic-quotation-document-download",
    ),
    path("", include(router.urls)),
]
