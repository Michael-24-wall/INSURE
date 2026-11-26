from rest_framework import serializers

from .models import Commission, InsurerPaymentSetting, Payment, Refund, Transaction
from .services import validate_no_secret_payload


class TransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Transaction
        fields = ("id", "payment", "type", "amount", "status", "reference", "raw_response", "created_at")
        read_only_fields = fields


class RefundSerializer(serializers.ModelSerializer):
    class Meta:
        model = Refund
        fields = (
            "id", "payment", "amount", "reason", "status", "reference", "idempotency_key",
            "processed_by", "completed_at", "created_at",
        )
        read_only_fields = fields


class PaymentSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_name = serializers.CharField(source="user.full_name", read_only=True)
    application_number = serializers.CharField(source="application.application_number", read_only=True)
    dynamic_application_number = serializers.CharField(source="dynamic_application.reference", read_only=True)
    policy_number = serializers.CharField(source="policy.policy_number", read_only=True)
    claim_number = serializers.CharField(source="claim.claim_number", read_only=True)
    transactions = TransactionSerializer(many=True, read_only=True)
    refunds = RefundSerializer(many=True, read_only=True)
    can_verify = serializers.SerializerMethodField()
    insurer_name = serializers.SerializerMethodField()
    direct_to_insurer = serializers.SerializerMethodField()

    class Meta:
        model = Payment
        fields = (
            "id", "reference", "user", "user_email", "user_name", "purpose", "application",
            "application_number", "dynamic_application", "dynamic_application_number",
            "product", "legacy_product",
            "policy", "policy_number", "claim", "claim_number",
            "inspection", "insurer", "insurer_name", "direct_to_insurer",
            "amount", "currency", "method", "status", "provider",
            "provider_reference", "checkout_request_id", "merchant_reference", "phone",
            "idempotency_key", "metadata", "failure_reason", "verified_at", "receipt_number",
            "destination_snapshot", "provider_evidence", "confirmation_source",
            "reconciliation_reference", "reconciliation_source", "reconciled_at",
            "transactions", "refunds", "can_verify", "created_at", "updated_at",
        )
        read_only_fields = fields

    def get_can_verify(self, obj):
        return obj.status in {Payment.Status.PENDING, Payment.Status.PROCESSING}

    def get_insurer_name(self, obj):
        return obj.insurer.display_name if obj.insurer_id else None

    def get_direct_to_insurer(self, obj):
        return bool(obj.payment_setting_id or (obj.metadata or {}).get("direct_to_insurer"))


class InsurerPaymentSettingSerializer(serializers.ModelSerializer):
    insurer_name = serializers.SerializerMethodField()

    class Meta:
        model = InsurerPaymentSetting
        fields = (
            "id", "insurer", "insurer_name", "method", "status", "enabled", "currency",
            "paybill", "bank", "account", "checkout_url", "instructions", "secret_reference",
            "callback_url_hint", "allowlist_documented", "callback_auth_reference",
            "callback_ip_allowlist", "verified_by", "verified_at", "updated_by",
            "created_at", "updated_at",
        )
        read_only_fields = (
            "id", "insurer_name", "status", "verified_by", "verified_at", "updated_by",
            "created_at", "updated_at",
        )

    def get_insurer_name(self, obj):
        return obj.insurer.display_name if obj.insurer_id else None

    def validate(self, attrs):
        allowed = {
            "insurer", "method", "enabled", "currency", "paybill", "bank", "account",
            "checkout_url", "instructions", "secret_reference", "callback_url_hint",
            "allowlist_documented", "callback_auth_reference", "callback_ip_allowlist",
        }
        unexpected = set(self.initial_data or {}) - allowed
        if unexpected:
            raise serializers.ValidationError({"detail": "Unsupported fields are not permitted."})
        validate_no_secret_payload(self.initial_data)

        def current(name):
            if name in attrs:
                return attrs[name]
            return getattr(self.instance, name, None) if self.instance else None

        values = {
            name: current(name)
            for name in (
                "method", "currency", "paybill", "bank", "account", "checkout_url", "instructions",
            )
        }
        if values["currency"] != "KES":
            raise serializers.ValidationError({"currency": "Only KES is supported."})
        if not (values["instructions"] or "").strip():
            raise serializers.ValidationError({"instructions": "Public instructions are required."})
        requirements = {
            InsurerPaymentSetting.Method.MPESA: (("paybill", "Paybill is required for M-Pesa."), ("account", "An account reference is required for M-Pesa.")),
            InsurerPaymentSetting.Method.BANK: (("bank", "A bank name is required for bank transfer."), ("account", "An account is required for bank transfer.")),
            InsurerPaymentSetting.Method.CARD: (("checkout_url", "A public checkout URL is required for card payments."), ("account", "A public merchant account is required for card payments.")),
        }
        for field, message in requirements.get(values["method"], ()):
            if not (values[field] or "").strip():
                raise serializers.ValidationError({field: message})
        attrs["status"] = InsurerPaymentSetting.Status.UNVERIFIED
        attrs["verified_by"] = None
        attrs["verified_at"] = None
        return attrs


