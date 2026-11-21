import uuid
from datetime import timedelta

from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import AgentProfile, InspectorProfile, User
from apps.audit.services import log_action
from apps.common.files import protected_file_response
from apps.common.models import is_platform_admin, user_org_ids
from apps.common.permissions import IsPlatformAdmin
from apps.notifications.services import notify

from .models import (
    Membership,
    Organization,
    OrganizationDepartment,
    OrganizationDocument,
    OrganizationInvitation,
    generate_invitation_token,
    hash_invitation_token,
)
from .permissions import (
    can_assign_role,
    can_manage_workforce,
    has_org_permission,
    is_last_active_owner,
    permissions_for_role,
)
from .serializers import (
    OrganizationDepartmentSerializer,
    OrganizationDocumentSerializer,
    OrganizationInvitationAcceptSerializer,
    OrganizationInvitationCreateSerializer,
    OrganizationInvitationDetailsSerializer,
    OrganizationInvitationSerializer,
    OrganizationMemberCreateSerializer,
    OrganizationMemberSerializer,
    OrganizationSerializer,
    OrganizationVerificationSerializer,
)

ROLE_TO_USER_ROLE = {
    Membership.Role.OWNER: User.Role.PROVIDER_ADMIN,
    Membership.Role.ADMIN: User.Role.PROVIDER_ADMIN,
    Membership.Role.STAFF: User.Role.PROVIDER_STAFF,
    Membership.Role.PRODUCT_MANAGER: User.Role.PROVIDER_STAFF,
    Membership.Role.UNDERWRITER: User.Role.PROVIDER_STAFF,
    Membership.Role.SALES_MANAGER: User.Role.PROVIDER_STAFF,
    Membership.Role.FINANCE_OFFICER: User.Role.PROVIDER_STAFF,
    Membership.Role.ANALYST: User.Role.PROVIDER_STAFF,
    Membership.Role.HR_MANAGER: User.Role.PROVIDER_STAFF,
    Membership.Role.CUSTOMER_SERVICE: User.Role.PROVIDER_STAFF,
    Membership.Role.BROKER_RELATIONSHIP_MANAGER: User.Role.PROVIDER_STAFF,
    Membership.Role.AGENT: User.Role.AGENT,
    Membership.Role.INSPECTOR: User.Role.INSPECTOR,
    Membership.Role.CLAIMS: User.Role.CLAIMS_OFFICER,
}


def sync_membership_user(user, role):
    mapped_role = ROLE_TO_USER_ROLE.get(role)
    if user.role == User.Role.CUSTOMER and mapped_role:
        user.role = mapped_role
        user.save(update_fields=["role"])
    if role == Membership.Role.AGENT:
        AgentProfile.objects.get_or_create(user=user)
    if role == Membership.Role.INSPECTOR:
        InspectorProfile.objects.get_or_create(user=user)


def validate_org_department(organization, department_id):
    if not department_id:
        return None
    department = OrganizationDepartment.objects.filter(pk=department_id, organization=organization).first()
    if not department:
        raise ValidationError({"department": "Choose a department in this organization."})
    return department


def notify_org_leaders(organization, title, message, link="", exclude=None):
    recipients = organization.memberships.filter(
        role__in={Membership.Role.OWNER, Membership.Role.ADMIN},
        is_active=True,
        status=Membership.Status.ACTIVE,
    ).select_related("user")
    for membership in recipients:
        if exclude and membership.user_id == exclude.id:
            continue
        notify(membership.user, title, message, "organization", link)


def invitation_link(invitation, raw_token=None):
    token = raw_token or getattr(invitation, "_raw_token", "")
    if not token:
        return ""
    return f"/invitations/accept?token={token}"


