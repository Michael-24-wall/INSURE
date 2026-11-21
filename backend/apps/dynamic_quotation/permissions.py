from rest_framework.exceptions import PermissionDenied

from apps.common.models import is_platform_admin
from apps.organizations.permissions import has_insurer_permission


def assert_platform_admin(user, message="Platform administrator access is required"):
    if not is_platform_admin(user):
        raise PermissionDenied(message)


def assert_insurer_config_access(user, insurer, write=False):
    if insurer is None:
        assert_platform_admin(user, "Only platform administrators can manage baseline quotation configurations")
        return
    if not has_insurer_permission(user, insurer, "products", write=write):
        raise PermissionDenied("You do not have access to this insurer's quotation configuration")


def assert_config_viewer(user, config):
    if is_platform_admin(user):
        return
    if config.insurer is None:
        raise PermissionDenied("Only platform administrators can manage baseline quotation configurations")
    if not has_insurer_permission(user, config.insurer, "products", write=False):
        raise PermissionDenied("You do not have access to this insurer's quotation configuration")


def assert_config_owner(user, config):
    assert_insurer_config_access(user, config.insurer, write=True)


def assert_quote_owner(user, quotation):
    if quotation.customer_id != user.id:
        raise PermissionDenied("You do not have access to this quotation")


def assert_quote_reviewer(user, quotation, write=True):
    if not has_insurer_permission(user, quotation.insurer, "quotations", write=write):
        raise PermissionDenied("You do not have permission to review this quotation")


def assert_quote_access(user, quotation):
    if is_platform_admin(user) or quotation.customer_id == user.id:
        return
    assert_quote_reviewer(user, quotation, write=False)


def assert_document_access(user, document):
    quotation = document.quotation
    if is_platform_admin(user) or quotation.customer_id == user.id:
        return
    assert_quote_reviewer(user, quotation, write=True)
    if document.sensitivity == "sensitive":
        has_consent = quotation.consents.filter(withdrawn_at__isnull=True, granted_at__isnull=False).exists()
        if not has_consent:
            raise PermissionDenied("Sensitive documents require active customer consent")
