from rest_framework import serializers

from apps.accounts.models import User
from apps.common.fields import ValidatedFileField
from apps.dynamic_quotation.models import DynamicApplication
from apps.insurance.models import Application as LegacyMotorApplication

from .models import (
    ApplicationCategoryData,
    ApplicationDecision,
    ApplicationDocument,
    ApplicationDocumentRequirement,
    ApplicationIssuanceHandoff,
    ApplicationNote,
    ApplicationWorkflow,
    ApplicationWorkflowEvent,
    WorkflowStatus,
)
from .permissions import can_view_internal_application_data, can_view_sensitive_document
from .services import issuance_readiness, note_queryset_for


class UserSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "full_name", "role"]
        read_only_fields = fields


class ApplicationSummarySerializer(serializers.ModelSerializer):
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    category = serializers.CharField(source="product.category_profile.stable_code", read_only=True)

    class Meta:
        model = DynamicApplication
        fields = ["id", "reference", "status", "insurer_name", "product_name", "category", "submitted_at"]
        read_only_fields = fields


class BrokerSummarySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    display_name = serializers.CharField()
    broker_number = serializers.CharField()


class IssuanceReadinessSerializer(serializers.Serializer):
    ready = serializers.BooleanField()
    blockers = serializers.ListField(child=serializers.DictField())


