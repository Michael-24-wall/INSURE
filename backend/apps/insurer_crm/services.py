from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.audit.services import log_action
from apps.insurance.models import Application
from apps.organizations.models import Membership
from apps.organizations.permissions import has_org_permission

from .models import (
    ApplicationAssignment,
    ApplicationAssignmentHistory,
    ApplicationDocumentRequest,
    ApplicationStatusHistory,
    CommunicationEvent,
)
from .permissions import assert_assignable, assert_can_manage_assignments, membership_role


ALLOWED_TRANSITIONS = {
    Application.Status.SUBMITTED: {
        Application.Status.UNDER_REVIEW,
        Application.Status.MORE_INFO,
        Application.Status.APPROVED,
        Application.Status.REJECTED,
    },
    Application.Status.UNDER_REVIEW: {
        Application.Status.MORE_INFO,
        Application.Status.APPROVED,
        Application.Status.REJECTED,
    },
    Application.Status.MORE_INFO: {
        Application.Status.UNDER_REVIEW,
        Application.Status.APPROVED,
        Application.Status.REJECTED,
    },
    Application.Status.APPROVED: {Application.Status.REJECTED},
}

DECISION_ROLES = {
    Membership.Role.OWNER,
    Membership.Role.ADMIN,
    Membership.Role.STAFF,
    Membership.Role.UNDERWRITER,
    Membership.Role.SALES_MANAGER,
}


def application_insurer(application):
    return application.quotation.insurer


def _notify_users(users, title, message, category="application", link=""):
    from apps.notifications.services import notify

    for user in users:
        if user:
            notify(user, title, message, category, link)


def assign_application(application, assignee, actor, reason=""):
    insurer = application_insurer(application)
    assert_can_manage_assignments(actor, insurer)
    assert_assignable(assignee, insurer)

    with transaction.atomic():
        assignment, _ = ApplicationAssignment.objects.get_or_create(
            application=application,
            defaults={"insurer": insurer, "assigned_to": assignee, "assigned_by": actor},
        )
        previous = assignment.assigned_to if assignment.is_active else None
        action = (
            ApplicationAssignmentHistory.Action.REASSIGNED
            if previous and previous != assignee
            else ApplicationAssignmentHistory.Action.ASSIGNED
        )
        assignment.insurer = insurer
        assignment.previous_assignee = previous
        assignment.assigned_to = assignee
        assignment.assigned_by = actor
        assignment.reason = reason or ""
        assignment.assigned_at = timezone.now()
        assignment.is_active = True
        assignment.save()
        ApplicationAssignmentHistory.objects.create(
            application=application,
            insurer=insurer,
            action=action,
            from_assignee=previous,
            to_assignee=assignee,
            actor=actor,
            reason=reason or "",
        )
        log_action(
            actor,
            "crm.application.assigned",
            application,
            changes={"assignee": str(assignee.id), "reason": reason or ""},
        )
        record_customer_communication(
            application,
            "application_assigned",
            "Application assigned",
            "Your application has been assigned to an insurer specialist.",
            actor=actor,
            channel=CommunicationEvent.Channel.SYSTEM,
        )
    _notify_users(
        [assignee],
        "Application assigned to you",
        f"Application {application.application_number} was assigned to you.",
        link=f"/provider/applications/{application.id}",
    )
    return assignment


def unassign_application(application, actor, reason=""):
    insurer = application_insurer(application)
    assert_can_manage_assignments(actor, insurer)
    with transaction.atomic():
        assignment = ApplicationAssignment.objects.filter(application=application).first()
        if not assignment or not assignment.is_active:
            raise ValidationError("This application is already unassigned.")
        previous = assignment.assigned_to
        assignment.previous_assignee = previous
        assignment.assigned_to = None
        assignment.assigned_by = actor
        assignment.reason = reason or ""
        assignment.assigned_at = timezone.now()
        assignment.is_active = False
        assignment.save()
        ApplicationAssignmentHistory.objects.create(
            application=application,
            insurer=insurer,
            action=ApplicationAssignmentHistory.Action.REMOVED,
            from_assignee=previous,
            to_assignee=None,
            actor=actor,
            reason=reason or "",
        )
        log_action(actor, "crm.application.unassigned", application, changes={"reason": reason or ""})
    return assignment


