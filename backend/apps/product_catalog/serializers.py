from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from apps.insurance.models import Insurer

from .schemas import validate_category_configuration, validate_product_configuration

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
    ProductModerationEvent,
    ProductVersion,
    RequiredDocument,
)


class CategoryProfileSerializer(serializers.ModelSerializer):
    category_id = serializers.UUIDField(source="category.id", read_only=True)
    category_slug = serializers.SlugField(source="category.slug", read_only=True)
    category_status = serializers.CharField(source="category.status", read_only=True)
    category_display_order = serializers.IntegerField(source="category.display_order", read_only=True)

    class Meta:
        model = CategoryProfile
        fields = [
            "id",
            "category_id",
            "category_slug",
            "category_status",
            "category_display_order",
            "stable_code",
            "display_name",
            "description",
            "icon",
            "active",
            "publication_available",
            "regulatory_classification",
            "supported_configuration",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "category_id", "created_at", "updated_at"]


class CategoryConfigurationSerializer(serializers.ModelSerializer):
    category_profile_detail = CategoryProfileSerializer(source="category_profile", read_only=True)

    class Meta:
        model = CategoryConfiguration
        fields = [
            "id",
            "category_profile",
            "category_profile_detail",
            "schema_version",
            "status",
            "data",
            "approved_by",
            "approved_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "approved_by", "approved_at", "created_at", "updated_at"]

    def validate(self, attrs):
        data = attrs.get("data", getattr(self.instance, "data", {}))
        try:
            validate_category_configuration(data)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return attrs


class CoverageGroupSerializer(serializers.ModelSerializer):
    class Meta:
        model = CoverageGroup
        fields = [
            "id",
            "product",
            "name",
            "description",
            "display_order",
            "is_optional_package",
            "effective_from",
            "effective_to",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class CoverageItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = CoverageItem
        fields = [
            "id",
            "product",
            "group",
            "name",
            "description",
            "coverage_type",
            "coverage_limit",
            "currency",
            "deductible_or_excess",
            "waiting_period_days",
            "eligibility_conditions",
            "exclusions",
            "is_mandatory",
            "display_order",
            "effective_from",
            "effective_to",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class CoveragePackageSerializer(serializers.ModelSerializer):
    coverage_item_details = CoverageItemSerializer(source="coverage_items", many=True, read_only=True)

    class Meta:
        model = CoveragePackage
        fields = [
            "id",
            "product",
            "name",
            "description",
            "coverage_items",
            "coverage_item_details",
            "display_order",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        product = attrs.get("product")
        items = attrs.get("coverage_items")
        if product and items and any(item.product_id != product.pk for item in items):
            raise serializers.ValidationError("Coverage package items must belong to the same product")
        return attrs


class ProductExclusionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductExclusion
        fields = ["id", "product", "title", "description", "applies_to", "display_order", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class EligibilityRequirementSerializer(serializers.ModelSerializer):
    class Meta:
        model = EligibilityRequirement
        fields = [
            "id",
            "product",
            "label",
            "description",
            "requirement_type",
            "is_mandatory",
            "display_order",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class RequiredDocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = RequiredDocument
        fields = ["id", "product", "name", "description", "is_mandatory", "display_order", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class ProductAddOnSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductAddOn
        fields = [
            "id",
            "product",
            "name",
            "description",
            "coverage_summary",
            "pricing_configuration_reference",
            "display_order",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class ProductConfigurationSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductConfiguration
        fields = [
            "id",
            "product",
            "category_configuration",
            "values",
            "schema_version",
            "version",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "version", "created_at", "updated_at"]

    def validate(self, attrs):
        product = attrs.get("product") or getattr(self.instance, "product", None)
        config = attrs.get("category_configuration") or getattr(self.instance, "category_configuration", None)
        if product and config and config.category_profile_id != product.category_profile_id:
            raise serializers.ValidationError("Configuration schema must belong to the product category")
        if config and attrs.get("schema_version") != config.schema_version:
            raise serializers.ValidationError("schema_version must match the selected category configuration")
        values = attrs.get("values", getattr(self.instance, "values", {}))
        if config:
            try:
                validate_product_configuration(values, config)
            except DjangoValidationError as exc:
                raise ValidationError(exc.messages)
        return attrs


class ProductVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductVersion
        fields = [
            "id",
            "version_number",
            "status",
            "snapshot",
            "change_summary",
            "approval_reference",
            "actor",
            "created_at",
            "published_at",
        ]
        read_only_fields = fields


class ProductModerationEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductModerationEvent
        fields = ["id", "action", "from_status", "to_status", "reason", "actor", "created_at"]
        read_only_fields = fields


class InsuranceProductSerializer(serializers.ModelSerializer):
    insurer_detail = serializers.SerializerMethodField(read_only=True)
    category_profile_detail = CategoryProfileSerializer(source="category_profile", read_only=True)
    active_configuration = serializers.SerializerMethodField(read_only=True)
    coverage_groups = CoverageGroupSerializer(many=True, read_only=True)
    coverage_items = CoverageItemSerializer(many=True, read_only=True)
    coverage_packages = CoveragePackageSerializer(many=True, read_only=True)
    exclusions = ProductExclusionSerializer(many=True, read_only=True)
    eligibility_requirements = EligibilityRequirementSerializer(many=True, read_only=True)
    required_documents = RequiredDocumentSerializer(many=True, read_only=True)
    add_ons = ProductAddOnSerializer(many=True, read_only=True)
    versions = ProductVersionSerializer(many=True, read_only=True)
    moderation_events = ProductModerationEventSerializer(many=True, read_only=True)

    class Meta:
        model = InsuranceProduct
        fields = [
            "id",
            "insurer",
            "insurer_detail",
            "category_profile",
            "category_profile_detail",
            "name",
            "code",
            "description",
            "target_customer_type",
            "product_features",
            "terms_and_conditions",
            "pricing_configuration_reference",
            "underwriting_configuration_reference",
            "effective_from",
            "effective_to",
            "status",
            "version",
            "is_active",
            "rejection_reason",
            "submitted_at",
            "reviewed_at",
            "approved_at",
            "published_at",
            "approved_by",
            "created_by",
            "updated_by",
            "active_configuration",
            "coverage_groups",
            "coverage_items",
            "coverage_packages",
            "exclusions",
            "eligibility_requirements",
            "required_documents",
            "add_ons",
            "versions",
            "moderation_events",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "version",
            "is_active",
            "rejection_reason",
            "submitted_at",
            "reviewed_at",
            "approved_at",
            "published_at",
            "approved_by",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
        ]

    def get_insurer_detail(self, obj):
        return {
            "id": str(obj.insurer_id),
            "display_name": obj.insurer.display_name,
            "organization_id": str(obj.insurer.organization_id),
            "organization_name": obj.insurer.organization.name,
        }

    def get_active_configuration(self, obj):
        configuration = obj.configurations.order_by("-version").first()
        return ProductConfigurationSerializer(configuration).data if configuration else None

    def validate(self, attrs):
        insurer = attrs.get("insurer") or getattr(self.instance, "insurer", None)
        code = attrs.get("code") or getattr(self.instance, "code", None)
        effective_from = attrs.get("effective_from", getattr(self.instance, "effective_from", None))
        effective_to = attrs.get("effective_to", getattr(self.instance, "effective_to", None))
        if effective_from and effective_to and effective_from > effective_to:
            raise serializers.ValidationError("effective_to must be after effective_from")
        queryset = InsuranceProduct.objects.filter(insurer=insurer, code__iexact=code)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("A product with this code already exists for the insurer")
        return attrs


class PublicInsurerSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Insurer
        fields = ["id", "display_name", "description", "license_number"]


class PublicExclusionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductExclusion
        fields = ["id", "title", "description", "applies_to"]


class PublicRequiredDocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = RequiredDocument
        fields = ["id", "name", "description", "is_mandatory"]


class PublicCoverageItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = CoverageItem
        fields = [
            "id",
            "name",
            "description",
            "coverage_type",
            "coverage_limit",
            "currency",
            "deductible_or_excess",
            "waiting_period_days",
            "eligibility_conditions",
            "is_mandatory",
        ]


class PublicCoveragePackageSerializer(serializers.ModelSerializer):
    coverage_items = PublicCoverageItemSerializer(many=True, read_only=True)

    class Meta:
        model = CoveragePackage
        fields = ["id", "name", "description", "coverage_items"]


class PublicProductSerializer(serializers.ModelSerializer):
    insurer = PublicInsurerSummarySerializer(read_only=True)
    category = CategoryProfileSerializer(source="category_profile", read_only=True)
    coverage_items = PublicCoverageItemSerializer(many=True, read_only=True)
    coverage_packages = PublicCoveragePackageSerializer(many=True, read_only=True)
    exclusions = PublicExclusionSerializer(many=True, read_only=True)
    required_documents = PublicRequiredDocumentSerializer(many=True, read_only=True)

    class Meta:
        model = InsuranceProduct
        fields = [
            "id",
            "name",
            "code",
            "description",
            "target_customer_type",
            "product_features",
            "version",
            "published_at",
            "insurer",
            "category",
            "coverage_items",
            "coverage_packages",
            "exclusions",
            "required_documents",
        ]
