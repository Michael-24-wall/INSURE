import os

from django.conf import settings
from django.urls import reverse
from rest_framework import serializers

from apps.accounts.models import User
from apps.common.fields import ValidatedFileField

from .models import Membership, Organization, OrganizationDepartment, OrganizationDocument, OrganizationInvitation


class OrganizationSerializer(serializers.ModelSerializer):
    member_count = serializers.SerializerMethodField()
    verified_by_name = serializers.CharField(source="verified_by.full_name", read_only=True)

    def get_member_count(self, obj):
        count = getattr(obj, "member_count_ann", None)
        return count if count is not None else obj.memberships.count()

    class Meta:
        model = Organization
        fields = (
            "id", "name", "slug", "organization_type", "registration_number", "email", "phone",
            "website", "address", "description", "status", "verified_at", "verified_by_name",
            "rejection_reason", "member_count", "created_at", "updated_at",
        )
        read_only_fields = ("id", "slug", "status", "verified_at", "verified_by_name", "rejection_reason", "created_at", "updated_at")


class OrganizationMemberSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_name = serializers.CharField(source="user.full_name", read_only=True)
    user_role = serializers.CharField(source="user.role", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)
    role_label = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = Membership
        fields = (
            "id", "user", "user_email", "user_name", "user_role", "role", "role_label",
            "status", "is_active", "department", "department_name", "job_title", "created_at",
        )
        read_only_fields = (
            "id", "user_email", "user_name", "user_role", "role_label", "status",
            "department_name", "created_at",
        )


class OrganizationMemberCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    role = serializers.ChoiceField(choices=Membership.Role.choices)
    department = serializers.UUIDField(required=False, allow_null=True)
    job_title = serializers.CharField(max_length=120, required=False, allow_blank=True)

    def validate_email(self, value):
        return value.lower()


class OrganizationDepartmentSerializer(serializers.ModelSerializer):
    member_count = serializers.SerializerMethodField()

    class Meta:
        model = OrganizationDepartment
        fields = ("id", "organization", "name", "description", "member_count", "created_at", "updated_at")
        read_only_fields = ("id", "member_count", "created_at", "updated_at")

    def get_member_count(self, obj):
        return obj.members.filter(is_active=True, status=Membership.Status.ACTIVE).count()


class OrganizationInvitationSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)
    invited_by_email = serializers.EmailField(source="invited_by.email", read_only=True)
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    invitation_url = serializers.SerializerMethodField()
    is_valid = serializers.BooleanField(read_only=True)

    class Meta:
        model = OrganizationInvitation
        fields = (
            "id", "organization", "organization_name", "email", "role", "role_label",
            "department", "department_name", "invited_by", "invited_by_email", "status",
            "message", "expires_at", "accepted_at", "revoked_at", "invitation_url",
            "is_valid", "created_at",
        )
        read_only_fields = (
            "id", "organization_name", "department_name", "invited_by_email", "role_label",
            "invited_by", "status", "accepted_at", "revoked_at", "invitation_url",
            "is_valid", "created_at",
        )

    def get_invitation_url(self, obj):
        token = getattr(obj, "_raw_token", None)
        if not token:
            return None
        base = settings.FRONTEND_URL.rstrip("/")
        return f"{base}/invitations/accept?token={token}"


class OrganizationInvitationCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    role = serializers.ChoiceField(choices=Membership.Role.choices)
    department = serializers.UUIDField(required=False, allow_null=True)
    message = serializers.CharField(max_length=500, required=False, allow_blank=True)
    expires_in_days = serializers.IntegerField(required=False, min_value=1, max_value=30, default=7)

    def validate_email(self, value):
        return value.lower()

    def create(self, validated_data):
        return OrganizationInvitation.objects.create(**validated_data)


class OrganizationInvitationAcceptSerializer(serializers.Serializer):
    token = serializers.CharField()


class OrganizationInvitationDetailsSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    organization_type = serializers.CharField(source="organization.organization_type", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)
    role_label = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = OrganizationInvitation
        fields = (
            "id", "organization", "organization_name", "organization_type", "email",
            "role", "role_label", "department_name", "expires_at", "status", "message",
        )
        read_only_fields = fields


class OrganizationDocumentSerializer(serializers.ModelSerializer):
    file = ValidatedFileField(write_only=True)
    download_url = serializers.SerializerMethodField()
    filename = serializers.SerializerMethodField()

    class Meta:
        model = OrganizationDocument
        fields = (
            "id", "organization", "document_type", "file", "download_url", "filename",
            "uploaded_by", "is_verified", "created_at",
        )
        read_only_fields = (
            "id", "organization", "uploaded_by", "is_verified", "download_url", "filename", "created_at",
        )

    def get_download_url(self, obj):
        if not obj.file:
            return None
        path = reverse(
            "organizations-document-download",
            kwargs={"pk": obj.organization_id, "doc_id": obj.pk},
        )
        request = self.context.get("request")
        return request.build_absolute_uri(path) if request else path

    def get_filename(self, obj):
        return os.path.basename(obj.file.name) if obj.file else None


class OrganizationVerificationSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["verify", "reject", "suspend", "reactivate", "more_info"])
    reason = serializers.CharField(required=False, allow_blank=True)
