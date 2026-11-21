from rest_framework.exceptions import PermissionDenied

from apps.common.models import is_platform_admin
from apps.organizations.permissions import has_insurer_permission


def assert_product_manager(user, product):
    if not has_insurer_permission(user, product.insurer, "products", write=True):
        raise PermissionDenied("You do not manage this insurer's products.")


def assert_product_viewer(user, product):
    if not has_insurer_permission(user, product.insurer, "products", write=False):
        raise PermissionDenied("You do not have access to this insurer's products.")


def assert_platform_moderator(user):
    if not is_platform_admin(user):
        raise PermissionDenied("Only platform moderators can perform this action.")


def assert_insurer_context(user, insurer):
    if not has_insurer_permission(user, insurer, "products", write=True):
        raise PermissionDenied("You do not manage this insurer's products.")


def assert_product_owner(user, product):
    assert_product_manager(user, product)
    assert_platform_moderator_not_acting_as_insurer(user, product)


def assert_platform_moderator_not_acting_as_insurer(user, product):
    if is_platform_admin(user) and not has_insurer_membership(user, product.insurer):
        raise PermissionDenied("Platform moderators cannot create or edit insurer-owned products.")


def has_insurer_membership(user, insurer):
    from apps.organizations.permissions import membership_for

    return bool(membership_for(user, insurer.organization_id))
