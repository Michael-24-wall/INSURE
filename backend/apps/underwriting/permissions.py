from rest_framework.exceptions import PermissionDenied

from apps.broker_network.models import BrokerProfile, InsurerBrokerAppointment
from apps.common.models import is_platform_admin
from apps.customer_attribution.models import CustomerAttribution
from apps.insurer_crm.permissions import ASSIGNABLE_ROLES, MANAGER_ROLES
from apps.organizations.models import Membership
from apps.organizations.permissions import has_insurer_permission, has_org_permission, membership_for


def insurer_membership(user, insurer):
    if not user or not user.is_authenticated or insurer is None:
        return None
    return membership_for(user, insurer.organization_id)


def insurer_role(user, insurer):
    membership = insurer_membership(user, insurer)
    return membership.role if membership else None


def assert_platform_admin(user, message="Platform administrator access is required"):
    if not is_platform_admin(user):
        raise PermissionDenied(message)


def assert_rule_owner(user, insurer):
    if insurer is None:
        assert_platform_admin(user, "Only platform administrators can manage baseline underwriting rules")
        return
    membership = insurer_membership(user, insurer)
    if not membership or not has_org_permission(user, insurer.organization_id, "products", write=True):
        raise PermissionDenied("You do not have access to this insurer's underwriting rules")


def assert_rule_viewer(user, rule_set):
    if is_platform_admin(user):
        return
    if rule_set.insurer is None:
        has_membership = Membership.objects.filter(
            user=user,
            is_active=True,
            status=Membership.Status.ACTIVE,
        ).exists()
        if rule_set.status == "approved" and has_membership:
            return
        raise PermissionDenied("Only platform administrators can view baseline underwriting rules")
    if not has_insurer_permission(user, rule_set.insurer, "products", write=False):
        raise PermissionDenied("You do not have access to this insurer's underwriting rules")


def broker_profile(user):
    if not user or not user.is_authenticated or user.role != "broker":
        return None
    return BrokerProfile.objects.filter(user=user).first()


def broker_can_view(user, assessment):
    profile = broker_profile(user)
    if not profile or not profile.can_operate:
        return False
    appointment = InsurerBrokerAppointment.objects.filter(
        broker=profile,
        insurer=assessment.insurer,
        status=InsurerBrokerAppointment.Status.ACTIVE,
    ).first()
    if not appointment or not appointment.can_create_referrals:
        return False
    return CustomerAttribution.objects.filter(
        customer=assessment.customer,
        insurer=assessment.insurer,
        broker=profile,
        status=CustomerAttribution.Status.ACTIVE,
        consent_granted=True,
    ).exists()


def assert_assessment_access(user, assessment, write=False):
    if is_platform_admin(user):
        return
    if assessment.customer_id == user.id:
        if write:
            raise PermissionDenied("Customers cannot change underwriting records")
        return
    if assessment.insurer_id and has_insurer_permission(user, assessment.insurer, "applications", write=write):
        return
    if not write and broker_can_view(user, assessment):
        return
    raise PermissionDenied("You do not have access to this underwriting assessment")


def _insurer_for(target):
    return getattr(target, "insurer", target)


def assert_insurer_write(user, assessment, permission="applications"):
    insurer = _insurer_for(assessment)
    membership = insurer_membership(user, insurer)
    if not membership or not has_org_permission(user, insurer.organization_id, permission, write=True):
        raise PermissionDenied("You do not have permission to manage this underwriting assessment")


def assert_assignment_manager(user, assessment):
    assert_insurer_write(user, assessment)
    role = insurer_role(user, _insurer_for(assessment))
    if role not in MANAGER_ROLES and role != Membership.Role.UNDERWRITER:
        raise PermissionDenied("Only authorized insurer managers can manage underwriting assignments")


def assert_assignable(actor, target_user, insurer):
    membership = insurer_membership(target_user, insurer)
    if not membership or membership.role not in ASSIGNABLE_ROLES:
        raise PermissionDenied("The selected employee is not assignable to underwriting assessments")
    if not has_org_permission(target_user, membership.organization_id, "applications", write=True):
        raise PermissionDenied("The selected employee is not assignable to underwriting assessments")


def authority_for(user, assessment, outcome=None):
    from .models import UnderwritingAuthority

    role = insurer_role(user, assessment.insurer)
    if not role:
        raise PermissionDenied("Underwriting decisions require active insurer membership")
    assert_insurer_write(user, assessment)
    candidates = list(
        UnderwritingAuthority.objects.filter(
            insurer=assessment.insurer,
            active=True,
            role=role,
        )
    )
    authority = next(
        (item for item in candidates if item.category_profile_id == assessment.category_profile_id),
        None,
    ) or next((item for item in candidates if item.category_profile_id is None), None)
    if not authority or not authority.can_review:
        raise PermissionDenied("Your insurer role has no configured underwriting authority")
    if outcome in {"approved", "approved_with_conditions"} and not authority.can_approve:
        raise PermissionDenied("Your insurer role cannot approve this assessment")
    if outcome == "declined" and not authority.can_decline:
        raise PermissionDenied("Your insurer role cannot decline this assessment")
    return authority


def viewer_is_internal(user, assessment):
    return is_platform_admin(user) or bool(
        assessment.insurer_id and has_insurer_permission(user, assessment.insurer, "applications", write=False)
    )
