from django.db.models import Max
from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.common.models import is_platform_admin, user_org_ids
from apps.insurance.models import InsurerCategoryAuthorisation, Organization

from .models import (
    CategoryConfiguration,
    CategoryProfile,
    CoverageGroup,
    CoverageItem,
    CoveragePackage,
    EligibilityRequirement,
    InsuranceProduct,
    ProductAddOn,
    ProductConfiguration,
    ProductExclusion,
    RequiredDocument,
)
from .permissions import (
    assert_insurer_context,
    assert_platform_moderator,
    assert_product_owner,
    assert_product_viewer,
)
from .serializers import (
    CategoryConfigurationSerializer,
    CategoryProfileSerializer,
    CoverageGroupSerializer,
    CoverageItemSerializer,
    CoveragePackageSerializer,
    EligibilityRequirementSerializer,
    InsuranceProductSerializer,
    ProductAddOnSerializer,
    ProductConfigurationSerializer,
    ProductExclusionSerializer,
    ProductModerationEventSerializer,
    ProductVersionSerializer,
    PublicProductSerializer,
    RequiredDocumentSerializer,
)
from .services import (
    build_product_snapshot,
    mark_material_change,
    public_products_queryset,
    record_moderation_event,
    record_product_version,
    transition_product,
)


def paginated_response(view, queryset, serializer_class):
    page = view.paginate_queryset(queryset)
    if page is not None:
        return view.get_paginated_response(serializer_class(page, many=True).data)
    return Response(serializer_class(queryset, many=True).data)


def assert_category_authorised(insurer, category_profile):
    authorisation = InsurerCategoryAuthorisation.objects.filter(
        insurer=insurer,
        category=category_profile.category,
        status=InsurerCategoryAuthorisation.Status.APPROVED,
    ).first()
    if not authorisation or not authorisation.is_valid:
        raise ValidationError("The insurer is not currently authorised for this insurance category")


def assert_publication_ready(product):
    if not product.category_profile.active or not product.category_profile.publication_available:
        raise ValidationError("This category is not currently available for publication")
    if not product.insurer.is_marketplace_visible:
        raise ValidationError("The insurer is not currently eligible for marketplace publication")
    assert_category_authorised(product.insurer, product.category_profile)


class CategoryProfileViewSet(viewsets.ModelViewSet):
    queryset = CategoryProfile.objects.select_related("category").all()
    serializer_class = CategoryProfileSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["stable_code", "active", "publication_available"]
    search_fields = ["display_name", "description", "stable_code", "category__name"]
    ordering_fields = ["display_name", "stable_code", "active", "created_at", "updated_at"]
    ordering = ["category__display_order", "display_name"]

    def perform_create(self, serializer):
        assert_platform_moderator(self.request.user)
        serializer.save()

    def perform_update(self, serializer):
        assert_platform_moderator(self.request.user)
        serializer.save()

    def perform_destroy(self, instance):
        assert_platform_moderator(self.request.user)
        if instance.products.exists():
            raise ValidationError("A category with products cannot be deleted")
        instance.delete()


class CategoryConfigurationViewSet(viewsets.ModelViewSet):
    queryset = CategoryConfiguration.objects.select_related("category_profile").all()
    serializer_class = CategoryConfigurationSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["category_profile", "status", "schema_version"]
    ordering_fields = ["schema_version", "created_at", "updated_at"]
    ordering = ["-schema_version"]

    def perform_create(self, serializer):
        assert_platform_moderator(self.request.user)
        if serializer.validated_data.get("status") == CategoryConfiguration.Status.ACTIVE:
            from django.utils import timezone

            serializer.save(approved_by=self.request.user, approved_at=timezone.now())
        else:
            serializer.save()

    def perform_update(self, serializer):
        assert_platform_moderator(self.request.user)
        from django.utils import timezone

        if serializer.validated_data.get("status") == CategoryConfiguration.Status.ACTIVE:
            serializer.save(approved_by=self.request.user, approved_at=timezone.now())
        else:
            serializer.save()

    def perform_destroy(self, instance):
        assert_platform_moderator(self.request.user)
        if instance.product_configurations.exists():
            raise ValidationError("A configuration schema with product references cannot be deleted")
        instance.delete()

    @action(detail=True, methods=["post"], url_path="activate")
    def activate(self, request, pk=None):
        assert_platform_moderator(request.user)
        from django.utils import timezone

        configuration = self.get_object()
        CategoryConfiguration.objects.filter(category_profile=configuration.category_profile, status="active").update(
            status="inactive"
        )
        configuration.status = "active"
        configuration.approved_by = request.user
        configuration.approved_at = timezone.now()
        configuration.save()
        from apps.audit.services import log_action

        log_action(
            request.user,
            "catalog.category_configuration.activate",
            entity=configuration,
            changes={"schema_version": configuration.schema_version},
            request=request,
        )
        return Response(CategoryConfigurationSerializer(configuration).data)


