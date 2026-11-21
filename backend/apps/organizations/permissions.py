"""Organisation membership permissions for insurer workspaces."""
from apps.common.models import is_platform_admin

from .models import Membership

ALL_ORG_ROLES = set(Membership.Role.values)

INSURER_PERMISSIONS = {
    "profile": {
        Membership.Role.OWNER,
        Membership.Role.ADMIN,
    },
    "workforce": {
        Membership.Role.OWNER,
        Membership.Role.ADMIN,
        Membership.Role.HR_MANAGER,
        Membership.Role.CUSTOMER_SERVICE,
        Membership.Role.BROKER_RELATIONSHIP_MANAGER,
    },
    "brokers": {
        Membership.Role.OWNER,
        Membership.Role.ADMIN,
        Membership.Role.STAFF,
        Membership.Role.UNDERWRITER,
        Membership.Role.SALES_MANAGER,
        Membership.Role.BROKER_RELATIONSHIP_MANAGER,
    },
    "team": {
        Membership.Role.OWNER,
        Membership.Role.ADMIN,
        Membership.Role.HR_MANAGER,
    },
    "onboarding": {
        Membership.Role.OWNER,
        Membership.Role.ADMIN,
    },
    "products": {
        Membership.Role.OWNER,
        Membership.Role.ADMIN,
        Membership.Role.STAFF,
        Membership.Role.PRODUCT_MANAGER,
        Membership.Role.UNDERWRITER,
    },
    "deals": {
        Membership.Role.OWNER,
        Membership.Role.ADMIN,
        Membership.Role.STAFF,
        Membership.Role.PRODUCT_MANAGER,
        Membership.Role.SALES_MANAGER,
        Membership.Role.BROKER_RELATIONSHIP_MANAGER,
    },
    "quotations": {
        Membership.Role.OWNER,
        Membership.Role.ADMIN,
        Membership.Role.STAFF,
        Membership.Role.UNDERWRITER,
        Membership.Role.SALES_MANAGER,
        Membership.Role.ANALYST,
        Membership.Role.CUSTOMER_SERVICE,
    },
    "applications": {
        Membership.Role.OWNER,
        Membership.Role.ADMIN,
        Membership.Role.STAFF,
        Membership.Role.UNDERWRITER,
        Membership.Role.SALES_MANAGER,
        Membership.Role.ANALYST,
        Membership.Role.CUSTOMER_SERVICE,
    },
    "policies": {
        Membership.Role.OWNER,
        Membership.Role.ADMIN,
        Membership.Role.STAFF,
        Membership.Role.UNDERWRITER,
        Membership.Role.SALES_MANAGER,
        Membership.Role.FINANCE_OFFICER,
        Membership.Role.ANALYST,
        Membership.Role.CUSTOMER_SERVICE,
    },
    "claims": {
        Membership.Role.OWNER,
        Membership.Role.ADMIN,
        Membership.Role.STAFF,
        Membership.Role.CLAIMS,
    },
    "finance": {
        Membership.Role.OWNER,
        Membership.Role.ADMIN,
        Membership.Role.FINANCE_OFFICER,
        Membership.Role.ANALYST,
    },
    "analytics": {
        Membership.Role.OWNER,
        Membership.Role.ADMIN,
        Membership.Role.STAFF,
        Membership.Role.PRODUCT_MANAGER,
        Membership.Role.UNDERWRITER,
        Membership.Role.SALES_MANAGER,
        Membership.Role.FINANCE_OFFICER,
        Membership.Role.ANALYST,
    },
}

READ_ONLY_PERMISSIONS = {"quotations", "applications", "policies", "analytics"}
READ_ONLY_ROLES = {
    Membership.Role.ANALYST,
    Membership.Role.CUSTOMER_SERVICE,
    Membership.Role.BROKER_RELATIONSHIP_MANAGER,
}

SENSITIVE_ROLES = {
    Membership.Role.OWNER,
    Membership.Role.ADMIN,
    Membership.Role.FINANCE_OFFICER,
    Membership.Role.UNDERWRITER,
}

