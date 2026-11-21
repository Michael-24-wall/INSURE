from django.conf import settings
from rest_framework import serializers

from apps.broker_network.models import BrokerProfile
from apps.insurance.models import Insurer

from .models import (
    AttributionChangeRequest,
    AttributionHistory,
    BrokerReferralCode,
    CustomerAttribution,
    CustomerReferral,
    ReferralValidationAttempt,
    WorkflowAttribution,
)


def mask_email(value):
    if not value or "@" not in value:
        return ""
    name, domain = value.split("@", 1)
    visible = name[:2] if len(name) > 2 else name[:1]
    return f"{visible}{'*' * max(1, len(name) - len(visible))}@{domain}"


class BrokerReferralCodeCreateSerializer(serializers.Serializer):
    insurer = serializers.PrimaryKeyRelatedField(queryset=Insurer.objects.all())
    label = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    expires_at = serializers.DateTimeField(required=False, allow_null=True)

    def validate_expires_at(self, value):
        from django.utils import timezone

        if value and value <= timezone.now():
            raise serializers.ValidationError("Referral code expiry must be in the future.")
        return value


class BrokerReferralCodeSerializer(serializers.ModelSerializer):
    broker_name = serializers.CharField(source="broker.display_name", read_only=True)
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True)
    referral_url = serializers.SerializerMethodField()
    is_usable = serializers.BooleanField(read_only=True)

    class Meta:
        model = BrokerReferralCode
        fields = (
            "id",
            "reference",
            "code",
            "referral_url",
            "broker",
            "broker_name",
            "insurer",
            "insurer_name",
            "label",
            "status",
            "expires_at",
            "is_usable",
            "last_used_at",
            "created_at",
        )
        read_only_fields = fields

    def get_referral_url(self, obj):
        base = settings.FRONTEND_URL.rstrip("/")
        return f"{base}/register?ref={obj.code}"


class PublicReferralSerializer(serializers.Serializer):
    broker_name = serializers.CharField()
    insurer_name = serializers.CharField()
    label = serializers.CharField()
    expires_at = serializers.DateTimeField(allow_null=True)


class AttributionHistorySerializer(serializers.ModelSerializer):
    changed_by_email = serializers.EmailField(source="changed_by.email", read_only=True, allow_null=True)

    class Meta:
        model = AttributionHistory
        fields = ("id", "from_status", "to_status", "reason", "changed_by_email", "created_at")
        read_only_fields = fields


class CustomerAttributionSerializer(serializers.ModelSerializer):
    broker_name = serializers.CharField(source="broker.display_name", read_only=True)
    broker_number = serializers.CharField(source="broker.broker_number", read_only=True)
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True)
    referral_reference = serializers.CharField(source="referral.reference", read_only=True, allow_null=True)
    history = AttributionHistorySerializer(many=True, read_only=True)

    class Meta:
        model = CustomerAttribution
        fields = (
            "id",
            "reference",
            "customer",
            "broker",
            "broker_name",
            "broker_number",
            "insurer",
            "insurer_name",
            "referral_reference",
            "source",
            "status",
            "consent_granted",
            "consent_method",
            "consent_text",
            "consent_version",
            "consent_at",
            "attributed_at",
            "attributed_by_process",
            "reason",
            "history",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class WorkflowAttributionSummarySerializer(serializers.ModelSerializer):
    quotation_request_number = serializers.CharField(
        source="quotation_request.request_number", read_only=True, allow_null=True
    )
    application_number = serializers.CharField(source="application.application_number", read_only=True, allow_null=True)
    application_status = serializers.CharField(source="application.status", read_only=True, allow_null=True)
    broker_name = serializers.CharField(source="broker.display_name", read_only=True, allow_null=True)
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True, allow_null=True)

    class Meta:
        model = WorkflowAttribution
        fields = (
            "id",
            "source",
            "referral_source",
            "quotation_request_number",
            "application_number",
            "application_status",
            "broker_name",
            "insurer_name",
            "attributed_at",
            "consent_reference",
        )
        read_only_fields = fields


class CustomerReferralSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.full_name", read_only=True)
    customer_email_masked = serializers.SerializerMethodField()
    broker_name = serializers.CharField(source="broker.display_name", read_only=True)
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True)
    workflow_records = WorkflowAttributionSummarySerializer(
        source="workflow_attributions", many=True, read_only=True
    )

    class Meta:
        model = CustomerReferral
        fields = (
            "id",
            "reference",
            "code_value",
            "broker",
            "broker_name",
            "insurer",
            "insurer_name",
            "customer",
            "customer_name",
            "customer_email_masked",
            "source",
            "status",
            "consent_granted",
            "consent_method",
            "consent_at",
            "attributed_at",
            "workflow_records",
            "created_at",
        )
        read_only_fields = fields

    def get_customer_email_masked(self, obj):
        return mask_email(obj.customer.email if obj.customer_id else "")


class AdminCustomerReferralSerializer(CustomerReferralSerializer):
    customer_email = serializers.EmailField(source="customer.email", read_only=True)

    class Meta(CustomerReferralSerializer.Meta):
        fields = CustomerReferralSerializer.Meta.fields + ("customer_email",)


class AttributionChangeRequestCreateSerializer(serializers.Serializer):
    attribution = serializers.PrimaryKeyRelatedField(queryset=CustomerAttribution.objects.all())
    action = serializers.ChoiceField(choices=AttributionChangeRequest.Action.choices)
    reason = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")
    referral_code = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")
    confirm_customer = serializers.BooleanField()

    def validate(self, attrs):
        if not attrs.get("confirm_customer"):
            raise serializers.ValidationError({"confirm_customer": "Customer confirmation is required."})
        if attrs["action"] == AttributionChangeRequest.Action.REPLACE and not attrs.get("referral_code"):
            raise serializers.ValidationError({"referral_code": "A new referral code is required for a replacement."})
        return attrs


class AttributionChangeRequestSerializer(serializers.ModelSerializer):
    reference = serializers.CharField(read_only=True)
    customer_email = serializers.EmailField(source="customer.email", read_only=True)
    attribution_reference = serializers.CharField(source="attribution.reference", read_only=True)
    current_broker_name = serializers.CharField(source="attribution.broker.display_name", read_only=True)
    new_broker_name = serializers.CharField(source="new_referral.broker.display_name", read_only=True, allow_null=True)
    reviewed_by_email = serializers.EmailField(source="reviewed_by.email", read_only=True, allow_null=True)

    class Meta:
        model = AttributionChangeRequest
        fields = (
            "id",
            "reference",
            "customer",
            "customer_email",
            "attribution",
            "attribution_reference",
            "current_broker_name",
            "new_broker_name",
            "action",
            "reason",
            "customer_confirmed",
            "customer_confirmed_at",
            "customer_confirmation_method",
            "status",
            "reviewed_by_email",
            "reviewed_at",
            "review_notes",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class ChangeRequestReviewSerializer(serializers.Serializer):
    notes = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")


class WorkflowAttributionSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.full_name", read_only=True)
    customer_email = serializers.EmailField(source="customer.email", read_only=True)
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True, allow_null=True)
    broker_name = serializers.CharField(source="broker.display_name", read_only=True, allow_null=True)
    broker_number = serializers.CharField(source="broker.broker_number", read_only=True, allow_null=True)
    referral_reference = serializers.CharField(source="referral.reference", read_only=True, allow_null=True)
    attribution_reference = serializers.CharField(source="attribution.reference", read_only=True, allow_null=True)
    quotation_request_number = serializers.CharField(
        source="quotation_request.request_number", read_only=True, allow_null=True
    )
    application_number = serializers.CharField(source="application.application_number", read_only=True, allow_null=True)
    application_status = serializers.CharField(source="application.status", read_only=True, allow_null=True)

    class Meta:
        model = WorkflowAttribution
        fields = (
            "id",
            "customer",
            "customer_name",
            "customer_email",
            "insurer",
            "insurer_name",
            "broker",
            "broker_name",
            "broker_number",
            "referral_reference",
            "attribution_reference",
            "source",
            "referral_source",
            "quotation_request_number",
            "application_number",
            "application_status",
            "attributed_at",
            "consent_reference",
            "created_at",
        )
        read_only_fields = fields


class ReferralValidationAttemptSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReferralValidationAttempt
        fields = ("id", "code_fingerprint", "reason", "endpoint", "created_at")
        read_only_fields = fields