class InsuranceProductViewSet(viewsets.ModelViewSet):
    queryset = (
        InsuranceProduct.objects.select_related(
            "insurer",
            "insurer__organization",
            "category_profile",
            "category_profile__category",
        )
        .prefetch_related(
            "configurations",
            "coverage_groups",
            "coverage_items",
            "coverage_packages",
            "exclusions",
            "eligibility_requirements",
            "required_documents",
            "add_ons",
            "versions",
            "moderation_events",
        )
        .all()
    )
    serializer_class = InsuranceProductSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["insurer", "category_profile", "status", "is_active", "target_customer_type"]
    search_fields = ["name", "code", "description", "insurer__display_name"]
    ordering_fields = ["name", "code", "status", "version", "created_at", "updated_at", "published_at"]
    ordering = ["-created_at"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if is_platform_admin(self.request.user):
            return queryset
        return queryset.filter(insurer__organization_id__in=user_org_ids(self.request.user))

    def perform_create(self, serializer):
        insurer = serializer.validated_data["insurer"]
        category_profile = serializer.validated_data["category_profile"]
        assert_insurer_context(self.request.user, insurer)
        if not category_profile.active:
            raise ValidationError("Inactive insurance categories cannot be assigned to new products")
        assert_category_authorised(insurer, category_profile)
        product = serializer.save(
            created_by=self.request.user,
            updated_by=self.request.user,
            status=InsuranceProduct.Status.DRAFT,
            is_active=False,
        )
        record_product_version(product, actor=self.request.user, change_summary="Initial product definition")
        record_moderation_event(
            product, "created", self.request.user, to_status=product.status, reason="Product definition created"
        )

    def perform_update(self, serializer):
        product = serializer.instance
        assert_product_owner(self.request.user, product)
        product = serializer.save(updated_by=self.request.user)
        mark_material_change(product, actor=self.request.user, summary="Product definition updated", request=self.request)

    def destroy(self, request, *args, **kwargs):
        product = self.get_object()
        assert_product_owner(request.user, product)
        from_status = product.status
        product.status = InsuranceProduct.Status.WITHDRAWN
        product.is_active = False
        product.save()
        record_product_version(product, actor=request.user, change_summary="Product withdrawn")
        record_moderation_event(
            product,
            "withdraw",
            request.user,
            from_status=from_status,
            to_status=product.status,
            reason="Product definition withdrawn",
            request=request,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["get"])
    def versions(self, request, pk=None):
        product = self.get_object()
        assert_product_viewer(request.user, product)
        return paginated_response(self, product.versions.all(), ProductVersionSerializer)

    @action(detail=True, methods=["get"])
    def events(self, request, pk=None):
        product = self.get_object()
        assert_product_viewer(request.user, product)
        return paginated_response(self, product.moderation_events.all(), ProductModerationEventSerializer)

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        product = self.get_object()
        assert_product_owner(request.user, product)
        transition_product(product, "submit", actor=request.user, request=request)
        return Response(InsuranceProductSerializer(product).data)

    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None):
        product = self.get_object()
        assert_product_owner(request.user, product)
        transition_product(product, "withdraw", actor=request.user, request=request)
        return Response(InsuranceProductSerializer(product).data)

    def _moderate(self, request, action_name):
        product = self.get_object()
        assert_platform_moderator(request.user)
        reason = request.data.get("reason", "")
        if action_name in {"reject", "request_information"} and not reason:
            raise ValidationError("A reason is required")
        if action_name == "publish":
            assert_publication_ready(product)
        transition_product(product, action_name, actor=request.user, reason=reason, request=request)
        return Response(InsuranceProductSerializer(product).data)

    @action(detail=True, methods=["post"], url_path="start-review")
    def start_review(self, request, pk=None):
        return self._moderate(request, "start_review")

    @action(detail=True, methods=["post"], url_path="request-information")
    def request_information(self, request, pk=None):
        return self._moderate(request, "request_information")

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._moderate(request, "approve")

    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        return self._moderate(request, "publish")

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._moderate(request, "reject")

    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        return self._moderate(request, "suspend")

    @action(detail=True, methods=["post"])
    def expire(self, request, pk=None):
        return self._moderate(request, "expire")


class NestedProductModelViewSet(viewsets.ModelViewSet):
    product_lookup = "product_pk"

    def get_product(self):
        return get_object_or_404(InsuranceProduct, pk=self.kwargs[self.product_lookup])

    def get_queryset(self):
        product = self.get_product()
        assert_product_viewer(self.request.user, product)
        return super().get_queryset().filter(product=product)

    def perform_create(self, serializer):
        product = self.get_product()
        assert_product_owner(self.request.user, product)
        instance = serializer.save(product=product)
        mark_material_change(product, actor=self.request.user, summary=f"{self.__class__.__name__} created")

    def perform_update(self, serializer):
        product = self.get_product()
        assert_product_owner(self.request.user, product)
        instance = serializer.save(product=product)
        mark_material_change(product, actor=self.request.user, summary=f"{self.__class__.__name__} updated")

    def perform_destroy(self, instance):
        product = self.get_product()
        assert_product_owner(self.request.user, product)
        instance.delete()
        mark_material_change(product, actor=self.request.user, summary=f"{self.__class__.__name__} removed")


