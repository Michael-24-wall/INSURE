import hashlib
import os

from django.urls import reverse
from rest_framework import serializers

from apps.common.category_workflows import CATEGORY_WORKFLOWS, MOTOR
from apps.common.fields import ValidatedFileField

from .models import Claim, ClaimDocument, ClaimStatusHistory


class ClaimDocumentSerializer(serializers.ModelSerializer):
    file = ValidatedFileField(write_only=True)
    uploaded_by_name = serializers.CharField(source="uploaded_by.full_name", read_only=True)
    download_url = serializers.SerializerMethodField()
    filename = serializers.SerializerMethodField()

    class Meta:
        model = ClaimDocument
        fields = (
            "id", "claim", "document_type", "file", "download_url", "filename",
            "uploaded_by", "uploaded_by_name", "is_verified", "ai_classification",
            "ai_confidence", "notes", "checksum", "created_at",
        )
        read_only_fields = (
            "id", "claim", "uploaded_by", "uploaded_by_name", "is_verified",
            "ai_classification", "ai_confidence", "checksum", "download_url", "filename", "created_at",
        )

    def get_download_url(self, obj):
        if not obj.file:
            return None
        path = reverse("claims-document-download", kwargs={"pk": obj.claim_id, "doc_id": obj.pk})
        request = self.context.get("request")
        return request.build_absolute_uri(path) if request else path

    def get_filename(self, obj):
        return os.path.basename(obj.file.name) if obj.file else None

    def create(self, validated_data):
        f = validated_data.get("file")
        if f:
            digest = hashlib.sha256()
            for chunk in f.chunks():
                digest.update(chunk)
            validated_data["checksum"] = digest.hexdigest()
            try:
                f.seek(0)
            except Exception:
                pass
        return super().create(validated_data)


class ClaimStatusHistorySerializer(serializers.ModelSerializer):
    changed_by_name = serializers.CharField(source="changed_by.full_name", read_only=True)

    class Meta:
        model = ClaimStatusHistory
        fields = ("id", "from_status", "to_status", "changed_by", "changed_by_name", "notes", "created_at")
        read_only_fields = fields


class ClaimSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.full_name", read_only=True)
    customer_email = serializers.EmailField(source="customer.email", read_only=True)
    policy_number = serializers.SerializerMethodField()
    insurer_name = serializers.SerializerMethodField()
    insurer_id = serializers.SerializerMethodField()
    subject_summary = serializers.SerializerMethodField()
    vehicle_summary = serializers.SerializerMethodField()
    officer_name = serializers.CharField(source="officer.full_name", read_only=True)
    documents = ClaimDocumentSerializer(many=True, read_only=True)
    status_history = ClaimStatusHistorySerializer(many=True, read_only=True)
    inspection_ids = serializers.SerializerMethodField()
    multiline_assessment_ids = serializers.SerializerMethodField()

    class Meta:
        model = Claim
        fields = (
            "id", "claim_number", "subject_kind", "policy", "multiline_policy", "workflow",
            "dynamic_application", "policy_number", "insurer_name", "insurer_id", "subject_summary",
            "customer", "customer_name", "customer_email", "claim_type", "incident_date",
            "incident_time", "location", "description", "police_report_number", "amount_claimed",
            "status", "officer", "officer_name", "decision_notes", "approved_amount",
            "settled_amount", "settlement_reference", "settled_at", "closed_at",
            "vehicle_summary", "documents", "status_history", "inspection_ids",
            "multiline_assessment_ids", "created_at", "updated_at",
        )
        read_only_fields = (
            "id", "claim_number", "subject_kind", "workflow", "dynamic_application",
            "customer", "customer_name", "customer_email", "status", "officer", "officer_name",
            "decision_notes", "approved_amount", "settled_amount", "settlement_reference",
            "settled_at", "closed_at", "status_history", "created_at", "updated_at",
        )

    def get_policy_number(self, obj):
        return obj.subject.policy_number if obj.subject else None

    def get_insurer_name(self, obj):
        return obj.insurer.display_name if obj.insurer else None

    def get_insurer_id(self, obj):
        return str(obj.insurer_id) if obj.insurer_id else None

    def get_subject_summary(self, obj):
        return obj.subject_summary

    def get_vehicle_summary(self, obj):
        return obj.subject_summary if obj.subject_kind == Claim.SubjectKind.MOTOR else None

    def get_inspection_ids(self, obj):
        return [str(i.id) for i in obj.inspections.all()] if obj.pk else []

    def get_multiline_assessment_ids(self, obj):
        return [str(i.id) for i in obj.multiline_assessments.all()] if obj.pk else []


class ClaimCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Claim
        fields = (
            "policy", "multiline_policy", "claim_type", "incident_date", "incident_time",
            "location", "description", "police_report_number", "amount_claimed",
        )
        extra_kwargs = {"policy": {"required": False}, "multiline_policy": {"required": False}}

    def validate(self, attrs):
        policy = attrs.get("policy")
        multiline_policy = attrs.get("multiline_policy")
        if bool(policy) == bool(multiline_policy):
            raise serializers.ValidationError("Provide exactly one of policy or multiline_policy.")
        subject = multiline_policy or policy
        request = self.context["request"]
        if subject.customer_id != request.user.id:
            raise serializers.ValidationError("You can only claim against your own policy.")
        category_code = multiline_policy.category_code if multiline_policy else MOTOR
        workflow = CATEGORY_WORKFLOWS.get(category_code)
        if workflow is None or attrs.get("claim_type") not in workflow.claim_types:
            raise serializers.ValidationError(
                {"claim_type": f"Invalid claim type for {category_code}."}
            )
        incident = attrs["incident_date"]
        if incident < subject.start_date or incident > subject.end_date:
            raise serializers.ValidationError(
                {"incident_date": "Incident date is outside the policy coverage period."}
            )
        if attrs["amount_claimed"] <= 0:
            raise serializers.ValidationError({"amount_claimed": "Claim amount must be greater than zero."})
        sum_insured = subject.sum_insured
        if sum_insured is not None and attrs["amount_claimed"] > sum_insured:
            raise serializers.ValidationError({"amount_claimed": "Claim amount cannot exceed the sum insured."})
        attrs["subject_kind"] = (
            Claim.SubjectKind.MULTILINE if multiline_policy else Claim.SubjectKind.MOTOR
        )
        if multiline_policy:
            attrs["workflow"] = multiline_policy.workflow
            attrs["dynamic_application"] = multiline_policy.application
        return attrs


class AssignOfficerSerializer(serializers.Serializer):
    officer = serializers.UUIDField()


class ClaimInfoSerializer(serializers.Serializer):
    notes = serializers.CharField()


class ClaimDecisionSerializer(serializers.Serializer):
    approved_amount = serializers.DecimalField(max_digits=14, decimal_places=2, required=False)
    notes = serializers.CharField(required=False, allow_blank=True)


class ClaimRejectSerializer(serializers.Serializer):
    notes = serializers.CharField()


class ClaimSettleSerializer(serializers.Serializer):
    settled_amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    settlement_reference = serializers.CharField()


class ClaimInspectionSerializer(serializers.Serializer):
    inspector = serializers.UUIDField()
    scheduled_at = serializers.DateTimeField()
    location = serializers.CharField(max_length=255)
