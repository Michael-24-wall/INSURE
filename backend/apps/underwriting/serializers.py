from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from apps.dynamic_quotation.models import QuotationDocument
from apps.organizations.models import Membership

from .models import (
    AssessmentStatus,
    Decision,
    UnderwritingAssessment,
    UnderwritingAssessmentModule,
    UnderwritingAuthority,
    UnderwritingCondition,
    UnderwritingDocumentRequirement,
    UnderwritingEvent,
    UnderwritingRuleSet,
)
from .permissions import viewer_is_internal
from .schemas import validate_assessment_module_definition, validate_rule_set_definition


class ConfigurationActionSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class RuleSetSerializer(serializers.ModelSerializer):
    category_code = serializers.CharField(source="category_profile.stable_code", read_only=True)
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True)

    class Meta:
        model = UnderwritingRuleSet
        fields = [
            "id",
            "insurer",
            "insurer_name",
            "product",
            "category_profile",
            "category_code",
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
            "category_code",
            "status",
            "submitted_at",
            "reviewed_at",
            "approved_at",
            "rejected_at",
            "rejection_reason",
            "created_at",
            "updated_at",
        ]
        validators = []

    def validate_definition(self, value):
        try:
            validate_rule_set_definition(value)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return value

    def validate(self, attrs):
        insurer = attrs.get("insurer", getattr(self.instance, "insurer", None))
        product = attrs.get("product", getattr(self.instance, "product", None))
        category = attrs.get("category_profile", getattr(self.instance, "category_profile", None))
        if product and insurer and product.insurer_id != insurer.id:
            raise ValidationError("The product does not belong to the selected insurer")
        if product and category and product.category_profile_id != category.id:
            raise ValidationError("The product does not belong to the selected category")
        if insurer and not product:
            raise ValidationError("Insurer-specific rule sets must be linked to a product")
        return attrs


class ModuleSerializer(serializers.ModelSerializer):
    category_code = serializers.CharField(source="category_profile.stable_code", read_only=True)

    class Meta:
        model = UnderwritingAssessmentModule
        fields = ["id", "category_profile", "category_code", "version", "active", "definition", "created_at", "updated_at"]
        read_only_fields = fields

    def validate_definition(self, value):
        try:
            validate_assessment_module_definition(value)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return value