class CoverageGroupViewSet(NestedProductModelViewSet):
    queryset = CoverageGroup.objects.all()
    serializer_class = CoverageGroupSerializer


class CoverageItemViewSet(NestedProductModelViewSet):
    queryset = CoverageItem.objects.select_related("group").all()
    serializer_class = CoverageItemSerializer

    def validate_group(self, serializer):
        product = self.get_product()
        group = serializer.validated_data.get("group")
        if group and group.product_id != product.pk:
            raise ValidationError("Coverage group must belong to the same product")

    def perform_create(self, serializer):
        self.validate_group(serializer)
        super().perform_create(serializer)

    def perform_update(self, serializer):
        self.validate_group(serializer)
        super().perform_update(serializer)


class CoveragePackageViewSet(NestedProductModelViewSet):
    queryset = CoveragePackage.objects.prefetch_related("coverage_items").all()
    serializer_class = CoveragePackageSerializer


class ProductExclusionViewSet(NestedProductModelViewSet):
    queryset = ProductExclusion.objects.all()
    serializer_class = ProductExclusionSerializer


class EligibilityRequirementViewSet(NestedProductModelViewSet):
    queryset = EligibilityRequirement.objects.all()
    serializer_class = EligibilityRequirementSerializer


class RequiredDocumentViewSet(NestedProductModelViewSet):
    queryset = RequiredDocument.objects.all()
    serializer_class = RequiredDocumentSerializer


class ProductAddOnViewSet(NestedProductModelViewSet):
    queryset = ProductAddOn.objects.all()
    serializer_class = ProductAddOnSerializer


class ProductConfigurationViewSet(NestedProductModelViewSet):
    queryset = ProductConfiguration.objects.select_related("category_configuration").all()
    serializer_class = ProductConfigurationSerializer

    def create(self, request, *args, **kwargs):
        product = self.get_product()
        assert_product_owner(request.user, product)
        data = request.data.copy()
        data["product"] = str(product.pk)
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        serializer.validated_data["schema_version"] = serializer.validated_data["category_configuration"].schema_version
        serializer.validated_data["version"] = (
            product.configurations.aggregate(Max("version"))["version__max"] or 0
        ) + 1
        instance = serializer.save()
        mark_material_change(product, actor=request.user, summary="Product configuration created")
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        product = self.get_product()
        assert_product_owner(request.user, product)
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        data = request.data.copy()
        data["product"] = str(product.pk)
        serializer = self.get_serializer(instance, data=data, partial=partial)
        serializer.is_valid(raise_exception=True)
        serializer.validated_data["schema_version"] = serializer.validated_data["category_configuration"].schema_version
        serializer.validated_data["version"] = (
            product.configurations.aggregate(Max("version"))["version__max"] or 0
        ) + 1
        serializer.validated_data.pop("product", None)
        serializer.save()
        mark_material_change(product, actor=request.user, summary="Product configuration updated")
        return Response(serializer.data)

    @action(detail=False, methods=["get"], url_path="schema")
    def active_schema(self, request, product_pk=None):
        product = self.get_product()
        assert_product_viewer(request.user, product)
        configuration = (
            CategoryConfiguration.objects.filter(
                category_profile=product.category_profile, status=CategoryConfiguration.Status.ACTIVE
            )
            .order_by("-schema_version")
            .first()
        )
        if not configuration:
            raise ValidationError("No active configuration schema is available for this category")
        return Response(CategoryConfigurationSerializer(configuration).data)


class PublicCatalogCategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = CategoryProfile.objects.filter(active=True).select_related("category")
    serializer_class = CategoryProfileSerializer
    permission_classes = [AllowAny]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["stable_code"]
    search_fields = ["display_name", "description", "stable_code"]
    ordering_fields = ["display_name", "stable_code"]
    ordering = ["category__display_order", "display_name"]


class PublicCatalogProductViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PublicProductSerializer
    permission_classes = [AllowAny]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["category_profile__stable_code", "target_customer_type", "insurer"]
    search_fields = ["name", "description", "code", "insurer__display_name"]
    ordering_fields = ["name", "published_at"]
    ordering = ["name"]

    def get_queryset(self):
        return public_products_queryset().prefetch_related(
            "coverage_items", "coverage_packages__coverage_items", "exclusions", "required_documents"
        )

    @action(detail=False, methods=["post"])
    def compare(self, request):
        product_ids = request.data.get("ids", [])
        if not isinstance(product_ids, list) or not product_ids or len(product_ids) > 4:
            raise ValidationError("Provide between 1 and 4 product ids")
        products = self.get_queryset().filter(id__in=product_ids)
        order = {str(value): index for index, value in enumerate(product_ids)}
        products = sorted(products, key=lambda product: order.get(str(product.id), 0))
        return Response(PublicProductSerializer(products, many=True).data)