ROLE_GRANTS = {
    Membership.Role.OWNER: set(ALL_ORG_ROLES),
    Membership.Role.ADMIN: ALL_ORG_ROLES - {Membership.Role.OWNER},
    Membership.Role.HR_MANAGER: {
        Membership.Role.STAFF,
        Membership.Role.HR_MANAGER,
        Membership.Role.CUSTOMER_SERVICE,
        Membership.Role.BROKER_RELATIONSHIP_MANAGER,
        Membership.Role.AGENT,
    },
    Membership.Role.BROKER_RELATIONSHIP_MANAGER: {
        Membership.Role.AGENT,
        Membership.Role.CUSTOMER_SERVICE,
    },
    Membership.Role.SALES_MANAGER: {Membership.Role.AGENT},
    Membership.Role.CLAIMS: set(),
    Membership.Role.CUSTOMER_SERVICE: set(),
    Membership.Role.FINANCE_OFFICER: set(),
    Membership.Role.INSPECTOR: set(),
    Membership.Role.ANALYST: set(),
    Membership.Role.PRODUCT_MANAGER: set(),
    Membership.Role.STAFF: set(),
    Membership.Role.UNDERWRITER: set(),
    Membership.Role.AGENT: set(),
}


def _write_roles_for(permission, roles):
    if permission in {"workforce", "team", "onboarding"}:
        return {
            Membership.Role.OWNER,
            Membership.Role.ADMIN,
            Membership.Role.HR_MANAGER,
        } & set(roles)
    return set(roles) - READ_ONLY_ROLES - ({Membership.Role.ANALYST} if permission in READ_ONLY_PERMISSIONS else set())


INSURER_PERMISSION_LEVELS = {
    permission: {
        role: "write" if role in _write_roles_for(permission, roles) else "read"
        for role in roles
    }
    for permission, roles in INSURER_PERMISSIONS.items()
}


def permissions_for_role(role):
    return [
        permission
        for permission, levels in INSURER_PERMISSION_LEVELS.items()
        if role in levels
    ]


def permission_levels_for_role(role):
    return {
        permission: levels[role]
        for permission, levels in INSURER_PERMISSION_LEVELS.items()
        if role in levels
    }


def membership_for(user, organization_id):
    if not user or not user.is_authenticated or not organization_id:
        return None
    return Membership.objects.filter(
        user=user,
        organization_id=organization_id,
        is_active=True,
        status=Membership.Status.ACTIVE,
    ).first()


def has_org_permission(user, organization_id, permission, write=False):
    if is_platform_admin(user):
        return True
    membership = membership_for(user, organization_id)
    if not membership:
        return False
    level = INSURER_PERMISSION_LEVELS.get(permission, {}).get(membership.role)
    if not level:
        return False
    if write:
        return level == "write"
    return True


def has_insurer_permission(user, insurer, permission, write=False):
    if is_platform_admin(user):
        return True
    if insurer is None:
        return False
    return has_org_permission(user, insurer.organization_id, permission, write=write)


def is_read_only_insurer_role(user, organization_id):
    membership = membership_for(user, organization_id)
    return bool(membership and membership.role in READ_ONLY_ROLES)


def can_manage_workforce(user, organization_id):
    return has_org_permission(user, organization_id, "workforce", write=True)


def can_assign_role(user, organization_id, role):
    if role not in ALL_ORG_ROLES:
        return False
    if is_platform_admin(user):
        return True
    membership = membership_for(user, organization_id)
    if not membership:
        return False
    if role in SENSITIVE_ROLES and membership.role not in {Membership.Role.OWNER, Membership.Role.ADMIN}:
        return False
    return role in ROLE_GRANTS.get(membership.role, set())


def active_owner_count(organization):
    return organization.memberships.filter(
        role=Membership.Role.OWNER,
        is_active=True,
        status=Membership.Status.ACTIVE,
    ).count()


def is_last_active_owner(membership):
    if not membership or membership.role != Membership.Role.OWNER:
        return False
    if membership.is_active is False or membership.status != Membership.Status.ACTIVE:
        return False
    return active_owner_count(membership.organization) == 1
