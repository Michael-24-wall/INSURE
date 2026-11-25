from rest_framework import serializers

from .models import MultilinePolicy
from .renewal_models import MultilineRenewalCase
from .renewal_services import resolve_renewal_mode, sanitize_context_snapshot


DERIVED_FIELDS = {
    "customer",
    "insurer",
    "category_profile",
    "category_code",
    "status",
    "assigned_to",
    "created_by",
    "renewed_policy",
    "renewal_workflow",
    "reminder_sent_at",
    "quote_sent_at",
    "completed_at",
}


class MultilineRenewalCaseCreateSerializer(serializers.ModelSerializer):
    renewal_mode = serializers.CharField(required=False, allow_blank=True)
    context_snapshot = serializers.JSONField(required=False, default=dict)

    class Meta:
        model = MultilineRenewalCase
        fields = (
            "source_policy",
            "renewal_mode",
            "due_date",
            "requested_start_date",
            "requested_end_date",
            "notes",
            "context_snapshot",
        )

    def validate(self, attrs):
        forbidden = DERIVED_FIELDS.intersection(self.initial_data)
        if forbidden:
            raise serializers.ValidationError(
                {field: "This field is derived by the server and cannot be supplied." for field in sorted(forbidden)}
            )
        source_policy = attrs["source_policy"]
        attrs["renewal_mode"] = resolve_renewal_mode(source_policy.category_code, attrs.get("renewal_mode"))
        attrs["context_snapshot"] = sanitize_context_snapshot(attrs.get("context_snapshot"))
        return attrs


class MultilineRenewalCaseSerializer(serializers.ModelSerializer):
    source_policy_number = serializers.CharField(source="source_policy.policy_number", read_only=True)
    renewed_policy_number = serializers.CharField(source="renewed_policy.policy_number", read_only=True, allow_null=True)
    renewal_workflow_reference = serializers.CharField(source="renewal_workflow.reference", read_only=True, allow_null=True)
    customer_email = serializers.CharField(source="customer.email", read_only=True)
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True)
    category_name = serializers.CharField(source="category_profile.display_name", read_only=True)
    assigned_to_email = serializers.CharField(source="assigned_to.email", read_only=True, allow_null=True)
    created_by_email = serializers.CharField(source="created_by.email", read_only=True, allow_null=True)
    context_snapshot = serializers.JSONField(required=False)

    class Meta:
        model = MultilineRenewalCase
        fields = (
            "id",
            "source_policy",
            "source_policy_number",
            "renewed_policy",
            "renewed_policy_number",
            "renewal_workflow",
            "renewal_workflow_reference",
            "customer",
            "customer_email",
            "insurer",
            "insurer_name",
            "category_profile",
            "category_name",
            "category_code",
            "renewal_mode",
            "status",
            "assigned_to",
            "assigned_to_email",
            "created_by",
            "created_by_email",
            "due_date",
            "requested_start_date",
            "requested_end_date",
            "notes",
            "context_snapshot",
            "source_snapshot",
            "reminder_sent_at",
            "quote_sent_at",
            "completed_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "source_policy",
            "source_policy_number",
            "renewed_policy",
            "renewed_policy_number",
            "renewal_workflow",
            "renewal_workflow_reference",
            "customer",
            "customer_email",
            "insurer",
            "insurer_name",
            "category_profile",
            "category_name",
            "category_code",
            "renewal_mode",
            "status",
            "assigned_to",
            "assigned_to_email",
            "created_by",
            "created_by_email",
            "source_snapshot",
            "reminder_sent_at",
            "quote_sent_at",
            "completed_at",
            "created_at",
            "updated_at",
        )

    def validate_context_snapshot(self, value):
        return sanitize_context_snapshot(value)


class MultilineRenewalCaseCompleteSerializer(serializers.Serializer):
    renewed_policy = serializers.PrimaryKeyRelatedField(queryset=MultilinePolicy.objects.all())
    notes = serializers.CharField(required=False, allow_blank=True)


class MultilineRenewalStartSerializer(serializers.Serializer):
    answers = serializers.JSONField(required=False, default=dict)
    sensitive_answers = serializers.JSONField(required=False, default=dict)
    consent = serializers.JSONField(required=False, allow_null=True)

    def validate_answers(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("answers must be a JSON object.")
        return value

    def validate_sensitive_answers(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("sensitive_answers must be a JSON object.")
        return value
