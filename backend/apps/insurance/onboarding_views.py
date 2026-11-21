from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.services import log_action
from apps.common.files import protected_file_response
from apps.common.models import is_platform_admin, user_org_ids
from apps.common.permissions import IsPlatformAdmin
from apps.organizations.models import Membership, Organization
from apps.organizations.permissions import has_org_permission

from .lifecycle import (
    submit_insurer_application,
    transition_insurer_application,
)
from .models import (
    InsuranceCategory,
    InsurerApplication,
    InsurerCategoryAuthorisation,
    InsurerDocument,
    InsurerDocumentHistory,
)
from .onboarding_serializers import (
    InsurerApplicationSerializer,
    InsurerCategoryAuthorisationSerializer,
    InsurerDocumentHistorySerializer,
    InsurerDocumentReviewSerializer,
    InsurerDocumentSerializer,
    InsurerVerificationActionSerializer,
)


def _provider_org(user):
    membership = (
        Membership.objects.filter(
            user=user,
            is_active=True,
            status=Membership.Status.ACTIVE,
            organization__organization_type=Organization.Type.INSURER,
        )
        .select_related("organization")
        .first()
    )
    return membership.organization if membership else None


def _assert_document_access(user, application):
    if is_platform_admin(user):
        return
    if not has_org_permission(user, application.organization_id, "onboarding"):
        raise PermissionDenied("You are not authorised to access these documents.")


def _write_document_history(document, action, from_status, reason, actor):
    return InsurerDocumentHistory.objects.create(
        document=document,
        action=action,
        from_status=from_status,
        to_status=document.status,
        reason=reason,
        actor=actor,
    )


