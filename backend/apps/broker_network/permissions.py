from apps.common.models import is_platform_admin
from apps.organizations.permissions import has_insurer_permission

from .models import BrokerProfile


def broker_for_user(user):
    if not user or not user.is_authenticated:
        return None
    return BrokerProfile.objects.filter(user=user).select_related("user", "organization").first()


def is_broker(user):
    return bool(broker_for_user(user))


def can_access_broker(user, broker, write=False):
    if not user or not user.is_authenticated or broker is None:
        return False
    if is_platform_admin(user):
        return True
    return broker.user_id == user.id and not write


def can_access_insurer(user, insurer, write=False):
    return has_insurer_permission(user, insurer, "brokers", write=write)
