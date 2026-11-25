from rest_framework.permissions import BasePermission

from apps.accounts.models import User
from apps.broker_network.permissions import broker_for_user


class IsBrokerAuthor(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.role == User.Role.BROKER
            and broker_for_user(user)
        )