class DirectPaymentMethodSerializer(serializers.ModelSerializer):
    class Meta:
        model = InsurerPaymentSetting
        fields = ("method", "currency", "paybill", "bank", "account", "checkout_url", "instructions")
        read_only_fields = fields


class InsurerSettingReviewSerializer(serializers.Serializer):
    reviewer = serializers.UUIDField()

    def validate(self, attrs):
        if set(self.initial_data or {}) - {"reviewer"}:
            raise serializers.ValidationError({"detail": "Only reviewer is accepted."})
        return attrs


class InitiatePaymentSerializer(serializers.Serializer):
    application = serializers.UUIDField(required=False)
    dynamic_application = serializers.UUIDField(required=False)
    method = serializers.ChoiceField(choices=Payment.Method.choices)
    phone = serializers.CharField(max_length=30, required=False, allow_blank=True)

    def validate(self, attrs):
        if bool(attrs.get("application")) == bool(attrs.get("dynamic_application")):
            raise serializers.ValidationError("Provide exactly one application or dynamic_application.")
        return attrs


class DirectInitiatePaymentSerializer(InitiatePaymentSerializer):
    def validate(self, attrs):
        attrs = super().validate(attrs)
        allowed = {"application", "dynamic_application", "method", "phone"}
        if set(self.initial_data or {}) - allowed:
            raise serializers.ValidationError({"detail": "Direct payments cannot alter the destination."})
        return attrs


class VerifyPaymentSerializer(serializers.Serializer):
    provider_reference = serializers.CharField(max_length=120)
    notes = serializers.CharField(required=False, allow_blank=True)


class RefundCreateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    reason = serializers.CharField()

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Refund amount must be positive.")
        return value


class CommissionSerializer(serializers.ModelSerializer):
    policy_number = serializers.CharField(source="policy.policy_number", read_only=True)
    agent_name = serializers.CharField(source="agent.full_name", read_only=True)
    agent_email = serializers.EmailField(source="agent.email", read_only=True)
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    dealership_name = serializers.CharField(source="dealership.name", read_only=True)

    class Meta:
        model = Commission
        fields = (
            "id", "policy", "policy_number", "agent", "agent_name", "agent_email",
            "organization", "organization_name", "dealership", "dealership_name",
            "rate", "amount", "status", "paid_at", "notes", "created_at",
        )
        read_only_fields = ("id", "policy_number", "agent_name", "agent_email", "organization_name", "dealership_name", "paid_at", "created_at")


class CommissionCreateSerializer(serializers.Serializer):
    policy = serializers.UUIDField()
    agent = serializers.UUIDField(required=False)
    rate = serializers.DecimalField(max_digits=5, decimal_places=2, required=False)
    notes = serializers.CharField(required=False, allow_blank=True)