class InsurerApplicationViewSet(viewsets.ModelViewSet):
    serializer_class = InsurerApplicationSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["status", "regulator_jurisdiction"]
    search_fields = ["application_number", "company_name", "registration_number", "license_number"]
    ordering_fields = ["created_at", "submitted_at", "status"]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = (
            InsurerApplication.objects.select_related(
                "organization", "submitted_by", "reviewed_by", "approved_by"
            )
            .prefetch_related("interested_categories", "documents")
        )
        if is_platform_admin(self.request.user):
            return qs
        return qs.filter(organization_id__in=user_org_ids(self.request.user))

    def _resolve_organization(self):
        if is_platform_admin(self.request.user):
            organization_id = self.request.data.get("organization")
            if not organization_id:
                raise ValidationError({"organization": "Choose an organization."})
            return get_object_or_404(Organization, pk=organization_id)
        org = _provider_org(self.request.user)
        if org is None:
            raise PermissionDenied("You are not attached to an insurer organization.")
        if not has_org_permission(self.request.user, org.id, "onboarding", write=True):
            raise PermissionDenied("Only an owner or insurer administrator can manage verification.")
        return org

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        org = self._resolve_organization()
        if org.organization_type != Organization.Type.INSURER:
            raise ValidationError({"organization": "Insurer verification only applies to insurer organizations."})
        if InsurerApplication.objects.filter(organization=org).exists():
            raise ValidationError({"organization": "This organization already has an insurer application."})
        defaults = {
            "company_name": org.name,
            "trading_name": org.trading_name,
            "registration_number": org.registration_number,
            "tax_id": org.tax_id,
            "email": org.email,
            "phone": org.phone,
            "website": org.website,
            "address": org.address,
            "county": org.county,
            "description": org.description,
            "representative_name": org.representative_name,
            "representative_position": org.representative_position,
            "representative_phone": org.representative_phone,
        }
        data = {**defaults, **request.data}
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        application = serializer.save(organization=org)
        log_action(request.user, "insurer_application.created", application)
        return Response(
            self.get_serializer(application).data,
            status=status.HTTP_201_CREATED,
        )

    def perform_update(self, serializer):
        application = self.get_object()
        if not is_platform_admin(self.request.user) and not has_org_permission(
            self.request.user, application.organization_id, "onboarding", write=True
        ):
            raise PermissionDenied("Only an owner or insurer administrator can edit this application.")
        serializer.save()
        log_action(self.request.user, "insurer_application.updated", application)

    @action(detail=False, methods=["get"])
    def mine(self, request):
        org = _provider_org(request.user)
        if org is None:
            raise PermissionDenied("You are not attached to an insurer organization.")
        if not has_org_permission(request.user, org.id, "onboarding", write=True):
            raise PermissionDenied("Only an owner or insurer administrator can view verification.")
        application = InsurerApplication.objects.filter(organization=org).first()
        if application is None:
            application = InsurerApplication.objects.create(
                organization=org,
                company_name=org.name,
                trading_name=org.trading_name,
                registration_number=org.registration_number,
                tax_id=org.tax_id,
                email=org.email,
                phone=org.phone,
                website=org.website,
                address=org.address,
                county=org.county,
                description=org.description,
                representative_name=org.representative_name,
                representative_position=org.representative_position,
                representative_phone=org.representative_phone,
            )
            application.interested_categories.set(InsuranceCategory.objects.filter(slug="motor"))
            log_action(request.user, "insurer_application.draft_created", application)
        return Response(self.get_serializer(application).data)

    @action(detail=True, methods=["get", "post"], url_path="documents")
    def documents(self, request, pk=None):
        application = self.get_object()
        if request.method == "GET":
            return Response(
                InsurerDocumentSerializer(
                    application.documents.all(), many=True, context=self.get_serializer_context()
                ).data
            )
        if not is_platform_admin(request.user) and not has_org_permission(
            request.user, application.organization_id, "onboarding", write=True
        ):
            raise PermissionDenied("Only an owner or insurer administrator can upload evidence.")
        serializer = InsurerDocumentSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        replaces = serializer.validated_data.get("replaces")
        if replaces:
            if replaces.application_id != application.id:
                raise ValidationError({"replaces": "The document must belong to this application."})
            if replaces.status not in {
                InsurerDocument.Status.REJECTED,
                InsurerDocument.Status.REPLACEMENT_REQUIRED,
                InsurerDocument.Status.REPLACED,
            }:
                raise ValidationError({"replaces": "Only rejected or replacement-required documents can be replaced."})
        elif application.status in {
            InsurerApplication.Status.APPROVED,
            InsurerApplication.Status.SUSPENDED,
            InsurerApplication.Status.EXPIRED,
        }:
            raise ValidationError("New documents cannot be added after approval unless they replace a requested document.")

        with transaction.atomic():
            document = serializer.save(application=application, uploaded_by=request.user)
            if replaces:
                previous_status = replaces.status
                replaces.status = InsurerDocument.Status.REPLACED
                replaces.save(update_fields=["status", "updated_at"])
                _write_document_history(replaces, "replaced", previous_status, "Replacement uploaded.", request.user)
            _write_document_history(document, "uploaded", "", "Uploaded for review.", request.user)
        log_action(
            request.user,
            "insurer_application.document_uploaded",
            application,
            changes={"document": str(document.id), "type": document.document_type, "replaces": str(replaces.id) if replaces else ""},
        )
        return Response(
            InsurerDocumentSerializer(document, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    @action(
        detail=True,
        methods=["get"],
        url_path=r"documents/(?P<doc_id>[^/.]+)/download",
        url_name="document-download",
    )
    def download_document(self, request, pk=None, doc_id=None):
        application = self.get_object()
        document = get_object_or_404(InsurerDocument, pk=doc_id, application=application)
        _assert_document_access(request.user, application)
        response = protected_file_response(document.file)
        if response is None:
            return Response({"detail": "Document file is unavailable."}, status=status.HTTP_404_NOT_FOUND)
        log_action(
            request.user,
            "insurer_application.document_downloaded",
            application,
            changes={"document": str(document.id)},
        )
        return response

    @action(
        detail=True,
        methods=["post"],
        url_path=r"documents/(?P<doc_id>[^/.]+)/review",
        permission_classes=[IsPlatformAdmin],
    )
    def review_document(self, request, pk=None, doc_id=None):
        application = self.get_object()
        document = get_object_or_404(InsurerDocument, pk=doc_id, application=application)
        if document.status == InsurerDocument.Status.REPLACED:
            raise ValidationError("A replaced document cannot be reviewed. Review its replacement.")
        serializer = InsurerDocumentReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        action_name = serializer.validated_data["action"]
        notes = serializer.validated_data.get("notes", "").strip()
        previous_status = document.status
        if action_name == "verify":
            document.status = InsurerDocument.Status.VERIFIED
        elif action_name == "reject":
            document.status = InsurerDocument.Status.REJECTED
        else:
            document.status = InsurerDocument.Status.REPLACEMENT_REQUIRED
        document.notes = notes
        if action_name in {"verify", "reject"}:
            document.verified_by = request.user
            document.verified_at = timezone.now()
        document.save()
        _write_document_history(document, action_name, previous_status, notes, request.user)
        log_action(
            request.user,
            f"insurer_application.document_{action_name}",
            application,
            changes={"document": str(document.id), "notes": notes},
        )
        from apps.notifications.services import notify_many

        notify_many(
            [
                membership.user
                for membership in Membership.objects.filter(
                    organization=application.organization,
                    is_active=True,
                    status=Membership.Status.ACTIVE,
                )
                .select_related("user")
            ],
            "Evidence document review updated",
            f"{document.get_document_type_display()}: {action_name.replace('_', ' ')}. {notes}".strip(),
            "organization",
            "/provider/onboarding",
        )
        return Response(InsurerDocumentSerializer(document, context=self.get_serializer_context()).data)

    @action(
        detail=True,
        methods=["get"],
        url_path=r"documents/(?P<doc_id>[^/.]+)/history",
        url_name="document-history",
    )
    def document_history(self, request, pk=None, doc_id=None):
        application = self.get_object()
        document = get_object_or_404(InsurerDocument, pk=doc_id, application=application)
        _assert_document_access(request.user, application)
        return Response(
            InsurerDocumentHistorySerializer(document.history.all(), many=True).data
        )

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        application = self.get_object()
        if not is_platform_admin(request.user) and not has_org_permission(
            request.user, application.organization_id, "onboarding", write=True
        ):
            raise PermissionDenied("Only an owner or insurer administrator can submit verification.")
        application = submit_insurer_application(application, request.user)
        return Response(self.get_serializer(application).data)

    @action(detail=True, methods=["post"], permission_classes=[IsPlatformAdmin])
    def verification(self, request, pk=None):
        application = self.get_object()
        serializer = InsurerVerificationActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application = transition_insurer_application(
            application,
            serializer.validated_data["action"],
            request.user,
            serializer.validated_data.get("reason", ""),
            serializer.validated_data.get("regulator_reference", ""),
            serializer.validated_data.get("effective_from"),
        )
        return Response(self.get_serializer(application).data)

    @action(detail=True, methods=["get"])
    def authorisations(self, request, pk=None):
        application = self.get_object()
        insurer = getattr(application.organization, "insurer_profile", None)
        if insurer is None:
            return Response([])
        data = InsurerCategoryAuthorisationSerializer(
            insurer.category_authorisations.select_related("category"), many=True
        ).data
        return Response(data)


class InsurerCategoryAuthorisationViewSet(viewsets.ModelViewSet):
    serializer_class = InsurerCategoryAuthorisationSerializer
    permission_classes = [IsPlatformAdmin]
    filterset_fields = ["status", "insurer", "category"]
    search_fields = ["insurer__display_name", "category__name", "regulator_reference"]
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        return InsurerCategoryAuthorisation.objects.select_related("insurer", "category")

    def perform_update(self, serializer):
        instance = serializer.save()
        if instance.status == InsurerCategoryAuthorisation.Status.APPROVED:
            instance.approved_by = self.request.user
            instance.approved_at = timezone.now()
            instance.save(update_fields=["approved_by", "approved_at"])
        log_action(
            self.request.user,
            "insurer_authorisation.updated",
            instance,
            changes={"status": instance.status},
        )