def deactivate_assignments_for_membership(membership):
    if membership.is_active and membership.status == Membership.Status.ACTIVE:
        return
    insurer_ids = list(
        ApplicationAssignment.objects.filter(
            assigned_to_id=membership.user_id, is_active=True
        ).values_list("insurer_id", flat=True).distinct()
    )
    if not insurer_ids:
        return
    with transaction.atomic():
        assignments = list(
            ApplicationAssignment.objects.select_for_update().filter(
                assigned_to_id=membership.user_id,
                insurer_id__in=insurer_ids,
                is_active=True,
            )
        )
        for assignment in assignments:
            previous = assignment.assigned_to
            assignment.previous_assignee = previous
            assignment.assigned_to = None
            assignment.assigned_by = None
            assignment.is_active = False
            assignment.reason = "Assignee membership is no longer active."
            assignment.assigned_at = timezone.now()
            assignment.save()
            ApplicationAssignmentHistory.objects.create(
                application=assignment.application,
                insurer=assignment.insurer,
                action=ApplicationAssignmentHistory.Action.DEACTIVATED,
                from_assignee=previous,
                to_assignee=None,
                actor=None,
                reason=assignment.reason,
            )
            log_action(
                None,
                "crm.application.assignment_deactivated",
                assignment.application,
                changes={"reason": assignment.reason},
            )


def record_status_change(application, from_status, to_status, actor, reason="", source="crm"):
    if from_status == to_status:
        return None
    insurer = application_insurer(application)
    record = ApplicationStatusHistory.objects.create(
        application=application,
        insurer=insurer,
        from_status=from_status or "",
        to_status=to_status,
        actor=actor,
        reason=reason or "",
        source=source or "crm",
    )
    log_action(
        actor,
        "crm.application.status_changed",
        application,
        changes={"from": from_status, "to": to_status, "reason": reason or ""},
    )
    event_map = {
        Application.Status.SUBMITTED: ("application_received", "Application received"),
        Application.Status.UNDER_REVIEW: ("application_under_review", "Application under review"),
        Application.Status.MORE_INFO: ("information_requested", "More information required"),
        Application.Status.APPROVED: ("application_approved", "Application approved"),
        Application.Status.REJECTED: ("application_rejected", "Application rejected"),
        Application.Status.POLICY_ISSUED: ("policy_issued", "Policy issued"),
    }
    if to_status in event_map:
        event, subject = event_map[to_status]
        record_customer_communication(
            application,
            event,
            subject,
            reason or f"Application {application.application_number} is now {to_status.replace('_', ' ')}.",
            actor=actor,
            channel=CommunicationEvent.Channel.SYSTEM,
        )
    return record


def record_customer_communication(
    application, event, subject, message="", actor=None, channel=CommunicationEvent.Channel.SYSTEM, link=""
):
    return CommunicationEvent.objects.create(
        insurer=application_insurer(application),
        customer=application.customer,
        application=application,
        actor=actor,
        event=event,
        channel=channel,
        subject=subject,
        message=message or "",
        link=link or f"/app/applications/{application.id}",
    )


