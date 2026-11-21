from rest_framework import serializers

from .models import InsuranceCategory, Insurer, Product, ProductDeal


class PublicCategorySerializer(serializers.ModelSerializer):
    product_count = serializers.SerializerMethodField()
    insurer_count = serializers.SerializerMethodField()
    is_live = serializers.BooleanField(read_only=True)

    class Meta:
        model = InsuranceCategory
        fields = (
            "id", "slug", "name", "tagline", "description", "status", "is_live",
            "display_order", "product_count", "insurer_count",
        )

    def get_product_count(self, obj):
        return len(getattr(obj, "public_product_ids", []))

    def get_insurer_count(self, obj):
        return len(getattr(obj, "public_insurer_ids", []))


class PublicInsurerSerializer(serializers.ModelSerializer):
    slug = serializers.CharField(source="organization.slug", read_only=True)
    logo = serializers.SerializerMethodField()
    website = serializers.CharField(source="organization.website", read_only=True)
    county = serializers.CharField(source="organization.county", read_only=True)
    country = serializers.CharField(source="organization.country", read_only=True)
    verified_at = serializers.DateTimeField(source="organization.verified_at", read_only=True)
    categories = serializers.SerializerMethodField()
    product_count = serializers.SerializerMethodField()

    class Meta:
        model = Insurer
        fields = (
            "id", "display_name", "slug", "description", "logo", "website", "county", "country",
            "rating", "claims_payout_ratio", "verified_at", "categories", "product_count",
        )

    def get_logo(self, obj):
        if not obj.organization.logo:
            return None
        request = self.context.get("request")
        url = obj.organization.logo.url
        return request.build_absolute_uri(url) if request else url

    def get_categories(self, obj):
        return [
            {"slug": auth.category.slug, "name": auth.category.name, "status": auth.status}
            for auth in obj.category_authorisations.select_related("category")
            if auth.is_valid
        ]

    def get_product_count(self, obj):
        return getattr(obj, "public_product_count", 0)


class PublicProductSerializer(serializers.ModelSerializer):
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True)
    insurer_slug = serializers.CharField(source="insurer.organization.slug", read_only=True)
    insurer_logo = serializers.SerializerMethodField()
    line_name = serializers.CharField(source="line.name", read_only=True)
    line_slug = serializers.CharField(source="line.slug", read_only=True)
    line_status = serializers.CharField(source="line.status", read_only=True)
    quote_available = serializers.SerializerMethodField()
    pricing_label = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = (
            "id", "name", "code", "description", "line", "line_name", "line_slug", "line_status",
            "insurer", "insurer_name", "insurer_slug", "insurer_logo", "pricing_mode",
            "pricing_label", "minimum_premium", "benefits", "exclusions", "terms", "eligibility",
            "category_details", "documents_required", "is_featured", "effective_from",
            "effective_to", "updated_at", "quote_available",
        )

    def get_insurer_logo(self, obj):
        logo = obj.insurer.organization.logo
        if not logo:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(logo.url) if request else logo.url

    def get_quote_available(self, obj):
        return bool(
            obj.line
            and obj.line.slug == "motor"
            and obj.pricing_mode == Product.PricingMode.CALCULATED
        )

    def get_pricing_label(self, obj):
        if obj.pricing_mode == Product.PricingMode.REQUEST_QUOTE:
            return "Quotation required"
        return f"From {obj.minimum_premium}"


class PublicDealSerializer(serializers.ModelSerializer):
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_id = serializers.CharField(source="product.id", read_only=True)
    line_slug = serializers.CharField(source="product.line.slug", read_only=True)
    line_name = serializers.CharField(source="product.line.name", read_only=True)
    insurer_slug = serializers.CharField(source="insurer.organization.slug", read_only=True)

    class Meta:
        model = ProductDeal
        fields = (
            "id", "title", "description", "discount_type", "discount_value", "starts_at",
            "ends_at", "insurer", "insurer_name", "insurer_slug", "product", "product_id",
            "product_name", "line_slug", "line_name",
        )
