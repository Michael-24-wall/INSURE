from rest_framework import serializers

from apps.broker_network.models import BrokerProfile
from apps.insurance.models import Insurer, Product, ProductDeal
from apps.product_catalog.models import InsuranceProduct

from .models import (
    BrokerContent,
    BrokerContentModerationEvent,
    BrokerContentVersion,
    ContentEnquiry,
    ContentReport,
    ContentTakedown,
    CustomerFollowedPublisher,
    CustomerSavedContent,
)


class PublicPublisherSerializer(serializers.ModelSerializer):
    organization = serializers.CharField(source="organization.name", read_only=True, allow_null=True)

    class Meta:
        model = BrokerProfile
        fields = ["id", "display_name", "broker_number", "broker_type", "organization", "county", "country"]


class PublicInsurerSerializer(serializers.ModelSerializer):
    organization_slug = serializers.CharField(source="organization.slug", read_only=True, allow_null=True)

    class Meta:
        model = Insurer
        fields = ["id", "display_name", "description", "organization_slug"]


class PublicProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ["id", "name", "code"]


class PublicDealSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductDeal
        fields = ["id", "title", "discount_type", "discount_value", "ends_at"]


class PublicCatalogProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = InsuranceProduct
        fields = ["id", "name", "code"]


class PublicContentSerializer(serializers.ModelSerializer):
    publisher = PublicPublisherSerializer(source="broker", read_only=True)
    insurer_context = PublicInsurerSerializer(source="insurer", read_only=True)
    product_context = PublicProductSerializer(source="product", read_only=True)
    deal_context = PublicDealSerializer(source="deal", read_only=True)
    catalog_product_context = PublicCatalogProductSerializer(source="catalog_product", read_only=True)
    linked_insurer_id = serializers.SerializerMethodField()

    class Meta:
        model = BrokerContent
        fields = [
            "id",
            "slug",
            "title",
            "summary",
            "body",
            "content_type",
            "publisher",
            "insurer_context",
            "product_context",
            "deal_context",
            "catalog_product_context",
            "linked_insurer_id",
            "effective_from",
            "effective_to",
            "published_at",
        ]

    def get_linked_insurer_id(self, obj):
        insurer = obj.linked_insurer
        return str(insurer.pk) if insurer else None


class BrokerContentSerializer(serializers.ModelSerializer):
    publisher = PublicPublisherSerializer(source="broker", read_only=True)
    insurer_context = PublicInsurerSerializer(source="insurer", read_only=True)
    product_context = PublicProductSerializer(source="product", read_only=True)
    deal_context = PublicDealSerializer(source="deal", read_only=True)
    catalog_product_context = PublicCatalogProductSerializer(source="catalog_product", read_only=True)
    linked_insurer_id = serializers.SerializerMethodField()
    is_public_visible = serializers.BooleanField(read_only=True)

    class Meta:
        model = BrokerContent
        fields = [
            "id",
            "slug",
            "title",
            "summary",
            "body",
            "content_type",
            "status",
            "is_active",
            "is_public_visible",
            "broker",
            "publisher",
            "insurer",
            "insurer_context",
            "product",
            "product_context",
            "deal",
            "deal_context",
            "catalog_product",
            "catalog_product_context",
            "linked_insurer_id",
            "effective_from",
            "effective_to",
            "risk_level",
            "risk_reasons",
            "version",
            "internal_notes",
            "rejection_reason",
            "submitted_at",
            "reviewed_at",
            "approved_at",
            "published_at",
            "taken_down_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "slug",
            "status",
            "is_active",
            "is_public_visible",
            "risk_level",
            "risk_reasons",
            "version",
            "submitted_at",
            "reviewed_at",
            "approved_at",
            "published_at",
            "taken_down_at",
            "created_at",
            "updated_at",
        ]

    def get_linked_insurer_id(self, obj):
        insurer = obj.linked_insurer
        return str(insurer.pk) if insurer else None