def transition_application(application, target_status, actor, reason=""):
    insurer = application_insurer(application)
    if not has_org_permission(actor, insurer.organization_id, "applications", write=True):
        raise PermissionDenied("You are not authorized to change this application status.")
    if target_status not in ALLOWED_TRANSITIONS.get(application.status, set()):
        raise ValidationError(
            f"Cannot change application from {application.status} to {target_status}."
        )
    if target_status in {Application.Status.MORE_INFO, Application.Status.REJECTED} and not reason:
        raise ValidationError({"reason": "A reason is required for this status change."})
    if target_status == Application.Status.APPROVED and membership_role(actor, insurer) not in DECISION_ROLES:
        raise PermissionDenied("You are not authorized to approve applications.")
    if target_status == Application.Status.POLICY_ISSUED:
        raise ValidationError("Issue policies through the approved policy issuance workflow.")

    with transaction.atomic():
        from_status = application.status
        application.status = target_status
        if target_status in {
            Application.Status.UNDER_REVIEW,
            Application.Status.MORE_INFO,
            Application.Status.APPROVED,
            Application.Status.REJECTED,
        }:
            application.reviewed_by = actor
            application.reviewed_at = timezone.now()
        if reason:
            application.review_notes = reason
        application.save()
        record_status_change(application, from_status, target_status, actor, reason, source="crm_transition")
    return application


def escalate_application(application, actor, reason, target_user=None):
    insurer = application_insurer(application)
    assert_can_manage_assignments(actor, insurer)
    if not reason:
        raise ValidationError({"reason": "Provide escalation context."})
    if target_user is None:
        target_user = actor
    assignment = assign_application(application, target_user, actor, f"Escalated: {reason}")
    log_action(actor, "crm.application.escalated", application, changes={"reason": reason})
    return assignment


def request_document(application, name, description, due_at, actor):
    insurer = application_insurer(application)
    if not has_org_permission(actor, insurer.organization_id, "applications", write=True):
        raise PermissionDenied("You are not authorized to request documents.")
    if not name:
        raise ValidationError({"name": "Document name is required."})
    with transaction.atomic():
        document = ApplicationDocumentRequest.objects.create(
            insurer=insurer,
            application=application,
            customer=application.customer,
            requested_by=actor,
            name=name,
            description=description or "",
            due_at=due_at,
        )
        record_customer_communication(
            application,
            "document_requested",
            "Document requested",
            description or f"Please provide {name} for application {application.application_number}.",
            actor=actor,
            channel=CommunicationEvent.Channel.SYSTEM,
        )
        log_action(actor, "crm.document.requested", document, changes={"name": name})
    _notify_users(
        [application.customer],
        "Additional document requested",
        f"Please provide {name} for application {application.application_number}.",
        link=f"/app/applications/{application.id}",
    )
    return document


def update_document_request(document, status, actor, reference="", reviewer_note="", is_customer=False):
    previous = document.status
    if is_customer:
        if status != ApplicationDocumentRequest.Status.SUBMITTED:
            raise PermissionDenied("Customers can only mark requested documents as submitted.")
        if previous != ApplicationDocumentRequest.Status.REQUESTED:
            raise ValidationError("This document request is no longer awaiting submission.")
    else:
        insurer = document.insurer
        if not has_org_permission(actor, insurer.organization_id, "applications", write=True):
            raise PermissionDenied("You are not authorized to update document requests.")
        allowed = {
            ApplicationDocumentRequest.Status.SUBMITTED: {
                ApplicationDocumentRequest.Status.VERIFIED,
                ApplicationDocumentRequest.Status.REJECTED,
            },
            ApplicationDocumentRequest.Status.REJECTED: {ApplicationDocumentRequest.Status.SUBMITTED},
        }
        if status not in allowed.get(previous, set()):
            raise ValidationError(f"Cannot change document from {previous} to {status}.")
        if status == ApplicationDocumentRequest.Status.REJECTED and not reviewer_note:
            raise ValidationError({"reviewer_note": "Provide a reason for rejecting the document."})
    with transaction.atomic():
        document.status = status
        if reference:
            document.reference = reference
        if reviewer_note:
            document.reviewer_note = reviewer_note
        document.save()
        log_action(
            actor,
            "crm.document.status_changed",
            document,
            changes={"from": previous, "to": status},
        )
        record_customer_communication(
            document.application,
            "document_status_changed",
            "Document status updated",
            f"{document.name}: {document.get_status_display()}. {reviewer_note}".strip(),
            actor=actor,
            channel=CommunicationEvent.Channel.SYSTEM,
        )
    return document
