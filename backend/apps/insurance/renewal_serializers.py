from rest_framework import serializers

from .renewal_models import RenewalCase


class RenewalCaseSerializer(serializers.ModelSerializer):
    policy_number = serializers.CharField(source="policy.policy_number", read_only=True)
    customer_email = serializers.CharField(source="policy.customer.email", read_only=True)
    insurer_name = serializers.CharField(source="policy.insurer.display_name", read_only=True)
    assigned_to_email = serializers.CharField(source="assigned_to.email", read_only=True, allow_null=True)
    created_by_email = serializers.CharField(source="created_by.email", read_only=True, allow_null=True)

    class Meta:
        model = RenewalCase
        fields = (
            "id",
            "policy",
            "policy_number",
            "customer_email",
            "insurer_name",
            "status",
            "assigned_to",
            "assigned_to_email",
            "due_date",
            "notes",
            "created_by",
            "created_by_email",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "policy",
            "policy_number",
            "customer_email",
            "insurer_name",
            "created_by",
            "created_by_email",
            "created_at",
            "updated_at",
        )


class RenewalCaseCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = RenewalCase
        fields = ("policy", "due_date", "notes")
