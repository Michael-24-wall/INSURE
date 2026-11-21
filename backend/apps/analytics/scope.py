from dataclasses import dataclass
from typing import Optional

from django.core.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.common.models import is_platform_admin, user_org_ids
from apps.insurance.models import Insurer
from apps.organizations.models import Membership
from apps.organizations.permissions import has_org_permission


@dataclass(frozen=True)
class AnalyticsScope:
    is_admin: bool
    insurer_ids: Optional[list]
    org_ids: Optional[list]
    broker_id: Optional[str] = None
    employee_id: Optional[str] = None
    can_view_all_employees: bool = False

    @property
    def insurer_filter(self):
        return {} if self.insurer_ids is None else {"id__in": self.insurer_ids}


def _require_identity(user):
    if not user or not user.is_authenticated:
        raise PermissionDenied("Authentication is required.")
    if user.role == User.Role.CUSTOMER:
        raise PermissionDenied("Customer accounts cannot access management analytics.")


def _org_ids_with_permission(user, permission):
    return [
        org_id
        for org_id in user_org_ids(user)
        if has_org_permission(user, org_id, permission)
    ]


def _insurer_ids_for_orgs(org_ids):
    if not org_ids:
        return []
    return list(Insurer.objects.filter(organization_id__in=org_ids).values_list("id", flat=True))


def insurer_ids_with_permission(user, permission):
    _require_identity(user)
    if is_platform_admin(user):
        return None
    return _insurer_ids_for_orgs(_org_ids_with_permission(user, permission))


def _require_insurer_scope(user, permissions):
    _require_identity(user)
    if is_platform_admin(user):
        return AnalyticsScope(True, None, None)
    org_ids = set()
    for permission in permissions:
        org_ids.update(_org_ids_with_permission(user, permission))
    insurer_ids = _insurer_ids_for_orgs(sorted(org_ids))
    if not insurer_ids:
        raise PermissionDenied("You are not authorized for this analytics scope.")
    return AnalyticsScope(False, insurer_ids, sorted(org_ids))


def executive_scope(user):
    return _require_insurer_scope(user, ["analytics"])


def finance_scope(user):
    return _require_insurer_scope(user, ["finance"])


def claims_scope(user):
    return _require_insurer_scope(user, ["claims"])


def product_scope(user):
    return _require_insurer_scope(user, ["products", "analytics"])


def broker_scope(user):
    _require_identity(user)
    if is_platform_admin(user):
        return AnalyticsScope(True, None, None)
    if user.role == User.Role.BROKER:
        profile = getattr(user, "broker_profile", None)
        if profile is None:
            raise PermissionDenied("Broker profile is unavailable.")
        insurer_ids = list(
            profile.appointments.values_list("insurer_id", flat=True).distinct()
        ) + list(profile.customer_referrals.values_list("insurer_id", flat=True).distinct())
        return AnalyticsScope(
            False,
            list(dict.fromkeys(insurer_ids)),
            [],
            broker_id=str(profile.id),
        )
    return _require_insurer_scope(user, ["brokers"])


def employee_scope(user):
    _require_identity(user)
    if is_platform_admin(user):
        return AnalyticsScope(True, None, None, can_view_all_employees=True)
    manager_org_ids = []
    reporting_org_ids = []
    for org_id in user_org_ids(user):
        membership = Membership.objects.filter(
            user=user,
            organization_id=org_id,
            is_active=True,
            status=Membership.Status.ACTIVE,
        ).first()
        if not membership:
            continue
        if membership.role in {Membership.Role.OWNER, Membership.Role.ADMIN, Membership.Role.HR_MANAGER}:
            manager_org_ids.append(org_id)
        if has_org_permission(user, org_id, "analytics") or has_org_permission(user, org_id, "applications"):
            reporting_org_ids.append(org_id)
    if manager_org_ids:
        return AnalyticsScope(False, _insurer_ids_for_orgs(manager_org_ids), manager_org_ids, can_view_all_employees=True)
    insurer_ids = _insurer_ids_for_orgs(reporting_org_ids)
    if not insurer_ids:
        raise PermissionDenied("You are not authorized for employee analytics.")
    return AnalyticsScope(False, insurer_ids, reporting_org_ids, employee_id=str(user.id))


def platform_scope(user):
    _require_identity(user)
    if not is_platform_admin(user):
        raise PermissionDenied("Platform administrator access is required.")
    return AnalyticsScope(True, None, None)


def scope_for_report(user, report_type):
    return {
        "customer_acquisition": executive_scope,
        "applications": executive_scope,
        "policy_issuance": executive_scope,
        "broker_performance": broker_scope,
        "employee_productivity": employee_scope,
        "product_performance": product_scope,
        "claims_operations": claims_scope,
        "payment_activity": finance_scope,
        "marketplace_performance": platform_scope,
    }.get(report_type, executive_scope)(user)
