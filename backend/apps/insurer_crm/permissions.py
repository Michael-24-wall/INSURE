from rest_framework.exceptions import PermissionDenied

from apps.common.models import is_platform_admin
from apps.insurer_crm.models import ApplicationAssignment
from apps.insurance.models import Insurer
from apps.organizations.models import Membership
from apps.organizations.permissions import has_org_permission, membership_for


ASSIGNABLE_ROLES = {
    Membership.Role.OWNER,
    Membership.Role.ADMIN,
    Membership.Role.STAFF,
    Membership.Role.UNDERWRITER,
    Membership.Role.SALES_MANAGER,
}

MANAGER_ROLES = {
    Membership.Role.OWNER,
    Membership.Role.ADMIN,
    Membership.Role.STAFF,
    Membership.Role.HR_MANAGER,
    Membership.Role.SALES_MANAGER,
}


def insurer_ids_for_permission(user, permission="applications", write=False):
    if is_platform_admin(user):
        return list(Insurer.objects.values_list("id", flat=True))
    org_ids = [
        org_id
        for org_id in _active_org_ids(user)
        if has_org_permission(user, org_id, permission, write=write)
    ]
    return list(
        Insurer.objects.filter(organization_id__in=org_ids).values_list("id", flat=True)
    )


def _active_org_ids(user):
    if not user or not user.is_authenticated:
        return []
    return list(
        Membership.objects.filter(
            user=user,
            is_active=True,
            status=Membership.Status.ACTIVE,
        ).values_list("organization_id", flat=True)
    )


def assert_insurer_access(user, insurer, permission="applications", write=False):
    if insurer is None:
        raise PermissionDenied("This record is not linked to an insurer.")
    if not has_org_permission(user, insurer.organization_id, permission, write=write):
        raise PermissionDenied("You are not authorized for this insurer record.")
    return insurer


def membership_role(user, insurer):
    if is_platform_admin(user):
        return Membership.Role.OWNER
    membership = membership_for(user, insurer.organization_id)
    return membership.role if membership else None


def can_manage_assignments(user, insurer):
    if is_platform_admin(user):
        return True
    role = membership_role(user, insurer)
    if role in MANAGER_ROLES:
        return True
    return bool(role and has_org_permission(user, insurer.organization_id, "applications", write=True))


def assert_can_manage_assignments(user, insurer):
    if not can_manage_assignments(user, insurer):
        raise PermissionDenied("Only authorized insurer managers can manage application assignments.")


def can_assign_to(user, insurer):
    if not user or not user.is_authenticated:
        return False
    if is_platform_admin(user):
        return True
    membership = membership_for(user, insurer.organization_id)
    if not membership or membership.role not in ASSIGNABLE_ROLES:
        return False
    return has_org_permission(user, insurer.organization_id, "applications", write=True)


def assert_assignable(user, insurer):
    if not can_assign_to(user, insurer):
        raise PermissionDenied(
            "The selected employee is not an active insurer member with application permissions."
        )


def can_manage_notes(user, insurer):
    return has_org_permission(user, insurer.organization_id, "applications", write=True)


def is_manager(user, insurer):
    return membership_role(user, insurer) in MANAGER_ROLES or is_platform_admin(user)


def current_assignment(application):
    return ApplicationAssignment.objects.filter(
        application=application, is_active=True
    ).first()
