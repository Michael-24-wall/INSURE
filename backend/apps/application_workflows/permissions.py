from rest_framework.exceptions import PermissionDenied

from apps.broker_network.models import BrokerProfile, InsurerBrokerAppointment
from apps.common.models import is_platform_admin
from apps.customer_attribution.models import CustomerAttribution
from apps.insurer_crm.permissions import assert_assignable as assert_insurer_assignable
from apps.organizations.permissions import SENSITIVE_ROLES, has_insurer_permission, membership_for

from .models import WorkflowStatus

CUSTOMER_WRITE_ACTIONS = {"update_details", "submit", "upload_document", "withdraw", "add_note"}
BROKER_WRITE_ACTIONS = {"upload_document", "add_note"}
EDITABLE_STATUSES = {
    WorkflowStatus.DRAFT,
    WorkflowStatus.SUBMITTED,
    WorkflowStatus.INFORMATION_REQUIRED,
    WorkflowStatus.DOCUMENTS_REQUIRED,
    WorkflowStatus.VALIDATION_PENDING,
}


def broker_profile(user):
    if not user or not user.is_authenticated or user.role != "broker":
        return None
    return BrokerProfile.objects.filter(user=user).first()


def broker_can_view_workflow(user, workflow):
    profile = broker_profile(user)
    if not profile or not profile.can_operate:
        return False
    appointment = InsurerBrokerAppointment.objects.filter(
        broker=profile,
        insurer=workflow.insurer,
        status=InsurerBrokerAppointment.Status.ACTIVE,
    ).first()
    if not appointment or not appointment.can_create_referrals:
        return False
    attribution_id = getattr(workflow, "attribution_id", None)
    if attribution_id:
        attribution = workflow.attribution
        return bool(
            attribution.status == CustomerAttribution.Status.ACTIVE
            and attribution.consent_granted
            and attribution.broker_id == profile.id
            and attribution.customer_id == workflow.customer_id
            and attribution.insurer_id == workflow.insurer.id
        )
    return CustomerAttribution.objects.filter(
        customer=workflow.customer,
        insurer=workflow.insurer,
        broker=profile,
        status=CustomerAttribution.Status.ACTIVE,
        consent_granted=True,
    ).exists()


def assert_application_access(user, workflow, write=False, action=None):
    if is_platform_admin(user):
        return
    if workflow.customer_id == user.id:
        if not write:
            return
        if action in CUSTOMER_WRITE_ACTIONS and workflow.status in EDITABLE_STATUSES:
            return
        raise PermissionDenied("Customers cannot perform this action at the current application stage")
    if broker_can_view_workflow(user, workflow):
        if not write:
            return
        if action in BROKER_WRITE_ACTIONS:
            return
        raise PermissionDenied("Brokers can only support attributed applications")
    if has_insurer_permission(user, workflow.insurer, "applications", write=write):
        return
    raise PermissionDenied("You do not have access to this application")


def assert_insurer_action(user, workflow):
    if not has_insurer_permission(user, workflow.insurer, "applications", write=True):
        raise PermissionDenied("Insurer application management permission is required")


def assert_assignable_user(user, workflow, target):
    assert_insurer_action(user, workflow)
    assert_insurer_assignable(target, workflow.insurer)


def can_view_internal_application_data(user, workflow):
    if not user or not user.is_authenticated:
        return False
    if is_platform_admin(user):
        return True
    membership = membership_for(user, workflow.insurer.organization_id) if workflow.insurer else None
    return bool(membership and membership.role in SENSITIVE_ROLES)


def can_view_sensitive_document(user, workflow):
    if not user or not user.is_authenticated:
        return False
    if is_platform_admin(user):
        return True
    if workflow.customer_id == user.id:
        return True
    membership = membership_for(user, workflow.insurer.organization_id) if workflow.insurer else None
    return bool(membership and membership.role in SENSITIVE_ROLES)


def assert_sensitive_document_access(user, workflow, document):
    assert_application_access(user, workflow, write=False)
    if document.sensitivity != "sensitive" or can_view_sensitive_document(user, workflow):
        return
    raise PermissionDenied("Sensitive documents require authorised access and active consent")


def can_view_legacy_motor(user, application):
    if is_platform_admin(user):
        return True
    if application.customer_id == user.id:
        return True
    if has_insurer_permission(user, application.insurer, "applications", write=False):
        return True
    return broker_can_view_workflow(user, application)