class BrokerContentWriteSerializer(serializers.ModelSerializer):
    insurer = serializers.PrimaryKeyRelatedField(queryset=Insurer.objects.all(), allow_null=True, required=False)
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all(), allow_null=True, required=False)
    deal = serializers.PrimaryKeyRelatedField(queryset=ProductDeal.objects.all(), allow_null=True, required=False)
    catalog_product = serializers.PrimaryKeyRelatedField(
        queryset=InsuranceProduct.objects.all(), allow_null=True, required=False
    )

    class Meta:
        model = BrokerContent
        fields = [
            "title",
            "summary",
            "body",
            "content_type",
            "insurer",
            "product",
            "deal",
            "catalog_product",
            "effective_from",
            "effective_to",
        ]


class BrokerContentVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = BrokerContentVersion
        fields = ["id", "version_number", "status", "snapshot", "change_summary", "created_at", "published_at"]


class BrokerContentModerationEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = BrokerContentModerationEvent
        fields = ["id", "action", "from_status", "to_status", "reason", "created_at"]


class ContentReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContentReport
        fields = ["id", "content", "reason", "details", "status", "created_at", "reviewed_at"]
        read_only_fields = ["id", "status", "created_at", "reviewed_at"]


class ContentReportCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContentReport
        fields = ["reason", "details"]


class AdminContentReportSerializer(serializers.ModelSerializer):
    reporter_email = serializers.CharField(source="reporter.email", read_only=True, allow_null=True)
    content_title = serializers.CharField(source="content.title", read_only=True)

    class Meta:
        model = ContentReport
        fields = [
            "id",
            "content",
            "content_title",
            "reporter",
            "reporter_email",
            "reason",
            "details",
            "status",
            "review_notes",
            "reviewed_by",
            "reviewed_at",
            "created_at",
            "updated_at",
        ]


class ContentTakedownSerializer(serializers.ModelSerializer):
    actor_email = serializers.CharField(source="actor.email", read_only=True, allow_null=True)
    content_title = serializers.CharField(source="content.title", read_only=True)

    class Meta:
        model = ContentTakedown
        fields = ["id", "content", "content_title", "report", "reason", "actor", "actor_email", "created_at"]


class CustomerSavedContentSerializer(serializers.ModelSerializer):
    content = PublicContentSerializer(read_only=True)

    class Meta:
        model = CustomerSavedContent
        fields = ["id", "content", "created_at"]


class CustomerFollowedPublisherSerializer(serializers.ModelSerializer):
    broker = PublicPublisherSerializer(read_only=True)

    class Meta:
        model = CustomerFollowedPublisher
        fields = ["id", "broker", "created_at"]


class ContentEnquirySerializer(serializers.ModelSerializer):
    content = PublicContentSerializer(read_only=True)
    broker = PublicPublisherSerializer(read_only=True)
    insurer = PublicInsurerSerializer(read_only=True)

    class Meta:
        model = ContentEnquiry
        fields = [
            "id",
            "content",
            "broker",
            "insurer",
            "subject",
            "message",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "status", "created_at", "updated_at"]


class ContentEnquiryCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContentEnquiry
        fields = ["content", "subject", "message"]


class AdminContentEnquirySerializer(serializers.ModelSerializer):
    customer_email = serializers.CharField(source="customer.email", read_only=True)
    content_title = serializers.CharField(source="content.title", read_only=True)

    class Meta:
        model = ContentEnquiry
        fields = [
            "id",
            "content",
            "content_title",
            "customer",
            "customer_email",
            "broker",
            "insurer",
            "subject",
            "message",
            "status",
            "created_at",
        ]


class PublicPublisherSummarySerializer(serializers.ModelSerializer):
    organization = serializers.CharField(source="organization.name", read_only=True, allow_null=True)
    public_content_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = BrokerProfile
        fields = [
            "id",
            "display_name",
            "broker_number",
            "broker_type",
            "organization",
            "county",
            "country",
            "public_content_count",
        ]
