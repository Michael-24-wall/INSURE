from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.generics import get_object_or_404

from apps.common.fields import ValidatedFileField
from apps.product_catalog.models import InsuranceProduct
from apps.product_catalog.serializers import CategoryProfileSerializer
from apps.product_catalog.services import public_products_queryset

from .models import (
    ConfigurationStatus,
    DynamicApplication,
    DynamicQuotation,
    EligibilityRuleSet,
    PremiumCalculation,
    PricingConfiguration,
    QuotationDocument,
    QuotationEvent,
    QuestionnaireSchema,
    SensitiveQuotationAnswer,
)
from .schemas import (
    validate_eligibility_definition,
    validate_pricing_definition,
    validate_questionnaire_definition,
)
from .services import build_quotation, public_snapshot


class InsurerConfigurationSerializer(serializers.ModelSerializer):
    category_profile_detail = CategoryProfileSerializer(source="category_profile", read_only=True)
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True)

    class Meta:
        fields = [
            "id",
            "insurer",
            "insurer_name",
            "product",
            "category_profile",
            "category_profile_detail",
            "version",
            "status",
            "definition",
            "submitted_at",
            "reviewed_at",
            "approved_at",
            "rejected_at",
            "rejection_reason",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "insurer_name",
            "category_profile_detail",
            "status",
            "submitted_at",
            "reviewed_at",
            "approved_at",
            "rejected_at",
            "rejection_reason",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        insurer = attrs.get("insurer", getattr(self.instance, "insurer", None))
        product = attrs.get("product", getattr(self.instance, "product", None))
        category = attrs.get("category_profile", getattr(self.instance, "category_profile", None))
        if product and insurer and product.insurer_id != insurer.id:
            raise ValidationError("The product does not belong to the selected insurer")
        if product and category and product.category_profile_id != category.id:
            raise ValidationError("The product does not belong to the selected category")
        if insurer and not product:
            raise ValidationError("Insurer-specific configurations must be linked to a product")
        return attrs


class QuestionnaireSchemaSerializer(InsurerConfigurationSerializer):
    class Meta(InsurerConfigurationSerializer.Meta):
        model = QuestionnaireSchema

    def validate_definition(self, value):
        try:
            validate_questionnaire_definition(value)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if "definition" in attrs:
            attrs["definition"] = self.validate_definition(attrs["definition"])
        return attrs


class PricingConfigurationSerializer(InsurerConfigurationSerializer):
    class Meta(InsurerConfigurationSerializer.Meta):
        model = PricingConfiguration
        fields = InsurerConfigurationSerializer.Meta.fields + ["strategy"]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        definition = attrs.get("definition", getattr(self.instance, "definition", {}))
        strategy = attrs.get("strategy", getattr(self.instance, "strategy", ""))
        try:
            validate_pricing_definition(strategy, definition)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return attrs


class EligibilityRuleSetSerializer(InsurerConfigurationSerializer):
    class Meta(InsurerConfigurationSerializer.Meta):
        model = EligibilityRuleSet

    def validate(self, attrs):
        attrs = super().validate(attrs)
        definition = attrs.get("definition", getattr(self.instance, "definition", {}))
        try:
            validate_eligibility_definition(definition)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return attrs


class PublicQuestionnaireSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuestionnaireSchema
        fields = ["id", "version", "definition"]


class QuotationEventSerializer(serializers.ModelSerializer):
    actor_email = serializers.CharField(source="actor.email", read_only=True)

    class Meta:
        model = QuotationEvent
        fields = [
            "id",
            "action",
            "actor_email",
            "from_status",
            "to_status",
            "reason",
            "metadata",
            "created_at",
        ]


class PremiumCalculationSerializer(serializers.ModelSerializer):
    strategy_display = serializers.CharField(source="get_strategy_display", read_only=True)

    class Meta:
        model = PremiumCalculation
        fields = [
            "id",
            "strategy",
            "strategy_display",
            "strategy_version",
            "calculation_method",
            "currency",
            "base_premium",
            "taxes",
            "fees",
            "discounts",
            "loadings",
            "final_premium",
            "notes",
            "calculated_at",
        ]


class DynamicQuotationCreateSerializer(serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(queryset=public_products_queryset())
    questionnaire_schema = serializers.PrimaryKeyRelatedField(queryset=QuestionnaireSchema.objects.all())
    answers = serializers.JSONField()
    sensitive_answers = serializers.JSONField(required=False, default=dict)
    consent = serializers.JSONField(required=False, allow_null=True)
    customer_type = serializers.ChoiceField(choices=("individual", "business"), default="individual")

    def create(self, validated_data):
        request = self.context.get("request")
        try:
            return build_quotation(
                customer=request.user,
                product=validated_data["product"],
                questionnaire_schema=validated_data["questionnaire_schema"],
                answers=validated_data["answers"],
                sensitive_answers=validated_data.get("sensitive_answers") or {},
                customer_type=validated_data.get("customer_type", "individual"),
                consent=validated_data.get("consent"),
                request=request,
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)


class DynamicQuotationSerializer(serializers.ModelSerializer):
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    category_code = serializers.CharField(source="category_profile.stable_code", read_only=True)
    questionnaire_version = serializers.IntegerField(source="questionnaire_schema.version", read_only=True)
    premium = PremiumCalculationSerializer(source="premium_calculation", read_only=True)
    events = QuotationEventSerializer(many=True, read_only=True)
    answers = serializers.SerializerMethodField()
    product_snapshot = serializers.SerializerMethodField()
    sensitive_answer_count = serializers.SerializerMethodField()
    application_reference = serializers.CharField(source="application.reference", read_only=True)

    class Meta:
        model = DynamicQuotation
        fields = [
            "id",
            "reference",
            "customer",
            "category_profile",
            "category_code",
            "insurer",
            "insurer_name",
            "product",
            "product_name",
            "product_version",
            "questionnaire_schema",
            "questionnaire_version",
            "pricing_configuration",
            "eligibility_rule_set",
            "status",
            "customer_type",
            "currency",
            "questionnaire_snapshot",
            "product_snapshot",
            "answers",
            "eligibility_result",
            "eligibility_reasons",
            "pricing_status",
            "message",
            "attribution_snapshot",
            "consent_snapshot",
            "sensitive_answer_count",
            "premium",
            "events",
            "application_reference",
            "submitted_at",
            "reviewed_at",
            "review_notes",
            "declined_reason",
            "expires_at",
            "withdrawn_at",
            "converted_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_answers(self, obj):
        return dict(obj.answers or {})

    def get_product_snapshot(self, obj):
        return public_snapshot(obj.product_snapshot)

    def get_sensitive_answer_count(self, obj):
        return SensitiveQuotationAnswer.objects.filter(quotation=obj).count()


class PublicQuotationSummarySerializer(serializers.ModelSerializer):
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    category_code = serializers.CharField(source="category_profile.stable_code", read_only=True)
    final_premium = serializers.SerializerMethodField()
    currency = serializers.SerializerMethodField()

    class Meta:
        model = DynamicQuotation
        fields = [
            "id",
            "reference",
            "insurer_name",
            "product_name",
            "category_code",
            "status",
            "currency",
            "final_premium",
            "message",
            "expires_at",
            "created_at",
        ]

    def get_final_premium(self, obj):
        calculation = getattr(obj, "premium_calculation", None)
        return str(calculation.final_premium) if calculation else None

    def get_currency(self, obj):
        calculation = getattr(obj, "premium_calculation", None)
        return calculation.currency if calculation else obj.currency


class PublicQuotationProductSerializer(serializers.ModelSerializer):
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True)
    category_code = serializers.CharField(source="category_profile.stable_code", read_only=True)

    class Meta:
        model = InsuranceProduct
        fields = [
            "id",
            "name",
            "code",
            "description",
            "insurer_name",
            "category_code",
            "target_customer_type",
            "product_features",
            "terms_and_conditions",
            "version",
            "published_at",
        ]


class ManualPremiumSerializer(serializers.Serializer):
    final_premium = serializers.DecimalField(max_digits=18, decimal_places=2)
    currency = serializers.CharField(max_length=3, min_length=3)
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_currency(self, value):
        value = value.upper()
        if not value.isalpha():
            raise ValidationError("currency must be a three-letter code")
        return value


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class ConvertQuotationSerializer(serializers.Serializer):
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class QuotationDocumentSerializer(serializers.ModelSerializer):
    file = ValidatedFileField(write_only=True)
    download_url = serializers.SerializerMethodField()
    uploaded_by_email = serializers.CharField(source="uploaded_by.email", read_only=True)

    class Meta:
        model = QuotationDocument
        fields = [
            "id",
            "quotation",
            "document_type",
            "file",
            "download_url",
            "original_name",
            "content_type",
            "size",
            "sensitivity",
            "scan_status",
            "uploaded_by_email",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "quotation",
            "download_url",
            "original_name",
            "content_type",
            "size",
            "scan_status",
            "uploaded_by_email",
            "created_at",
        ]

    def get_download_url(self, obj):
        request = self.context.get("request")
        if not request or not obj.file:
            return ""
        from django.urls import reverse

        return request.build_absolute_uri(
            reverse("dynamic-quotation-document-download", args=[str(obj.quotation_id), str(obj.pk)])
        )

    def create(self, validated_data):
        uploaded = validated_data["file"]
        request = self.context.get("request")
        quotation = get_object_or_404(DynamicQuotation, pk=self.context["quotation_pk"])
        return QuotationDocument.objects.create(
            quotation=quotation,
            uploaded_by=request.user if request else None,
            document_type=validated_data["document_type"],
            file=uploaded,
            original_name=uploaded.name,
            content_type=getattr(uploaded, "content_type", ""),
            size=uploaded.size,
            sensitivity=validated_data.get("sensitivity", QuotationDocument.Sensitivity.STANDARD),
        )


class DynamicApplicationSerializer(serializers.ModelSerializer):
    quotation_reference = serializers.CharField(source="quotation.reference", read_only=True)

    class Meta:
        model = DynamicApplication
        fields = [
            "id",
            "reference",
            "quotation",
            "quotation_reference",
            "customer",
            "insurer",
            "product",
            "product_version",
            "premium_calculation",
            "status",
            "notes",
            "submitted_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class CompareQuotationsSerializer(serializers.Serializer):
    quotation_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False, max_length=6)


class ConfigurationActionSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class ConfigStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=ConfigurationStatus.choices)
