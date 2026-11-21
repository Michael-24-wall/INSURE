from rest_framework import serializers

from apps.accounts.models import User
from apps.insurance.models import Application

from .models import (
    ApplicationAssignment,
    ApplicationAssignmentHistory,
    ApplicationDocumentRequest,
    ApplicationStatusHistory,
    CommunicationEvent,
    CustomerNote,
)


class UserBriefSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "full_name"]
        read_only_fields = fields


class ApplicationAssignmentSerializer(serializers.ModelSerializer):
    assigned_to = UserBriefSerializer(read_only=True)
    assigned_by = UserBriefSerializer(read_only=True)
    previous_assignee = UserBriefSerializer(read_only=True)

    class Meta:
        model = ApplicationAssignment
        fields = [
            "id",
            "assigned_to",
            "assigned_by",
            "previous_assignee",
            "reason",
            "assigned_at",
            "is_active",
        ]
        read_only_fields = fields


class ApplicationAssignmentHistorySerializer(serializers.ModelSerializer):
    action_label = serializers.CharField(source="get_action_display", read_only=True)
    from_assignee = UserBriefSerializer(read_only=True)
    to_assignee = UserBriefSerializer(read_only=True)
    actor = UserBriefSerializer(read_only=True)

    class Meta:
        model = ApplicationAssignmentHistory
        fields = [
            "id",
            "action",
            "action_label",
            "from_assignee",
            "to_assignee",
            "actor",
            "reason",
            "occurred_at",
        ]
        read_only_fields = fields


class ApplicationStatusHistorySerializer(serializers.ModelSerializer):
    to_status_label = serializers.CharField(source="get_to_status_display", read_only=True)
    actor = UserBriefSerializer(read_only=True)

    class Meta:
        model = ApplicationStatusHistory
        fields = [
            "id",
            "from_status",
            "to_status",
            "to_status_label",
            "actor",
            "reason",
            "source",
            "occurred_at",
        ]
        read_only_fields = fields


class CommunicationEventSerializer(serializers.ModelSerializer):
    channel_label = serializers.CharField(source="get_channel_display", read_only=True)
    actor = UserBriefSerializer(read_only=True)

    class Meta:
        model = CommunicationEvent
        fields = [
            "id",
            "event",
            "channel",
            "channel_label",
            "subject",
            "message",
            "link",
            "actor",
            "created_at",
        ]
        read_only_fields = fields


class CustomerNoteSerializer(serializers.ModelSerializer):
    author = UserBriefSerializer(read_only=True)
    visibility_label = serializers.CharField(source="get_visibility_display", read_only=True)

    class Meta:
        model = CustomerNote
        fields = [
            "id",
            "application",
            "visibility",
            "visibility_label",
            "note",
            "author",
            "created_at",
        ]
        read_only_fields = ["id", "application", "visibility_label", "author", "created_at"]

    def validate_visibility(self, value):
        return value or CustomerNote.Visibility.INTERNAL


class DocumentRequestSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    requested_by = UserBriefSerializer(read_only=True)

    class Meta:
        model = ApplicationDocumentRequest
        fields = [
            "id",
            "name",
            "description",
            "reference",
            "status",
            "status_label",
            "reviewer_note",
            "due_at",
            "requested_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "status_label",
            "status",
            "reference",
            "reviewer_note",
            "requested_by",
            "created_at",
            "updated_at",
        ]


class CustomerDocumentRequestSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = ApplicationDocumentRequest
        fields = [
            "id",
            "application",
            "name",
            "description",
            "reference",
            "status",
            "status_label",
            "reviewer_note",
            "due_at",
            "created_at",
        ]
        read_only_fields = fields


class ApplicationCRMListSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.full_name", read_only=True)
    customer_email = serializers.CharField(source="customer.email", read_only=True)
    insurer_name = serializers.CharField(source="quotation.insurer.display_name", read_only=True)
    product_name = serializers.CharField(source="quotation.product.name", read_only=True)
    premium = serializers.DecimalField(
        source="quotation.premium", max_digits=14, decimal_places=2, read_only=True
    )
    assignee = serializers.SerializerMethodField(read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Application
        fields = [
            "id",
            "application_number",
            "status",
            "status_label",
            "customer",
            "customer_name",
            "customer_email",
            "insurer_name",
            "product_name",
            "premium",
            "submitted_at",
            "created_at",
            "updated_at",
            "assignee",
        ]
        read_only_fields = fields

    def get_assignee(self, obj):
        assignment = getattr(obj, "crm_assignment", None)
        return UserBriefSerializer(assignment.assigned_to).data if assignment and assignment.assigned_to else None


class ApplicationCRMDetailSerializer(ApplicationCRMListSerializer):
    review_notes = serializers.CharField(read_only=True)
    reviewed_at = serializers.DateTimeField(read_only=True)
    assignment = serializers.SerializerMethodField(read_only=True)
    status_history = ApplicationStatusHistorySerializer(many=True, read_only=True)
    assignment_history = ApplicationAssignmentHistorySerializer(many=True, read_only=True)
    communications = CommunicationEventSerializer(many=True, read_only=True)
    document_requests = DocumentRequestSerializer(many=True, read_only=True)
    notes = CustomerNoteSerializer(many=True, read_only=True)
    allowed_transitions = serializers.SerializerMethodField(read_only=True)
    permissions = serializers.SerializerMethodField(read_only=True)

    class Meta(ApplicationCRMListSerializer.Meta):
        fields = ApplicationCRMListSerializer.Meta.fields + [
            "review_notes",
            "reviewed_at",
            "assignment",
            "status_history",
            "assignment_history",
            "communications",
            "document_requests",
            "notes",
            "allowed_transitions",
            "permissions",
        ]

    def get_assignment(self, obj):
        assignment = getattr(obj, "crm_assignment", None)
        return ApplicationAssignmentSerializer(assignment).data if assignment else None

    def get_allowed_transitions(self, obj):
        from .services import ALLOWED_TRANSITIONS

        return [
            {"value": value, "label": label}
            for value, label in Application.Status.choices
            if value in ALLOWED_TRANSITIONS.get(obj.status, set())
        ]

    def get_permissions(self, obj):
        from .permissions import can_manage_assignments, can_manage_notes
        from .services import application_insurer

        insurer = application_insurer(obj)
        return {
            "can_assign": can_manage_assignments(self.context["request"].user, insurer),
            "can_transition": can_manage_notes(self.context["request"].user, insurer),
            "can_add_note": can_manage_notes(self.context["request"].user, insurer),
        }


class CustomerJourneySerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    insurer_name = serializers.CharField(source="quotation.insurer.display_name", read_only=True)
    product_name = serializers.CharField(source="quotation.product.name", read_only=True)
    policy_number = serializers.CharField(source="policy.policy_number", read_only=True, default=None)
    policy_status = serializers.CharField(source="policy.status", read_only=True, default=None)
    policy_issued_at = serializers.DateTimeField(source="policy.issued_at", read_only=True, default=None)
    status_history = ApplicationStatusHistorySerializer(many=True, read_only=True)
    communications = CommunicationEventSerializer(many=True, read_only=True)
    document_requests = CustomerDocumentRequestSerializer(many=True, read_only=True)

    class Meta:
        model = Application
        fields = [
            "id",
            "application_number",
            "status",
            "status_label",
            "insurer_name",
            "product_name",
            "submitted_at",
            "created_at",
            "updated_at",
            "policy_number",
            "policy_status",
            "policy_issued_at",
            "status_history",
            "communications",
            "document_requests",
        ]
        read_only_fields = fields


class AssignApplicationSerializer(serializers.Serializer):
    user_id = serializers.UUIDField()
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class UnassignApplicationSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class TransitionApplicationSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Application.Status.choices)
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class EscalateApplicationSerializer(serializers.Serializer):
    reason = serializers.CharField()
    user_id = serializers.UUIDField(required=False, allow_null=True)


class CreateDocumentRequestSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=160)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    due_at = serializers.DateTimeField(required=False, allow_null=True)


class ApplicationDocumentRequestUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=ApplicationDocumentRequest.Status.choices)
    reference = serializers.CharField(required=False, allow_blank=True, default="")
    reviewer_note = serializers.CharField(required=False, allow_blank=True, default="")


class UpdateDocumentRequestSerializer(ApplicationDocumentRequestUpdateSerializer):
    pass


class SubmitCustomerDocumentSerializer(serializers.Serializer):
    reference = serializers.CharField(required=False, allow_blank=True, default="")