class AuthoritySerializer(serializers.ModelSerializer):
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True)
    category_code = serializers.CharField(source="category_profile.stable_code", read_only=True)

    class Meta:
        model = UnderwritingAuthority
        fields = [
            "id",
            "insurer",
            "insurer_name",
            "category_profile",
            "category_code",
            "role",
            "can_review",
            "can_approve",
            "can_decline",
            "max_sum_insured",
            "active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "insurer_name", "category_code", "created_at", "updated_at"]

    def validate_max_sum_insured(self, value):
        if isinstance(value, float):
            raise ValidationError("Use a decimal string or integer for monetary values")
        return value

    def validate_role(self, value):
        if value not in Membership.Role.values:
            raise ValidationError("Unsupported insurer role")
        return value


class AssessmentCreateSerializer(serializers.Serializer):
    application = serializers.UUIDField()


class EventSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.email", read_only=True, allow_null=True)

    class Meta:
        model = UnderwritingEvent
        fields = ["id", "action", "from_status", "to_status", "reason", "metadata", "actor_name", "created_at"]
        read_only_fields = fields

    def to_representation(self, instance):
        data = super().to_representation(instance)
        assessment = instance.assessment
        request = self.context.get("request")
        if not request or not viewer_is_internal(request.user, assessment):
            data.pop("reason", None)
            data.pop("metadata", None)
        return data


class DocumentRequirementSerializer(serializers.ModelSerializer):
    submitted_file_name = serializers.CharField(source="submitted_document.original_name", read_only=True, allow_null=True)

    class Meta:
        model = UnderwritingDocumentRequirement
        fields = [
            "id",
            "assessment",
            "key",
            "document_type",
            "label",
            "instructions",
            "required",
            "sensitivity",
            "status",
            "due_at",
            "submitted_document",
            "submitted_file_name",
            "submitted_at",
            "reviewed_at",
            "reviewer_note",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "submitted_document",
            "submitted_file_name",
            "submitted_at",
            "reviewed_at",
            "reviewer_note",
            "created_at",
            "updated_at",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        if not request or not viewer_is_internal(request.user, instance.assessment):
            data.pop("reviewer_note", None)
        return data


class DocumentRequirementCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = UnderwritingDocumentRequirement
        fields = [
            "id",
            "assessment",
            "key",
            "document_type",
            "label",
            "instructions",
            "required",
            "sensitivity",
            "due_at",
            "status",
            "submitted_document",
            "submitted_at",
            "reviewed_by",
            "reviewed_at",
            "reviewer_note",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "submitted_document",
            "submitted_at",
            "reviewed_by",
            "reviewed_at",
            "reviewer_note",
            "created_at",
            "updated_at",
        ]


class ConditionSerializer(serializers.ModelSerializer):
    class Meta:
        model = UnderwritingCondition
        fields = [
            "id",
            "assessment",
            "kind",
            "title",
            "description",
            "required_action",
            "status",
            "due_at",
            "reviewed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "assessment", "status", "reviewed_at", "created_at", "updated_at"]


class AssessmentSerializer(serializers.ModelSerializer):
    application_reference = serializers.CharField(source="application.reference", read_only=True)
    category_code = serializers.CharField(source="category_profile.stable_code", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True)
    questionnaire_version = serializers.IntegerField(source="questionnaire_schema.version", read_only=True)
    rule_set_version = serializers.IntegerField(source="rule_set.version", read_only=True, allow_null=True)
    assigned_to_name = serializers.CharField(source="assigned_to.email", read_only=True, allow_null=True)
    events = EventSerializer(many=True, read_only=True)
    conditions = ConditionSerializer(many=True, read_only=True)
    document_requirements = DocumentRequirementSerializer(many=True, read_only=True)

    class Meta:
        model = UnderwritingAssessment
        fields = [
            "id",
            "reference",
            "application",
            "application_reference",
            "quotation",
            "customer",
            "insurer",
            "insurer_name",
            "product",
            "product_name",
            "product_version",
            "category_profile",
            "category_code",
            "questionnaire_schema",
            "questionnaire_version",
            "module",
            "rule_set",
            "rule_set_version",
            "status",
            "assigned_to",
            "assigned_to_name",
            "assigned_at",
            "assignment_reason",
            "input_snapshot",
            "product_snapshot",
            "questionnaire_snapshot",
            "module_snapshot",
            "rule_snapshot",
            "sensitive_answer_count",
            "recommendation",
            "assessment_summary",
            "decision",
            "decision_reason",
            "decision_notes",
            "authority_role",
            "decided_by",
            "decided_at",
            "expires_at",
            "created_at",
            "updated_at",
            "events",
            "conditions",
            "document_requirements",
        ]
        read_only_fields = fields

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        if request and viewer_is_internal(request.user, instance):
            return data
        for key in [
            "customer",
            "product_version",
            "questionnaire_schema",
            "module",
            "rule_set",
            "assigned_to",
            "assignment_reason",
            "input_snapshot",
            "product_snapshot",
            "questionnaire_snapshot",
            "module_snapshot",
            "rule_snapshot",
            "recommendation",
            "assessment_summary",
            "decision_reason",
            "decision_notes",
            "authority_role",
            "decided_by",
        ]:
            data.pop(key, None)
        data["customer_summary"] = self._customer_summary(instance)
        return data

    def _customer_summary(self, instance):
        if instance.decision == Decision.APPROVED_WITH_CONDITIONS:
            return "Approved subject to the listed conditions."
        if instance.decision == Decision.DECLINED:
            return "A decline decision has been recorded. Contact your insurer for the recorded reason."
        if instance.decision == Decision.PENDING_EXTERNAL_ASSESSMENT:
            return "An external assessment is required before a final decision."
        if instance.status == AssessmentStatus.ADDITIONAL_INFORMATION_REQUIRED:
            return "Additional information is required. Upload the requested documents from your application."
        if instance.status == AssessmentStatus.REFERRED:
            return "The case has been referred for further underwriting review."
        if instance.status in {AssessmentStatus.APPROVED, AssessmentStatus.WITHDRAWN, AssessmentStatus.EXPIRED}:
            return f"Current status: {instance.get_status_display()}."
        return "Your underwriting review is in progress."


class ActionSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class DocumentReviewSerializer(serializers.Serializer):
    verified = serializers.BooleanField()
    note = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        attrs["note"] = (attrs.get("note") or "").strip()
        if not attrs["verified"] and not attrs["note"]:
            raise ValidationError({"note": "A reason is required when rejecting a document."})
        return attrs


class AssignSerializer(serializers.Serializer):
    user = serializers.UUIDField()
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class SubmitDocumentSerializer(serializers.Serializer):
    document = serializers.UUIDField()

    def validate_document(self, value):
        if not QuotationDocument.objects.filter(pk=value).exists():
            raise ValidationError("The selected document does not exist")
        return value


class DecisionSerializer(serializers.Serializer):
    outcome = serializers.ChoiceField(choices=Decision.choices)
    reason = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    conditions = serializers.ListField(child=serializers.DictField(), required=False, default=list)

    def validate_conditions(self, value):
        try:
            validate_rule_set_definition({"conditions": value})
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return value


class ConditionActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["satisfy", "waive"])
