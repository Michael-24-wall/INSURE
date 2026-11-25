from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Max, Q
from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.models import is_platform_admin, user_org_ids
from apps.product_catalog.models import InsuranceProduct
from apps.product_catalog.services import public_products_queryset

from .models import (
    ConfigurationStatus,
    DynamicApplication,
    DynamicQuotation,
    EligibilityRuleSet,
    PricingConfiguration,
    QuotationDocument,
    QuestionnaireSchema,
)
from .permissions import (
    assert_config_owner,
    assert_document_access,
    assert_insurer_config_access,
    assert_platform_admin,
    assert_quote_access,
    assert_quote_owner,
    assert_quote_reviewer,
)
from .serializers import (
    CompareQuotationsSerializer,
    ConfigurationActionSerializer,
    DynamicApplicationSerializer,
    DynamicQuotationCreateSerializer,
    DynamicQuotationSerializer,
    EligibilityRuleSetSerializer,
    ManualPremiumSerializer,
    PricingConfigurationSerializer,
    PublicQuotationProductSerializer,
    PublicQuotationSummarySerializer,
    QuotationDocumentSerializer,
    QuotationEventSerializer,
    QuestionnaireSchemaSerializer,
    ReasonSerializer,
    ConvertQuotationSerializer,
)
from .services import (
    convert_to_application,
    decline_quotation,
    expire_quotations,
    mark_under_review,
    quotation_definition,
    submit_manual_premium,
    transition_configuration,
    withdraw_quotation,
)


def paginated_response(view, queryset, serializer_class, **serializer_kwargs):
    page = view.paginate_queryset(queryset)
    if page is not None:
        return view.get_paginated_response(serializer_class(page, many=True, **serializer_kwargs).data)
    return Response(serializer_class(queryset, many=True, **serializer_kwargs).data)


def next_version(model, insurer, product, category_profile):
    queryset = model.objects.filter(category_profile=category_profile)
    if insurer and product:
        queryset = queryset.filter(insurer=insurer, product=product)
    else:
        queryset = queryset.filter(insurer__isnull=True, product__isnull=True)
    return (queryset.aggregate(Max("version"))["version__max"] or 0) + 1


class ConfigurationViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["insurer", "product", "category_profile", "status", "version"]
    ordering_fields = ["version", "created_at", "updated_at"]
    ordering = ["-version"]

    def get_queryset(self):
        queryset = self.queryset.select_related("insurer", "product", "category_profile")
        if is_platform_admin(self.request.user):
            return queryset
        return queryset.filter(
            Q(insurer__organization_id__in=user_org_ids(self.request.user))
            | Q(insurer__isnull=True, product__isnull=True, status=ConfigurationStatus.APPROVED)
        ).distinct()

    def perform_create(self, serializer):
        insurer = serializer.validated_data.get("insurer")
        assert_insurer_config_access(self.request.user, insurer, write=True)
        category = serializer.validated_data["category_profile"]
        product = serializer.validated_data.get("product")
        version = serializer.validated_data.get("version") or next_version(self.queryset.model, insurer, product, category)
        serializer.save(created_by=self.request.user, updated_by=self.request.user, version=version)

    def perform_update(self, serializer):
        config = self.get_object()
        assert_config_owner(self.request.user, config)
        if config.status == ConfigurationStatus.APPROVED:
            raise ValidationError("Approved configurations are immutable; create a new version")
        serializer.save(updated_by=self.request.user)

    def perform_destroy(self, instance):
        assert_config_owner(self.request.user, instance)
        if instance.status == ConfigurationStatus.APPROVED:
            raise ValidationError("Approved configurations cannot be deleted")
        if getattr(instance, "quotations", None) and instance.quotations.exists():
            raise ValidationError("Configurations used by quotations cannot be deleted")
        instance.delete()

    def _transition(self, request, action, pk=None):
        config = self.get_object()
        if action == "submit":
            assert_config_owner(request.user, config)
        else:
            assert_platform_admin(request.user)
        serializer = ConfigurationActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        transition_configuration(
            config,
            action,
            actor=request.user,
            reason=serializer.validated_data["reason"],
            request=request,
        )
        return Response(self.get_serializer(config).data)

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        return self._transition(request, "submit", pk)

    @action(detail=True, methods=["post"], url_path="start-review")
    def start_review(self, request, pk=None):
        return self._transition(request, "start_review", pk)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._transition(request, "approve", pk)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._transition(request, "reject", pk)

    @action(detail=True, methods=["post"], url_path="request-information")
    def request_information(self, request, pk=None):
        return self._transition(request, "request_information", pk)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        return self._transition(request, "deactivate", pk)


class QuestionnaireSchemaViewSet(ConfigurationViewSet):
    queryset = QuestionnaireSchema.objects.all()
    serializer_class = QuestionnaireSchemaSerializer


class PricingConfigurationViewSet(ConfigurationViewSet):
    queryset = PricingConfiguration.objects.all()
    serializer_class = PricingConfigurationSerializer


class EligibilityRuleSetViewSet(ConfigurationViewSet):
    queryset = EligibilityRuleSet.objects.all()
    serializer_class = EligibilityRuleSetSerializer


class PublicQuotationProductViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = public_products_queryset().select_related("insurer", "category_profile")
    serializer_class = PublicQuotationProductSerializer
    permission_classes = [AllowAny]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["category_profile__stable_code", "insurer", "target_customer_type"]
    search_fields = ["name", "code", "description", "insurer__display_name"]
    ordering_fields = ["name", "created_at", "published_at"]
    ordering = ["name"]

    def get_queryset(self):
        return self.queryset.filter(category_profile__publication_available=True)


class PublicQuotationDefinitionView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        product = get_object_or_404(public_products_queryset(), pk=pk)
        return Response(quotation_definition(product))


