from rest_framework import serializers

from .models import MultilinePolicy


class MultilinePolicySerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category_profile.display_name", read_only=True)
    customer_email = serializers.EmailField(source="customer.email", read_only=True)
    customer_name = serializers.CharField(source="customer.full_name", read_only=True)
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    workflow_reference = serializers.CharField(source="workflow.reference", read_only=True)
    application_reference = serializers.CharField(source="application.reference", read_only=True)
    certificate_url = serializers.SerializerMethodField()

    class Meta:
        model = MultilinePolicy
        fields = (
            "id", "reference", "policy_number", "workflow_reference", "application_reference",
            "customer", "customer_name", "customer_email", "insurer", "insurer_name", "product",
            "product_name", "product_version", "category_profile", "category_name", "category_code",
            "start_date", "end_date", "premium", "currency", "sum_insured", "status", "issued_at",
            "provider_reference", "certificate_url", "schedule_snapshot", "conditions_snapshot",
            "product_snapshot", "created_at", "updated_at",
        )
        read_only_fields = fields

    def get_certificate_url(self, obj):
        if not obj.certificate:
            return ""
        request = self.context.get("request")
        url = obj.certificate.url
        return request.build_absolute_uri(url) if request else url


class PolicyIssueSerializer(serializers.Serializer):
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    provider_reference = serializers.CharField(max_length=120, required=False, allow_blank=True)

    def validate(self, attrs):
        if attrs["end_date"] <= attrs["start_date"]:
            raise serializers.ValidationError({"end_date": "The end date must be after the start date."})
        return attrs
