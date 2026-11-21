import os

from django.urls import reverse
from django.utils import timezone
from rest_framework import serializers

from apps.common.fields import ValidatedFileField

from .models import (
    InsurerApplication,
    InsurerCategoryAuthorisation,
    InsurerDocument,
    InsurerDocumentHistory,
    InsuranceCategory,
)


class InsurerDocumentSerializer(serializers.ModelSerializer):
    file = ValidatedFileField(write_only=True)
    download_url = serializers.SerializerMethodField()
    filename = serializers.SerializerMethodField()
    document_type_label = serializers.CharField(source="get_document_type_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = InsurerDocument
        fields = (
            "id", "application", "document_type", "document_type_label", "file", "download_url",
            "filename", "status", "status_label", "notes", "expires_at", "uploaded_by",
            "verified_by", "verified_at", "replaces", "created_at",
        )
        read_only_fields = (
            "id", "application", "download_url", "filename", "status", "status_label",
            "uploaded_by", "verified_by", "verified_at", "created_at",
        )

    def get_download_url(self, obj):
        if not obj.file:
            return None
        if not obj.application_id:
            return None
        path = reverse(
            "insurer-applications-document-download",
            kwargs={"pk": obj.application_id, "doc_id": obj.pk},
        )
        request = self.context.get("request")
        return request.build_absolute_uri(path) if request else path

    def get_filename(self, obj):
        return os.path.basename(obj.file.name) if obj.file else None


class InsurerDocumentHistorySerializer(serializers.ModelSerializer):
    actor_email = serializers.CharField(source="actor.email", read_only=True)

    class Meta:
        model = InsurerDocumentHistory
        fields = (
            "id", "action", "from_status", "to_status", "reason", "actor",
            "actor_email", "created_at",
        )
        read_only_fields = fields


class InsurerCategoryAuthorisationSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    category_slug = serializers.CharField(source="category.slug", read_only=True)

    class Meta:
        model = InsurerCategoryAuthorisation
        fields = (
            "id", "category", "category_name", "category_slug", "status", "regulator_reference",
            "effective_from", "expires_at", "notes", "approved_at", "created_at", "updated_at",
        )
        read_only_fields = fields


class InsurerApplicationSerializer(serializers.ModelSerializer):
    interested_categories = serializers.PrimaryKeyRelatedField(
        queryset=InsuranceCategory.objects.filter(is_active=True),
        many=True,
        required=False,
    )
    interested_categories_detail = serializers.SerializerMethodField()
    documents = InsurerDocumentSerializer(many=True, read_only=True)
    authorisations = serializers.SerializerMethodField()
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    can_submit = serializers.SerializerMethodField()
    missing_requirements = serializers.SerializerMethodField()
    progress = serializers.SerializerMethodField()

    class Meta:
        model = InsurerApplication
        fields = (
            "id", "application_number", "organization", "organization_name", "status", "status_label",
            "company_name", "trading_name", "registration_number", "incorporation_country",
            "year_established", "tax_id", "regulator_name", "regulator_jurisdiction",
            "regulator_reference", "license_number", "license_issue_date", "license_expiry_date",
            "website", "email", "phone", "address", "county", "description",
            "representative_name", "representative_position", "representative_email",
            "representative_phone", "representative_national_id", "interested_categories",
            "interested_categories_detail", "documents", "authorisations", "submitted_at",
            "reviewed_at", "approved_at", "suspended_at", "status_reason", "internal_notes",
            "can_submit", "missing_requirements", "progress", "created_at", "updated_at",
        )
        read_only_fields = (
            "id", "application_number", "organization", "status", "status_label",
            "interested_categories_detail", "authorisations", "documents", "submitted_at",
            "reviewed_at", "approved_at", "suspended_at", "status_reason", "internal_notes",
            "can_submit", "missing_requirements", "progress", "created_at", "updated_at",
        )

    def get_interested_categories_detail(self, obj):
        return [
            {"id": str(category.id), "slug": category.slug, "name": category.name, "status": category.status}
            for category in obj.interested_categories.all()
        ]

    def get_authorisations(self, obj):
        insurer = getattr(obj.organization, "insurer_profile", None)
        if insurer is None:
            return []
        return InsurerCategoryAuthorisationSerializer(
            insurer.category_authorisations.select_related("category"), many=True
        ).data

    def _missing(self, obj):
        missing = []
        if not obj.registration_number:
            missing.append("Company registration number")
        if not obj.regulator_reference and not obj.license_number:
            missing.append("Regulatory licence reference")
        if not obj.license_expiry_date:
            missing.append("Licence expiry date")
        if not obj.representative_name or not obj.representative_email:
            missing.append("Authorised representative details")
        if not obj.interested_categories.exists():
            missing.append("At least one insurance class")
        required_types = {
            InsurerDocument.DocumentType.CERTIFICATE_OF_INCORPORATION,
            InsurerDocument.DocumentType.IRA_LICENSE,
            InsurerDocument.DocumentType.REPRESENTATIVE_ID,
        }
        uploaded = set(obj.documents.values_list("document_type", flat=True))
        for document_type in required_types - uploaded:
            missing.append(dict(InsurerDocument.DocumentType.choices)[document_type])
        return missing

    def get_missing_requirements(self, obj):
        return self._missing(obj)

    def get_can_submit(self, obj):
        return bool(
            obj.status in {
                InsurerApplication.Status.DRAFT,
                InsurerApplication.Status.INFORMATION_REQUIRED,
                InsurerApplication.Status.REJECTED,
            }
            and not self._missing(obj)
        )

    def get_progress(self, obj):
        checks = [
            bool(obj.registration_number),
            bool(obj.regulator_reference or obj.license_number),
            bool(obj.license_expiry_date),
            bool(obj.representative_name and obj.representative_email),
            obj.interested_categories.exists(),
            obj.documents.exists(),
            bool(obj.submitted_at),
            obj.status == InsurerApplication.Status.APPROVED,
        ]
        return round((sum(1 for check in checks if check) / len(checks)) * 100)

    def validate_year_established(self, value):
        if value and (value < 1900 or value > timezone.now().year):
            raise serializers.ValidationError("Enter a valid year.")
        return value

    def validate(self, attrs):
        instance = self.instance
        if instance and not instance.is_editable:
            raise serializers.ValidationError(
                "This application can no longer be edited while it is under review or approved."
            )
        status = getattr(instance, "status", InsurerApplication.Status.DRAFT)
        if status in {InsurerApplication.Status.APPROVED, InsurerApplication.Status.SUSPENDED}:
            raise serializers.ValidationError("Approved or suspended applications cannot be edited.")
        return attrs

    def update(self, instance, validated_data):
        categories = validated_data.pop("interested_categories", None)
        instance = super().update(instance, validated_data)
        if categories is not None:
            instance.interested_categories.set(categories)
        return instance


class InsurerDocumentReviewSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["verify", "reject", "request_replacement"])
    notes = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        if attrs["action"] in {"reject", "request_replacement"} and not attrs.get("notes", "").strip():
            raise serializers.ValidationError({"notes": "Explain the reason for this decision."})
        return attrs


class InsurerVerificationActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(
        choices=["start_review", "request_information", "approve", "reject", "suspend", "reinstate", "expire"]
    )
    reason = serializers.CharField(required=False, allow_blank=True)
    regulator_reference = serializers.CharField(required=False, allow_blank=True)
    effective_from = serializers.DateField(required=False, allow_null=True)