class DynamicQuotationViewSet(viewsets.ModelViewSet):
    serializer_class = DynamicQuotationSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["status", "insurer", "product", "category_profile", "customer", "eligibility_result"]
    ordering_fields = ["created_at", "updated_at", "expires_at"]
    ordering = ["-created_at"]

    def get_queryset(self):
        queryset = DynamicQuotation.objects.select_related(
            "insurer",
            "product",
            "category_profile",
            "questionnaire_schema",
            "pricing_configuration",
            "eligibility_rule_set",
            "premium_calculation",
            "application",
        ).prefetch_related("events")
        if is_platform_admin(self.request.user):
            return queryset
        insurer_ids = self._accessible_insurer_ids()
        return queryset.filter(Q(customer=self.request.user) | Q(insurer_id__in=insurer_ids)).distinct()

    def _accessible_insurer_ids(self):
        from apps.insurance.models import Insurer

        return list(
            Insurer.objects.filter(organization_id__in=user_org_ids(self.request.user)).values_list("id", flat=True)
        )

    def get_serializer_class(self):
        if self.action == "create":
            return DynamicQuotationCreateSerializer
        return DynamicQuotationSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        quotation = serializer.save()
        return Response(DynamicQuotationSerializer(quotation, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None):
        quotation = self.get_object()
        assert_quote_owner(request.user, quotation)
        withdraw_quotation(quotation, request.user, request=request)
        return Response(self.get_serializer(quotation).data)

    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        quotation = self.get_object()
        assert_quote_reviewer(request.user, quotation, write=True)
        mark_under_review(quotation, request.user, request=request)
        return Response(self.get_serializer(quotation).data)

    @action(detail=True, methods=["post"])
    def quote(self, request, pk=None):
        quotation = self.get_object()
        assert_quote_reviewer(request.user, quotation, write=True)
        serializer = ManualPremiumSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        submit_manual_premium(
            quotation,
            request.user,
            serializer.validated_data["final_premium"],
            serializer.validated_data["currency"],
            notes=serializer.validated_data.get("notes", ""),
            request=request,
        )
        return Response(self.get_serializer(quotation).data)

    @action(detail=True, methods=["post"])
    def decline(self, request, pk=None):
        quotation = self.get_object()
        assert_quote_reviewer(request.user, quotation, write=True)
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        decline_quotation(quotation, request.user, serializer.validated_data["reason"], request=request)
        return Response(self.get_serializer(quotation).data)

    @action(detail=True, methods=["post"], url_path="convert-to-application")
    def convert_to_application_action(self, request, pk=None):
        quotation = self.get_object()
        assert_quote_owner(request.user, quotation)
        serializer = ConvertQuotationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            application = convert_to_application(
                quotation,
                request.user,
                notes=serializer.validated_data.get("notes", ""),
                request=request,
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return Response(DynamicApplicationSerializer(application).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"])
    def events(self, request, pk=None):
        quotation = self.get_object()
        assert_quote_access(request.user, quotation)
        return paginated_response(self, quotation.events.all(), QuotationEventSerializer)

    @action(detail=False, methods=["post"])
    def compare(self, request):
        serializer = CompareQuotationsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        quotations = self.get_queryset().filter(id__in=serializer.validated_data["quotation_ids"])
        return Response(PublicQuotationSummarySerializer(quotations, many=True).data)

    @action(detail=False, methods=["post"], url_path="expire")
    def expire(self, request):
        assert_platform_admin(request.user)
        count = expire_quotations()
        return Response({"expired": count})


class QuotationDocumentViewSet(viewsets.ModelViewSet):
    serializer_class = QuotationDocumentSerializer
    permission_classes = [IsAuthenticated]

    def get_quotation(self):
        return get_object_or_404(DynamicQuotation, pk=self.kwargs["quotation_pk"])

    def get_queryset(self):
        quotation = self.get_quotation()
        assert_quote_access(self.request.user, quotation)
        queryset = QuotationDocument.objects.filter(quotation=quotation)
        if (
            not is_platform_admin(self.request.user)
            and quotation.customer_id != self.request.user.id
            and not quotation.consents.filter(withdrawn_at__isnull=True, granted_at__isnull=False).exists()
        ):
            queryset = queryset.exclude(sensitivity=QuotationDocument.Sensitivity.SENSITIVE)
        return queryset

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["quotation_pk"] = self.kwargs["quotation_pk"]
        return context

    def perform_create(self, serializer):
        quotation = self.get_quotation()
        assert_quote_access(self.request.user, quotation)
        serializer.save()

    def perform_destroy(self, instance):
        if instance.uploaded_by_id != self.request.user.id and not is_platform_admin(self.request.user):
            raise PermissionDenied("Only the uploader can remove a document")
        assert_document_access(self.request.user, instance)
        instance.delete()

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None, quotation_pk=None):
        document = self.get_object()
        assert_document_access(request.user, document)
        from apps.common.files import protected_file_response

        response = protected_file_response(document.file, document.original_name)
        if response is None:
            raise ValidationError("This document has no stored file")
        return response


class DynamicApplicationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = DynamicApplicationSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["status", "insurer", "product", "customer"]
    ordering = ["-created_at"]

    def get_queryset(self):
        queryset = DynamicApplication.objects.select_related("quotation", "insurer", "product", "premium_calculation")
        if is_platform_admin(self.request.user):
            return queryset
        insurer_ids = self._accessible_insurer_ids()
        return queryset.filter(Q(customer=self.request.user) | Q(insurer_id__in=insurer_ids)).distinct()

    def _accessible_insurer_ids(self):
        from apps.insurance.models import Insurer

        return list(
            Insurer.objects.filter(organization_id__in=user_org_ids(self.request.user)).values_list("id", flat=True)
        )
