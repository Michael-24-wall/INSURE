from rest_framework import serializers

from apps.common.fields import ValidatedFileField
from apps.insurance.models import Insurer
from apps.organizations.models import Organization

from .models import (
    BrokerApplication,
    BrokerApplicationHistory,
    BrokerDocument,
    BrokerProfile,
    InsurerBrokerAppointment,
    InsurerBrokerAppointmentHistory,
)


class BrokerProfileSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    organization_name = serializers.CharField(source="organization.name", read_only=True, allow_null=True)
    license_is_expired = serializers.BooleanField(read_only=True)
    can_operate = serializers.BooleanField(read_only=True)

    class Meta:
        model = BrokerProfile
        fields = (
            "id",
            "broker_number",
            "broker_type",
            "display_name",
            "registration_number",
            "license_number",
            "license_expiry_date",
            "email",
            "phone",
            "address",
            "country",
            "county",
            "status",
            "verified_at",
            "verification_notes",
            "organization",
            "organization_name",
            "user_email",
            "license_is_expired",
            "can_operate",
            "created_at",
        )
        read_only_fields = fields


class BrokerProfileUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = BrokerProfile
        fields = ("display_name", "phone", "address", "country", "county")


class BrokerVerificationSerializer(serializers.Serializer):
    verified = serializers.BooleanField()
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class BrokerDocumentSerializer(serializers.ModelSerializer):
    broker_number = serializers.CharField(source="broker.broker_number", read_only=True)
    reviewed_by_email = serializers.EmailField(source="reviewed_by.email", read_only=True, allow_null=True)

    class Meta:
        model = BrokerDocument
        fields = (
            "id",
            "broker",
            "broker_number",
            "document_type",
            "title",
            "original_name",
            "content_type",
            "size",
            "status",
            "review_notes",
            "reviewed_at",
            "reviewed_by_email",
            "created_at",
        )
        read_only_fields = fields


class BrokerDocumentCreateSerializer(serializers.ModelSerializer):
    file = ValidatedFileField()

    class Meta:
        model = BrokerDocument
        fields = ("document_type", "title", "file")


class BrokerDocumentReviewSerializer(serializers.Serializer):
    verified = serializers.BooleanField()
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class InsurerDirectorySerializer(serializers.ModelSerializer):
    county = serializers.CharField(source="organization.county", read_only=True)
    is_verified = serializers.BooleanField(read_only=True)
    has_active_appointment = serializers.SerializerMethodField()

    class Meta:
        model = Insurer
        fields = (
            "id",
            "display_name",
            "license_number",
            "description",
            "rating",
            "county",
            "is_verified",
            "has_active_appointment",
        )
        read_only_fields = fields

    def get_has_active_appointment(self, obj):
        broker = self.context.get("broker")
        if not broker:
            return False
        return obj.broker_appointments.filter(
            broker=broker, status=InsurerBrokerAppointment.Status.ACTIVE
        ).exists()


class BrokerApplicationHistorySerializer(serializers.ModelSerializer):
    changed_by_email = serializers.EmailField(source="changed_by.email", read_only=True, allow_null=True)

    class Meta:
        model = BrokerApplicationHistory
        fields = ("id", "from_status", "to_status", "notes", "changed_by_email", "created_at")
        read_only_fields = fields


class BrokerApplicationSerializer(serializers.ModelSerializer):
    broker_name = serializers.CharField(source="broker.display_name", read_only=True)
    broker_number = serializers.CharField(source="broker.broker_number", read_only=True)
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True)
    documents = BrokerDocumentSerializer(many=True, read_only=True)
    history = BrokerApplicationHistorySerializer(many=True, read_only=True)
    appointment_number = serializers.CharField(source="appointment.appointment_number", read_only=True, allow_null=True)
    appointment_status = serializers.CharField(source="appointment.status", read_only=True, allow_null=True)

    class Meta:
        model = BrokerApplication
        fields = (
            "id",
            "application_number",
            "broker",
            "broker_name",
            "broker_number",
            "insurer",
            "insurer_name",
            "status",
            "notes",
            "decision_notes",
            "submitted_at",
            "reviewed_at",
            "documents",
            "history",
            "appointment_number",
            "appointment_status",
            "created_at",
        )
        read_only_fields = fields


class BrokerApplicationCreateSerializer(serializers.ModelSerializer):
    document_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_empty=True, default=list, write_only=True
    )

    class Meta:
        model = BrokerApplication
        fields = ("insurer", "notes", "document_ids")

    def validate_insurer(self, value):
        if not value.is_active or value.organization.status != Organization.Status.VERIFIED:
            raise serializers.ValidationError("This insurer is not available for broker applications.")
        return value

    def validate_document_ids(self, value):
        broker = self.context.get("broker")
        if not broker:
            raise serializers.ValidationError("A broker profile is required.")
        found = set(
            BrokerDocument.objects.filter(broker=broker, id__in=value).values_list("id", flat=True)
        )
        if len(found) != len(set(value)):
            raise serializers.ValidationError("One or more documents do not belong to this broker.")
        return list(found)

    def create(self, validated_data):
        document_ids = validated_data.pop("document_ids", [])
        application = BrokerApplication.objects.create(**validated_data)
        if document_ids:
            application.documents.set(document_ids)
        return application


class BrokerApplicationActionSerializer(serializers.Serializer):
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    expires_at = serializers.DateField(required=False, allow_null=True)

    def validate(self, attrs):
        action = self.context.get("action")
        if action in {"request-info", "reject"} and not attrs.get("notes", "").strip():
            raise serializers.ValidationError({"notes": "Notes are required for this action."})
        if action == "approve" and not attrs.get("expires_at"):
            raise serializers.ValidationError({"expires_at": "An appointment expiry date is required."})
        return attrs


class InsurerBrokerAppointmentHistorySerializer(serializers.ModelSerializer):
    changed_by_email = serializers.EmailField(source="changed_by.email", read_only=True, allow_null=True)

    class Meta:
        model = InsurerBrokerAppointmentHistory
        fields = ("id", "from_status", "to_status", "notes", "changed_by_email", "created_at")
        read_only_fields = fields


class InsurerBrokerAppointmentSerializer(serializers.ModelSerializer):
    broker_name = serializers.CharField(source="broker.display_name", read_only=True)
    broker_number = serializers.CharField(source="broker.broker_number", read_only=True)
    insurer_name = serializers.CharField(source="insurer.display_name", read_only=True)
    is_expired = serializers.BooleanField(read_only=True)
    can_create_referrals = serializers.BooleanField(read_only=True)
    history = InsurerBrokerAppointmentHistorySerializer(many=True, read_only=True)

    class Meta:
        model = InsurerBrokerAppointment
        fields = (
            "id",
            "appointment_number",
            "broker",
            "broker_name",
            "broker_number",
            "insurer",
            "insurer_name",
            "application",
            "renewal_of",
            "status",
            "effective_from",
            "expires_at",
            "notes",
            "suspension_reason",
            "activated_at",
            "suspended_at",
            "expired_at",
            "withdrawn_at",
            "is_expired",
            "can_create_referrals",
            "history",
            "created_at",
        )
        read_only_fields = fields


class AppointmentActionSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    expires_at = serializers.DateField(required=False, allow_null=True)

    def validate(self, attrs):
        action = self.context.get("action")
        if action == "suspend" and not attrs.get("reason", "").strip():
            raise serializers.ValidationError({"reason": "A suspension reason is required."})
        if action == "renew" and not attrs.get("expires_at"):
            raise serializers.ValidationError({"expires_at": "A new expiry date is required."})
        return attrs