class OrganizationViewSet(viewsets.ModelViewSet):
    serializer_class = OrganizationSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["organization_type", "status"]
    search_fields = ["name", "registration_number", "email"]
    ordering_fields = ["name", "created_at", "status"]

    def get_queryset(self):
        qs = (
            Organization.objects.all()
            .select_related("verified_by")
            .annotate(member_count_ann=Count("memberships", distinct=True))
            .order_by("name", "id")
        )
        if is_platform_admin(self.request.user):
            return qs
        return qs.filter(id__in=user_org_ids(self.request.user))

    def perform_create(self, serializer):
        if not is_platform_admin(self.request.user):
            raise PermissionDenied("Only platform administrators can create organizations directly.")
        serializer.save()

    def perform_update(self, serializer):
        org = self.get_object()
        if not is_platform_admin(self.request.user) and not has_org_permission(
            self.request.user, org.id, "profile", write=True
        ):
            raise PermissionDenied("Not allowed to update this organization.")
        serializer.save()

    def perform_destroy(self, instance):
        if not is_platform_admin(self.request.user):
            raise PermissionDenied("Only platform administrators can delete organizations.")
        log_action(self.request.user, "organization.deleted", instance, changes={"name": instance.name})
        instance.delete()

    @action(detail=True, methods=["post"], permission_classes=[IsPlatformAdmin])
    def verify(self, request, pk=None):
        org = self.get_object()
        serializer = OrganizationVerificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        act = serializer.validated_data["action"]
        reason = serializer.validated_data.get("reason", "")
        old_status = org.status
        if act == "verify":
            org.verify(request.user)
            if org.organization_type == Organization.Type.INSURER:
                from apps.insurance.models import Insurer

                Insurer.objects.get_or_create(
                    organization=org,
                    defaults={"display_name": org.name, "license_number": org.registration_number},
                )
            for m in org.memberships.filter(is_active=True, status=Membership.Status.ACTIVE).select_related("user"):
                notify(m.user, "Organization verified", f"{org.name} has been verified.", "organization")
        elif act == "reject":
            org.status = Organization.Status.REJECTED
            org.rejection_reason = reason
            org.save(update_fields=["status", "rejection_reason"])
        elif act == "more_info":
            org.status = Organization.Status.MORE_INFO
            org.rejection_reason = reason
            org.save(update_fields=["status", "rejection_reason"])
        elif act == "suspend":
            org.status = Organization.Status.SUSPENDED
            org.save(update_fields=["status"])
        elif act == "reactivate":
            org.status = Organization.Status.VERIFIED
            org.verified_at = timezone.now()
            org.save(update_fields=["status", "verified_at"])
        from apps.organizations.models import OrganizationStatusHistory

        OrganizationStatusHistory.objects.create(
            organization=org, from_status=old_status, to_status=org.status,
            changed_by=request.user, notes=reason,
        )
        log_action(
            request.user,
            "organization.status_changed",
            org,
            changes={"from": old_status, "to": org.status, "reason": reason},
            request=request,
        )
        return Response(OrganizationSerializer(org).data)

    @action(detail=True, methods=["get"])
    def workforce(self, request, pk=None):
        org = self.get_object()
        if not is_platform_admin(request.user) and not has_org_permission(request.user, org.id, "workforce"):
            raise PermissionDenied("Your organisation role cannot view the workforce.")
        counts = org.memberships.aggregate(
            active=Count("id", filter=Q(is_active=True, status=Membership.Status.ACTIVE)),
            suspended=Count("id", filter=Q(status=Membership.Status.SUSPENDED)),
            deactivated=Count("id", filter=Q(status=Membership.Status.DEACTIVATED)),
        )
        membership = None
        if not is_platform_admin(request.user):
            membership = Membership.objects.filter(
                user=request.user,
                organization=org,
                is_active=True,
                status=Membership.Status.ACTIVE,
            ).first()
        role = membership.role if membership else None
        return Response(
            {
                "organization": OrganizationSerializer(org).data,
                "counts": {
                    "employees": counts["active"],
                    "suspended": counts["suspended"],
                    "deactivated": counts["deactivated"],
                    "departments": org.departments.count(),
                    "pending_invitations": org.invitations.filter(status=OrganizationInvitation.Status.PENDING).count(),
                },
                "role": role,
                "permissions": permissions_for_role(role) if role else [],
                "can_manage": bool(is_platform_admin(request.user) or can_manage_workforce(request.user, org.id)),
            }
        )

    @action(detail=True, methods=["get"])
    def employees(self, request, pk=None):
        org = self.get_object()
        if not is_platform_admin(request.user) and not has_org_permission(request.user, org.id, "workforce"):
            raise PermissionDenied("Your organisation role cannot view employees.")
        qs = org.memberships.select_related("user", "department").order_by("user__email")
        role = request.query_params.get("role")
        member_status = request.query_params.get("status")
        department = request.query_params.get("department")
        search = request.query_params.get("search", "").strip()
        if role:
            qs = qs.filter(role=role)
        if member_status:
            qs = qs.filter(status=member_status)
        if department:
            qs = qs.filter(department_id=department)
        if search:
            qs = qs.filter(Q(user__email__icontains=search) | Q(user__first_name__icontains=search) | Q(user__last_name__icontains=search))
        return Response(OrganizationMemberSerializer(qs, many=True).data)

    @action(detail=True, methods=["get", "post"], url_path="members")
    def members(self, request, pk=None):
        org = self.get_object()
        if request.method == "GET":
            if not is_platform_admin(request.user) and not has_org_permission(request.user, org.id, "workforce"):
                raise PermissionDenied("Your organisation role cannot view members.")
            qs = org.memberships.select_related("user", "department")
            return Response(OrganizationMemberSerializer(qs, many=True).data)

        self._assert_can_manage_members(request, org)
        serializer = OrganizationMemberCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        role = serializer.validated_data["role"]
        if not can_assign_role(request.user, org.id, role):
            raise PermissionDenied("You cannot assign this organisation role.")
        department = validate_org_department(org, serializer.validated_data.get("department"))
        target = User.objects.filter(email__iexact=email).first()
        if not target:
            raise ValidationError({"email": "No registered user with this email. Ask them to register first."})
        if Membership.objects.filter(user=target, organization=org).exists():
            raise ValidationError({"email": "User is already a member of this organization."})
        with transaction.atomic():
            membership = Membership.objects.create(
                user=target,
                organization=org,
                role=role,
                department=department,
                job_title=serializer.validated_data.get("job_title", ""),
                invited_by=request.user,
            )
            sync_membership_user(target, role)
            log_action(
                request.user,
                "organization.member_added",
                membership,
                changes={"email": target.email, "role": role, "organization": str(org.id)},
                request=request,
            )
        notify(target, "Organization membership", f"You were added to {org.name} as {role}.", "organization")
        return Response(OrganizationMemberSerializer(membership).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["patch", "delete"], url_path=r"members/(?P<member_id>[^/.]+)")
    def member_detail(self, request, pk=None, member_id=None):
        org = self.get_object()
        self._assert_can_manage_members(request, org)
        membership = get_object_or_404(Membership, pk=member_id, organization=org)
        if membership.role == Membership.Role.OWNER and not is_platform_admin(request.user):
            actor = Membership.objects.filter(
                user=request.user,
                organization=org,
                is_active=True,
                status=Membership.Status.ACTIVE,
            ).first()
            if not actor or actor.role != Membership.Role.OWNER:
                raise PermissionDenied("Only the organisation owner can change owner membership.")

        if request.method == "DELETE":
            if is_last_active_owner(membership):
                raise ValidationError("The organisation must retain at least one active owner.")
            before = {"role": membership.role, "status": membership.status}
            membership.status = Membership.Status.DEACTIVATED
            membership.is_active = False
            membership.save(update_fields=["status", "is_active", "updated_at"])
            log_action(
                request.user,
                "organization.member_deactivated",
                membership,
                changes={"before": before, "after": {"role": membership.role, "status": membership.status}},
                request=request,
            )
            notify(
                membership.user,
                "Organization membership deactivated",
                f"Your membership in {org.name} is now deactivated.",
                "organization",
            )
            return Response(status=status.HTTP_204_NO_CONTENT)

        role = request.data.get("role", membership.role)
        if role not in dict(Membership.Role.choices):
            raise ValidationError({"role": "Invalid role."})
        before = {"role": membership.role, "status": membership.status}
        if role != membership.role and not can_assign_role(request.user, org.id, role):
            raise PermissionDenied("You cannot grant this organisation role.")
        if role != membership.role and membership.role == Membership.Role.OWNER and is_last_active_owner(membership):
            raise ValidationError("The organisation must retain at least one active owner.")

        new_status = request.data.get("status")
        if new_status is None and "is_active" in request.data:
            new_status = (
                Membership.Status.ACTIVE
                if bool(request.data["is_active"])
                else Membership.Status.DEACTIVATED
            )
        if new_status is not None and new_status not in dict(Membership.Status.choices):
            raise ValidationError({"status": "Invalid status."})
        if new_status and new_status != Membership.Status.ACTIVE and is_last_active_owner(membership):
            raise ValidationError("The organisation must retain at least one active owner.")

        membership.role = role
        if new_status is not None:
            membership.status = new_status
            membership.is_active = new_status == Membership.Status.ACTIVE
        if "department" in request.data:
            membership.department = validate_org_department(org, request.data.get("department"))
        if "job_title" in request.data:
            membership.job_title = request.data.get("job_title", "")
        with transaction.atomic():
            membership.save()
            sync_membership_user(membership.user, role)
            log_action(
                request.user,
                "organization.member_updated",
                membership,
                changes={"before": before, "after": {"role": role, "status": membership.status}},
                request=request,
            )
        notify(
            membership.user,
            "Organization membership updated",
            f"Your {org.name} role is now {membership.get_role_display()} ({membership.status}).",
            "organization",
        )
        return Response(OrganizationMemberSerializer(membership).data)

    @action(detail=True, methods=["get", "post"], url_path="documents")
    def documents(self, request, pk=None):
        org = self.get_object()
        if request.method == "GET":
            return Response(
                OrganizationDocumentSerializer(
                    org.documents.all(), many=True, context=self.get_serializer_context()
                ).data
            )
        serializer = OrganizationDocumentSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        serializer.save(organization=org, uploaded_by=request.user)
        log_action(
            request.user,
            "organization.document_uploaded",
            org,
            changes={"document": str(serializer.instance.id)},
            request=request,
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(
        detail=True,
        methods=["get"],
        url_path=r"documents/(?P<doc_id>[^/.]+)/download",
        url_name="document-download",
    )
    def download_document(self, request, pk=None, doc_id=None):
        org = self.get_object()
        doc = get_object_or_404(OrganizationDocument, pk=doc_id, organization=org)
        response = protected_file_response(doc.file)
        if response is None:
            return Response({"detail": "Document file is unavailable."}, status=404)
        log_action(
            request.user,
            "organization.document_downloaded",
            org,
            changes={"document": str(doc.id), "filename": doc.file.name},
            request=request,
        )
        return response

    def _assert_can_manage_members(self, request, org):
        if is_platform_admin(request.user):
            return
        if not can_manage_workforce(request.user, org.id):
            raise PermissionDenied("Your organisation role cannot manage the workforce.")


class OrganizationDepartmentViewSet(viewsets.ModelViewSet):
    serializer_class = OrganizationDepartmentSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = OrganizationDepartment.objects.select_related("organization").order_by("name")
        if not is_platform_admin(self.request.user):
            qs = qs.filter(organization_id__in=user_org_ids(self.request.user))
        organization_id = self.request.query_params.get("organization")
        if organization_id:
            qs = qs.filter(organization_id=organization_id)
        return qs

    def perform_create(self, serializer):
        org = get_object_or_404(Organization, pk=serializer.validated_data["organization"].id)
        if not is_platform_admin(self.request.user) and not can_manage_workforce(self.request.user, org.id):
            raise PermissionDenied("Your organisation role cannot manage departments.")
        serializer.save()
        log_action(
            self.request.user,
            "organization.department_created",
            serializer.instance,
            changes={"name": serializer.instance.name},
            request=self.request,
        )

    def perform_update(self, serializer):
        org = serializer.instance.organization
        if not is_platform_admin(self.request.user) and not can_manage_workforce(self.request.user, org.id):
            raise PermissionDenied("Your organisation role cannot manage departments.")
        before = serializer.instance.name
        serializer.save()
        log_action(
            self.request.user,
            "organization.department_updated",
            serializer.instance,
            changes={"before": before, "after": serializer.instance.name},
            request=self.request,
        )

    def perform_destroy(self, instance):
        org = instance.organization
        if not is_platform_admin(self.request.user) and not can_manage_workforce(self.request.user, org.id):
            raise PermissionDenied("Your organisation role cannot manage departments.")
        changes = {"name": instance.name}
        instance.members.update(department=None)
        instance.invitations.update(department=None)
        log_action(
            self.request.user,
            "organization.department_deleted",
            instance,
            changes=changes,
            request=self.request,
        )
        instance.delete()


class OrganizationInvitationViewSet(viewsets.ModelViewSet):
    serializer_class = OrganizationInvitationSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = OrganizationInvitation.objects.select_related(
            "organization", "department", "invited_by", "accepted_by"
        )
        if self.action in {"accept", "details"}:
            return qs
        if not is_platform_admin(self.request.user):
            qs = qs.filter(organization_id__in=user_org_ids(self.request.user))
        organization_id = self.request.query_params.get("organization")
        if organization_id:
            qs = qs.filter(organization_id=organization_id)
        return qs

    def create(self, request, *args, **kwargs):
        org = get_object_or_404(Organization, pk=request.data.get("organization"))
        if not is_platform_admin(request.user) and not can_manage_workforce(request.user, org.id):
            raise PermissionDenied("Your organisation role cannot invite employees.")
        serializer = OrganizationInvitationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data
        role = payload["role"]
        if not can_assign_role(request.user, org.id, role):
            raise PermissionDenied("You cannot assign this organisation role.")
        email = payload["email"]
        if Membership.objects.filter(
            user__email__iexact=email,
            organization=org,
            is_active=True,
            status=Membership.Status.ACTIVE,
        ).exists():
            raise ValidationError({"email": "This user is already an active employee."})
        if OrganizationInvitation.objects.filter(
            organization=org,
            email__iexact=email,
            status=OrganizationInvitation.Status.PENDING,
            expires_at__gt=timezone.now(),
        ).exists():
            raise ValidationError({"email": "A valid invitation is already pending for this email."})
        days = payload.pop("expires_in_days", 7)
        department = validate_org_department(org, payload.get("department"))
        raw_token = generate_invitation_token()
        invitation = serializer.save(
            organization=org,
            department=department,
            invited_by=request.user,
            token_hash=hash_invitation_token(raw_token),
            status=OrganizationInvitation.Status.PENDING,
            expires_at=timezone.now() + timedelta(days=days),
        )
        invitation._raw_token = raw_token
        log_action(
            request.user,
            "organization.invitation_created",
            invitation,
            changes={"email": email, "role": role, "organization": str(org.id)},
            request=request,
        )
        target = User.objects.filter(email__iexact=email).first()
        if target:
            notify(
                target,
                "Organisation invitation",
                f"You were invited to join {org.name} as {invitation.get_role_display()}.",
                "organization",
                invitation_link(invitation, raw_token),
            )
        return Response(
            OrganizationInvitationSerializer(invitation, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["get"], url_path="details")
    def details(self, request):
        serializer = OrganizationInvitationAcceptSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        invitation = get_object_or_404(
            OrganizationInvitation,
            token_hash=hash_invitation_token(serializer.validated_data["token"]),
        )
        if invitation.status == OrganizationInvitation.Status.PENDING and invitation.expires_at <= timezone.now():
            invitation.status = OrganizationInvitation.Status.EXPIRED
            invitation.save(update_fields=["status", "updated_at"])
            log_action(None, "organization.invitation_expired", invitation, request=request)
        if invitation.email.lower() != request.user.email.lower():
            raise PermissionDenied("This invitation was issued for another email address.")
        return Response(OrganizationInvitationDetailsSerializer(invitation).data)

    @action(detail=False, methods=["post"])
    def accept(self, request):
        serializer = OrganizationInvitationAcceptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token = serializer.validated_data["token"]
        invitation = OrganizationInvitation.objects.select_related("organization").filter(
            token_hash=hash_invitation_token(token)
        ).first()
        if not invitation:
            raise ValidationError({"token": "This invitation link is invalid."})
        if invitation.status != OrganizationInvitation.Status.PENDING:
            raise ValidationError({"token": "This invitation has already been used or revoked."})
        if invitation.expires_at <= timezone.now():
            invitation.status = OrganizationInvitation.Status.EXPIRED
            invitation.save(update_fields=["status", "updated_at"])
            log_action(None, "organization.invitation_expired", invitation, request=request)
            raise ValidationError({"token": "This invitation has expired."})
        if invitation.email.lower() != request.user.email.lower():
            raise PermissionDenied("This invitation was issued for another email address.")

        with transaction.atomic():
            membership = Membership.objects.filter(user=request.user, organization=invitation.organization).first()
            if membership and membership.status == Membership.Status.ACTIVE and membership.is_active:
                raise ValidationError("You are already an active member of this organization.")
            if membership:
                before = {"role": membership.role, "status": membership.status}
                membership.role = invitation.role
                membership.department = invitation.department
                membership.status = Membership.Status.ACTIVE
                membership.is_active = True
                membership.invited_by = invitation.invited_by
                membership.save()
                log_action(
                    request.user,
                    "organization.member_reactivated",
                    membership,
                    changes={"before": before, "after": {"role": membership.role, "status": membership.status}},
                    request=request,
                )
            else:
                membership = Membership.objects.create(
                    user=request.user,
                    organization=invitation.organization,
                    role=invitation.role,
                    department=invitation.department,
                    invited_by=invitation.invited_by,
                    status=Membership.Status.ACTIVE,
                    is_active=True,
                )
                log_action(
                    request.user,
                    "organization.member_added",
                    membership,
                    changes={"source": "invitation", "role": membership.role},
                    request=request,
                )
            sync_membership_user(request.user, invitation.role)
            invitation.status = OrganizationInvitation.Status.ACCEPTED
            invitation.accepted_at = timezone.now()
            invitation.accepted_by = request.user
            invitation.token_hash = f"used-{uuid.uuid4().hex}"
            invitation.save(update_fields=["status", "accepted_at", "accepted_by", "token_hash", "updated_at"])
            log_action(
                request.user,
                "organization.invitation_accepted",
                invitation,
                changes={"organization": str(invitation.organization_id), "role": invitation.role},
                request=request,
            )
        notify_org_leaders(
            invitation.organization,
            "Organisation invitation accepted",
            f"{request.user.email} joined {invitation.organization.name} as {membership.get_role_display()}.",
            exclude=request.user,
        )
        return Response(OrganizationMemberSerializer(membership).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def resend(self, request, pk=None):
        invitation = self.get_object()
        if not is_platform_admin(request.user) and not can_manage_workforce(request.user, invitation.organization_id):
            raise PermissionDenied("Your organisation role cannot manage invitations.")
        if invitation.status not in {
            OrganizationInvitation.Status.PENDING,
            OrganizationInvitation.Status.EXPIRED,
        }:
            raise ValidationError("Only pending or expired invitations can be resent.")
        raw_token = generate_invitation_token()
        invitation.token_hash = hash_invitation_token(raw_token)
        invitation.status = OrganizationInvitation.Status.PENDING
        invitation.expires_at = timezone.now() + timedelta(days=7)
        invitation.revoked_at = None
        invitation._raw_token = raw_token
        invitation.save(update_fields=["token_hash", "status", "expires_at", "revoked_at", "updated_at"])
        log_action(
            request.user,
            "organization.invitation_resent",
            invitation,
            changes={"email": invitation.email},
            request=request,
        )
        target = User.objects.filter(email__iexact=invitation.email).first()
        if target:
            notify(
                target,
                "Organisation invitation refreshed",
                f"A fresh invitation is available for {invitation.organization.name}.",
                "organization",
                invitation_link(invitation, raw_token),
            )
        return Response(
            OrganizationInvitationSerializer(invitation, context=self.get_serializer_context()).data
        )

    @action(detail=True, methods=["post"])
    def revoke(self, request, pk=None):
        invitation = self.get_object()
        if not is_platform_admin(request.user) and not can_manage_workforce(request.user, invitation.organization_id):
            raise PermissionDenied("Your organisation role cannot manage invitations.")
        if invitation.status != OrganizationInvitation.Status.PENDING:
            raise ValidationError("Only pending invitations can be revoked.")
        invitation.status = OrganizationInvitation.Status.REVOKED
        invitation.revoked_at = timezone.now()
        invitation.token_hash = f"revoked-{uuid.uuid4().hex}"
        invitation.save(update_fields=["status", "revoked_at", "token_hash", "updated_at"])
        log_action(
            request.user,
            "organization.invitation_revoked",
            invitation,
            changes={"email": invitation.email},
            request=request,
        )
        target = User.objects.filter(email__iexact=invitation.email).first()
        if target:
            notify(
                target,
                "Organisation invitation revoked",
                f"Your invitation to {invitation.organization.name} was revoked.",
                "organization",
            )
        return Response(
            OrganizationInvitationSerializer(invitation, context=self.get_serializer_context()).data
        )


class MyOrganizationsView(viewsets.ViewSet):
    permission_classes = [IsAuthenticated]

    def list(self, request):
        memberships = (
            Membership.objects.filter(
                user=request.user,
                is_active=True,
                status=Membership.Status.ACTIVE,
            )
            .select_related("organization", "department")
            .order_by("organization__name")
        )
        data = [
            {
                "membership_id": str(m.id),
                "role": m.role,
                "status": m.status,
                "organization": OrganizationSerializer(m.organization).data,
            }
            for m in memberships
        ]
        return Response(data)