class ApplicationWorkflowSerializer(serializers.ModelSerializer):
    application = ApplicationSummarySerializer(read_only=True)
    category_profile_name = serializers.CharField(source="category_profile.display_name", read_only=True)
    assigned_to = UserSummarySerializer(read_only=True)
    broker = serializers.SerializerMethodField()
    readiness = serializers.SerializerMethodField()
    latest_decision = serializers.SerializerMethodField()

    class Meta:
        model = ApplicationWorkflow
        fields = [
            "id",
            "reference",
            "application",
            "category_code",
            "category_profile_name",
            "status",
            "application_schema_version",
            "quotation_schema_version",
            "product_version_number",
            "underwriting_reference",
            "assigned_to",
            "broker",
            "submitted_at",
            "expires_at",
            "last_transition_at",
            "readiness",
            "latest_decision",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_broker(self, obj):
        broker = obj.broker
        if not broker:
            return None
        return BrokerSummarySerializer(broker).data

    def get_readiness(self, obj):
        return IssuanceReadinessSerializer(issuance_readiness(obj)).data

    def get_latest_decision(self, obj):
        decision = obj.decisions.first()
        if not decision:
            return None
        request = self.context.get("request")
        user = request.user if request else None
        data = {"outcome": decision.outcome, "decided_at": decision.decided_at}
        if can_view_internal_application_data(user, obj):
            data.update(
                {
                    "reason": decision.reason,
                    "authority_role": decision.authority_role,
                }
            )
        elif user and user.is_authenticated and obj.customer_id == user.id and decision.reason:
            data["reason"] = decision.reason
        return data


class ApplicationCategoryDataSerializer(serializers.ModelSerializer):
    updated_by = UserSummarySerializer(read_only=True)

    class Meta:
        model = ApplicationCategoryData
        fields = ["schema_code", "schema_version", "data", "completeness", "updated_by", "updated_at"]
        read_only_fields = fields

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        user = request.user if request else None
        workflow = instance.workflow
        if user and user.is_authenticated and workflow.customer_id == user.id:
            return data
        if can_view_internal_application_data(user, workflow):
            return data
        data.pop("data", None)
        return data


class ApplicationDocumentSummarySerializer(serializers.ModelSerializer):
    download_endpoint = serializers.SerializerMethodField()
    reviewer_note = serializers.SerializerMethodField()

    class Meta:
        model = ApplicationDocument
        fields = [
            "id",
            "requirement",
            "document_type",
            "original_name",
            "content_type",
            "size",
            "sensitivity",
            "verification_status",
            "version",
            "is_current",
            "uploaded_by",
            "verified_at",
            "reviewer_note",
            "download_endpoint",
            "created_at",
        ]
        read_only_fields = fields

    def get_download_endpoint(self, obj):
        return f"/api/v1/applications/workflows/{obj.workflow_id}/documents/{obj.id}/download/"

    def get_reviewer_note(self, obj):
        request = self.context.get("request")
        user = request.user if request else None
        if can_view_internal_application_data(user, obj.workflow):
            return obj.reviewer_note
        if (
            user
            and user.is_authenticated
            and obj.workflow.customer_id == user.id
            and obj.verification_status == ApplicationDocument.VerificationStatus.REJECTED
        ):
            return obj.reviewer_note
        return None


class ApplicationDocumentSerializer(serializers.ModelSerializer):
    file = ValidatedFileField(write_only=True)
    requirement = serializers.PrimaryKeyRelatedField(
        queryset=ApplicationDocumentRequirement.objects.all(), required=False, allow_null=True
    )
    uploaded_by = UserSummarySerializer(read_only=True)
    download_endpoint = serializers.SerializerMethodField()

    class Meta:
        model = ApplicationDocument
        fields = [
            "id",
            "requirement",
            "document_type",
            "file",
            "original_name",
            "content_type",
            "size",
            "sensitivity",
            "verification_status",
            "version",
            "is_current",
            "uploaded_by",
            "verified_at",
            "reviewer_note",
            "download_endpoint",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "original_name",
            "content_type",
            "size",
            "sensitivity",
            "verification_status",
            "version",
            "is_current",
            "uploaded_by",
            "verified_at",
            "reviewer_note",
            "download_endpoint",
            "created_at",
        ]

    def get_download_endpoint(self, obj):
        return f"/api/v1/applications/workflows/{obj.workflow_id}/documents/{obj.id}/download/"


class ApplicationDocumentRequirementSerializer(serializers.ModelSerializer):
    submitted_document = serializers.SerializerMethodField()
    source_reference = serializers.SerializerMethodField()
    reviewer_note = serializers.SerializerMethodField()

    class Meta:
        model = ApplicationDocumentRequirement
        fields = [
            "id",
            "key",
            "document_type",
            "label",
            "instructions",
            "required",
            "sensitivity",
            "source",
            "source_reference",
            "status",
            "due_at",
            "submitted_document",
            "submitted_at",
            "reviewed_at",
            "reviewer_note",
        ]
        read_only_fields = fields

    def get_submitted_document(self, obj):
        document = obj.submitted_document
        if not document:
            return None
        request = self.context.get("request")
        user = request.user if request else None
        serializer = (
            ApplicationDocumentSerializer
            if can_view_internal_application_data(user, obj.workflow)
            else ApplicationDocumentSummarySerializer
        )
        return serializer(document, context=self.context).data

    def get_source_reference(self, obj):
        request = self.context.get("request")
        user = request.user if request else None
        return obj.source_reference if can_view_internal_application_data(user, obj.workflow) else None

    def get_reviewer_note(self, obj):
        request = self.context.get("request")
        user = request.user if request else None
        if can_view_internal_application_data(user, obj.workflow):
            return obj.reviewer_note
        if (
            user
            and user.is_authenticated
            and obj.workflow.customer_id == user.id
            and obj.status == ApplicationDocumentRequirement.Status.REJECTED
        ):
            return obj.reviewer_note
        return None


class ApplicationWorkflowEventSerializer(serializers.ModelSerializer):
    actor = UserSummarySerializer(read_only=True)

    class Meta:
        model = ApplicationWorkflowEvent
        fields = ["id", "action", "from_status", "to_status", "reason", "metadata", "actor", "created_at"]
        read_only_fields = fields


class ApplicationWorkflowEventSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = ApplicationWorkflowEvent
        fields = ["id", "action", "from_status", "to_status", "created_at"]
        read_only_fields = fields


class ApplicationDecisionSerializer(serializers.ModelSerializer):
    decided_by = UserSummarySerializer(read_only=True)

    class Meta:
        model = ApplicationDecision
        fields = [
            "id",
            "outcome",
            "reason",
            "notes",
            "conditions",
            "authority_role",
            "decided_by",
            "decided_at",
            "decision_snapshot",
        ]
        read_only_fields = fields


class ApplicationDecisionSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = ApplicationDecision
        fields = ["id", "outcome", "reason", "decided_at"]
        read_only_fields = fields


class ApplicationNoteSerializer(serializers.ModelSerializer):
    author = UserSummarySerializer(read_only=True)

    class Meta:
        model = ApplicationNote
        fields = ["id", "author", "visibility", "body", "created_at"]
        read_only_fields = ["id", "author", "created_at"]


class ApplicationIssuanceHandoffSerializer(serializers.ModelSerializer):
    class Meta:
        model = ApplicationIssuanceHandoff
        fields = [
            "id",
            "status",
            "blockers",
            "requirements_snapshot",
            "external_reference",
            "notes",
            "reviewed_at",
            "created_at",
        ]
        read_only_fields = fields


class ApplicationIssuanceHandoffSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = ApplicationIssuanceHandoff
        fields = ["id", "status", "created_at"]
        read_only_fields = fields


class ApplicationWorkflowDetailSerializer(ApplicationWorkflowSerializer):
    category_data = ApplicationCategoryDataSerializer(read_only=True)
    document_requirements = ApplicationDocumentRequirementSerializer(many=True, read_only=True)
    documents = serializers.SerializerMethodField()
    decisions = serializers.SerializerMethodField()
    events = serializers.SerializerMethodField()
    notes = serializers.SerializerMethodField()
    issuance_handoff = serializers.SerializerMethodField()

    class Meta(ApplicationWorkflowSerializer.Meta):
        fields = ApplicationWorkflowSerializer.Meta.fields + [
            "category_data",
            "document_requirements",
            "documents",
            "decisions",
            "events",
            "notes",
            "issuance_handoff",
        ]

    def get_documents(self, obj):
        request = self.context.get("request")
        user = request.user if request else None
        documents = obj.documents.filter(is_current=True).select_related("requirement", "uploaded_by")
        if not can_view_sensitive_document(user, obj):
            documents = documents.exclude(sensitivity="sensitive")
        serializer = (
            ApplicationDocumentSerializer
            if can_view_internal_application_data(user, obj)
            else ApplicationDocumentSummarySerializer
        )
        return serializer(documents, many=True, context=self.context).data

    def get_decisions(self, obj):
        request = self.context.get("request")
        user = request.user if request else None
        serializer = (
            ApplicationDecisionSerializer
            if can_view_internal_application_data(user, obj)
            else ApplicationDecisionSummarySerializer
        )
        return serializer(obj.decisions.all(), many=True, context=self.context).data

    def get_events(self, obj):
        request = self.context.get("request")
        user = request.user if request else None
        serializer = (
            ApplicationWorkflowEventSerializer
            if can_view_internal_application_data(user, obj)
            else ApplicationWorkflowEventSummarySerializer
        )
        return serializer(obj.events.all(), many=True, context=self.context).data

    def get_issuance_handoff(self, obj):
        handoff = getattr(obj, "issuance_handoff", None)
        if not handoff:
            return None
        request = self.context.get("request")
        user = request.user if request else None
        serializer = (
            ApplicationIssuanceHandoffSerializer
            if can_view_internal_application_data(user, obj)
            else ApplicationIssuanceHandoffSummarySerializer
        )
        return serializer(handoff, context=self.context).data

    def get_notes(self, obj):
        request = self.context.get("request")
        queryset = note_queryset_for(obj, request.user) if request else obj.notes.all()
        return ApplicationNoteSerializer(queryset, many=True, context=self.context).data


class CreateApplicationSerializer(serializers.Serializer):
    quotation = serializers.PrimaryKeyRelatedField(queryset=DynamicApplication.objects.none())
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.dynamic_quotation.models import DynamicQuotation

        self.fields["quotation"].queryset = DynamicQuotation.objects.all()


class ApplicationFormUpdateSerializer(serializers.Serializer):
    data = serializers.JSONField()


class DocumentRequestItemSerializer(serializers.Serializer):
    key = serializers.CharField(required=False, allow_blank=True)
    document_type = serializers.CharField()
    label = serializers.CharField(required=False, allow_blank=True)
    instructions = serializers.CharField(required=False, allow_blank=True, default="")
    required = serializers.BooleanField(required=False, default=True)
    sensitive = serializers.BooleanField(required=False, default=False)


class DocumentRequestSerializer(serializers.Serializer):
    items = DocumentRequestItemSerializer(many=True)
    due_at = serializers.DateTimeField(required=False, allow_null=True)


class DocumentUploadSerializer(serializers.Serializer):
    requirement = serializers.PrimaryKeyRelatedField(queryset=ApplicationDocumentRequirement.objects.all())
    file = ValidatedFileField()


class DocumentReviewSerializer(serializers.Serializer):
    verified = serializers.BooleanField()
    note = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        attrs["note"] = (attrs.get("note") or "").strip()
        if not attrs["verified"] and not attrs["note"]:
            raise serializers.ValidationError({"note": "A reason is required when rejecting a document."})
        return attrs


class AssignmentSerializer(serializers.Serializer):
    user = serializers.PrimaryKeyRelatedField(queryset=User.objects.all())
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class InformationSerializer(serializers.Serializer):
    reason = serializers.CharField()


class DecisionSerializer(serializers.Serializer):
    outcome = serializers.ChoiceField(
        choices=[
            ("approved", "Approved"),
            ("approved_with_conditions", "Approved With Conditions"),
            ("declined", "Declined"),
        ]
    )
    reason = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    conditions = serializers.ListField(child=serializers.DictField(), required=False, default=list)

    def validate_conditions(self, value):
        for item in value:
            if not item.get("title"):
                raise serializers.ValidationError("Each condition requires a title")
        return value


class NoteSerializer(serializers.Serializer):
    body = serializers.CharField()
    visibility = serializers.ChoiceField(
        choices=[choice[0] for choice in ApplicationNote.Visibility.choices],
        default=ApplicationNote.Visibility.CUSTOMER,
    )


class LegacyMotorApplicationSerializer(serializers.ModelSerializer):
    customer_email = serializers.CharField(source="customer.email", read_only=True)
    insurer_name = serializers.SerializerMethodField()
    product_name = serializers.SerializerMethodField()
    vehicle_registration = serializers.SerializerMethodField()
    workflow_source = serializers.CharField(default="legacy_motor")

    class Meta:
        model = LegacyMotorApplication
        fields = [
            "id",
            "application_number",
            "status",
            "customer_email",
            "insurer_name",
            "product_name",
            "vehicle_registration",
            "submitted_at",
            "workflow_source",
        ]
        read_only_fields = fields

    def get_insurer_name(self, obj):
        return obj.insurer.display_name if obj.insurer else ""

    def get_product_name(self, obj):
        return obj.quotation.product.name if obj.quotation and obj.quotation.product else ""

    def get_vehicle_registration(self, obj):
        return obj.vehicle.registration_number if obj.vehicle else ""


class WorkflowStatusSerializer(serializers.Serializer):
    statuses = serializers.ListField(child=serializers.CharField())

    def to_representation(self, instance):
        return {"statuses": [choice[0] for choice in WorkflowStatus.choices]}
