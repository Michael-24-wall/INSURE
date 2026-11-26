from rest_framework import serializers

from .adapters import outbound_url_error
from .models import Integration, IntegrationLog, WebhookEvent
from .services import TAXPAYER_TYPE_CHOICES, normalize_kra_pin


class IntegrationSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    credentials = serializers.CharField(write_only=True, required=False, allow_blank=True)
    webhook_secret = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = Integration
        fields = (
            "id", "organization", "organization_name", "name", "provider_type", "base_url",
            "auth_type", "config", "timeout_seconds", "retry_limit", "is_enabled", "status",
            "last_tested_at", "last_error", "credentials", "webhook_secret", "created_at", "updated_at",
        )
        read_only_fields = ("id", "status", "last_tested_at", "last_error", "created_at", "updated_at")

    def validate_base_url(self, value):
        error = outbound_url_error(value)
        if error:
            raise serializers.ValidationError(error)
        return value

    def create(self, validated_data):
        credentials = validated_data.pop("credentials", "")
        webhook_secret = validated_data.pop("webhook_secret", "")
        integration = Integration.objects.create(**validated_data)
        if credentials:
            integration.set_credentials(credentials)
        if webhook_secret:
            integration.set_webhook_secret(webhook_secret)
        integration.save()
        return integration

    def update(self, instance, validated_data):
        credentials = validated_data.pop("credentials", None)
        webhook_secret = validated_data.pop("webhook_secret", None)
        for k, v in validated_data.items():
            setattr(instance, k, v)
        if credentials:
            instance.set_credentials(credentials)
        if webhook_secret:
            instance.set_webhook_secret(webhook_secret)
        instance.save()
        return instance


class IntegrationLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = IntegrationLog
        fields = (
            "id", "integration", "direction", "endpoint", "method", "request_payload",
            "response_payload", "status_code", "success", "duration_ms", "error", "attempt", "created_at",
        )
        read_only_fields = fields


class WebhookEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = WebhookEvent
        fields = ("id", "provider", "event_id", "event_type", "signature_valid", "processed", "processed_at", "error", "created_at")
        read_only_fields = fields


class KraPinVerifySerializer(serializers.Serializer):
    PURPOSE_CHOICES = (
        ("kyc", "KYC"),
        ("policy_application", "Policy application"),
        ("claims", "Claims"),
        ("onboarding", "Onboarding"),
    )

    kra_pin = serializers.CharField(max_length=11, min_length=11, trim_whitespace=True)
    purpose = serializers.ChoiceField(choices=PURPOSE_CHOICES)
    consent = serializers.BooleanField()

    def validate_kra_pin(self, value):
        from .kra_pin import KraPinFormatError, KraPinService

        try:
            return KraPinService().validate_format(value)
        except KraPinFormatError as exc:
            raise serializers.ValidationError(str(exc)) from None

    def validate_consent(self, value):
        if not value:
            raise serializers.ValidationError("Consent is required before checking taxpayer information.")
        return value


class KraPinVerificationResultSerializer(serializers.Serializer):
    status = serializers.CharField()
    response_code = serializers.CharField()
    message = serializers.CharField()
    pin_status = serializers.CharField()
    taxpayer_name = serializers.CharField()
    taxpayer_type = serializers.CharField()
    transaction_id = serializers.CharField()


class KraPinByIdLookupSerializer(serializers.Serializer):
    taxpayer_type = serializers.CharField(trim_whitespace=True)
    taxpayer_id = serializers.CharField(trim_whitespace=True)
    purpose = serializers.ChoiceField(choices=KraPinVerifySerializer.PURPOSE_CHOICES)
    consent = serializers.BooleanField()

    def validate_taxpayer_type(self, value):
        from .kra_pin_by_id import KraByIdFormatError, KraPinByIdService

        try:
            return KraPinByIdService().validate_taxpayer_type(value)
        except KraByIdFormatError as exc:
            raise serializers.ValidationError(str(exc)) from None

    def validate_taxpayer_id(self, value):
        from .kra_pin_by_id import KraByIdFormatError, KraPinByIdService

        try:
            return KraPinByIdService().validate_taxpayer_id(value)
        except KraByIdFormatError as exc:
            raise serializers.ValidationError(str(exc)) from None

    def validate_consent(self, value):
        if not value:
            raise serializers.ValidationError("Consent is required before looking up taxpayer information.")
        return value


class KraPinByIdLookupResultSerializer(serializers.Serializer):
    status = serializers.CharField()
    response_code = serializers.CharField()
    message = serializers.CharField()
    taxpayer_pin = serializers.CharField()
    taxpayer_name = serializers.CharField()
    taxpayer_type = serializers.CharField()
    request_id = serializers.CharField()


class KraVerifyIdentitySerializer(serializers.Serializer):
    kra_pin = serializers.CharField(max_length=20, required=False, allow_blank=True, trim_whitespace=True)
    national_id = serializers.CharField(max_length=100, required=False, allow_blank=True, trim_whitespace=True)
    taxpayer_type = serializers.ChoiceField(choices=TAXPAYER_TYPE_CHOICES, required=False, allow_blank=True)

    def validate_kra_pin(self, value):
        try:
            return normalize_kra_pin(value)
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from None

    def validate_national_id(self, value):
        return str(value or "").strip()

    def validate(self, attrs):
        kra_pin = attrs.get("kra_pin")
        national_id = attrs.get("national_id")
        taxpayer_type = attrs.get("taxpayer_type")
        if not kra_pin and not national_id and not taxpayer_type:
            raise serializers.ValidationError("kra_pin or national_id with taxpayer_type is required.")
        if bool(national_id) != bool(taxpayer_type):
            raise serializers.ValidationError(
                "national_id and taxpayer_type must be provided together."
            )
        return attrs
