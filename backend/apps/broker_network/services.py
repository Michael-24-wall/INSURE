from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.audit.services import log_action
from apps.notifications.services import notify, notify_many
from apps.organizations.models import Membership
from apps.organizations.permissions import INSURER_PERMISSIONS

from .models import (
    BrokerApplication,
    BrokerApplicationHistory,
    BrokerDocument,
    InsurerBrokerAppointment,
    InsurerBrokerAppointmentHistory,
)


def _notify_insurer(insurer, title, message, link="/provider/brokers"):
    roles = INSURER_PERMISSIONS.get("brokers", set())
    user_ids = Membership.objects.filter(
        organization_id=insurer.organization_id,
        is_active=True,
        status=Membership.Status.ACTIVE,
        role__in=roles,
    ).values_list("user_id", flat=True)
    notify_many(User.objects.filter(id__in=user_ids), title, message, "broker", link)


def _application_history(application, actor, from_status, notes=""):
    BrokerApplicationHistory.objects.create(
        application=application,
        from_status=from_status,
        to_status=application.status,
        changed_by=actor,
        notes=notes,
    )


def _appointment_history(appointment, actor, from_status, notes=""):
    InsurerBrokerAppointmentHistory.objects.create(
        appointment=appointment,
        from_status=from_status,
        to_status=appointment.status,
        changed_by=actor,
        notes=notes,
    )


def assert_broker_can_operate(broker):
    if not broker.can_operate:
        raise ValidationError("Broker verification must be complete and the licence must be valid.")


def assert_broker_can_refer(broker):
    assert_broker_can_operate(broker)
    if not InsurerBrokerAppointment.objects.filter(
        broker=broker, status=InsurerBrokerAppointment.Status.ACTIVE
    ).exists():
        raise PermissionDenied("An active insurer appointment is required to create referrals.")
    eligible = [
        appointment
        for appointment in InsurerBrokerAppointment.objects.filter(
            broker=broker, status=InsurerBrokerAppointment.Status.ACTIVE
        )
        if appointment.can_create_referrals
    ]
    if not eligible:
        raise PermissionDenied("Suspended or expired appointments cannot be used to create referrals.")


@transaction.atomic
def verify_broker(broker, actor, verified, notes=""):
    from_status = broker.status
    if verified:
        broker.status = broker.Status.VERIFIED
        broker.verified_at = timezone.now()
        broker.verified_by = actor
    else:
        broker.status = broker.Status.REJECTED
        broker.verified_at = None
        broker.verified_by = actor
    broker.verification_notes = notes
    broker.save(
        update_fields=["status", "verified_at", "verified_by", "verification_notes", "updated_at"]
    )
    log_action(
        actor,
        "BROKER_PROFILE_VERIFIED" if verified else "BROKER_PROFILE_REJECTED",
        entity=broker,
        changes={"from": from_status, "to": broker.status, "notes": notes},
    )
    notify(
        broker.user,
        "Broker verification updated",
        f"Your broker verification status is now {broker.get_status_display()}.",
        "broker",
        "/broker",
    )
    return broker


@transaction.atomic
def review_document(document, actor, verified, notes=""):
    from_status = document.status
    document.status = (
        BrokerDocument.Status.VERIFIED if verified else BrokerDocument.Status.REJECTED
    )
    document.reviewed_by = actor
    document.reviewed_at = timezone.now()
    document.review_notes = notes
    document.save(
        update_fields=["status", "reviewed_by", "reviewed_at", "review_notes", "updated_at"]
    )
    log_action(
        actor,
        "BROKER_DOCUMENT_VERIFIED" if verified else "BROKER_DOCUMENT_REJECTED",
        entity=document,
        changes={"from": from_status, "to": document.status, "notes": notes},
    )
    notify(
        document.broker.user,
        "Broker document reviewed",
        f"{document.title} is now {document.get_status_display()}.",
        "broker",
        "/broker/documents",
    )
    return document


@transaction.atomic
def submit_application(application, actor, notes=""):
    if application.broker.user_id != actor.id:
        raise PermissionDenied("Only the owning broker can submit this application.")
    if application.status not in {
        BrokerApplication.Status.DRAFT,
        BrokerApplication.Status.MORE_INFO,
    }:
        raise ValidationError("Only draft or information-requested applications can be submitted.")
    assert_broker_can_operate(application.broker)
    from_status = application.status
    application.status = BrokerApplication.Status.SUBMITTED
    application.submitted_at = timezone.now()
    application.notes = notes or application.notes
    application.reviewed_by = None
    application.reviewed_at = None
    application.decision_notes = ""
    application.save(
        update_fields=[
            "status",
            "submitted_at",
            "notes",
            "reviewed_by",
            "reviewed_at",
            "decision_notes",
            "updated_at",
        ]
    )
    _application_history(application, actor, from_status, notes)
    log_action(actor, "BROKER_APPLICATION_SUBMITTED", entity=application, changes={"from": from_status})
    _notify_insurer(
        application.insurer,
        "New broker application",
        f"{application.broker.display_name} applied to {application.insurer.display_name}.",
        f"/provider/brokers?application={application.id}",
    )
    notify(
        actor,
        "Broker application submitted",
        f"Your application to {application.insurer.display_name} has been submitted.",
        "broker",
        "/broker/applications",
    )
    return application


@transaction.atomic
def request_application_info(application, actor, notes):
    if application.status not in {
        BrokerApplication.Status.SUBMITTED,
        BrokerApplication.Status.MORE_INFO,
    }:
        raise ValidationError("Information can only be requested for an open application.")
    from_status = application.status
    application.status = BrokerApplication.Status.MORE_INFO
    application.reviewed_by = actor
    application.reviewed_at = timezone.now()
    application.decision_notes = notes
    application.save(update_fields=["status", "reviewed_by", "reviewed_at", "decision_notes", "updated_at"])
    _application_history(application, actor, from_status, notes)
    log_action(actor, "BROKER_APPLICATION_INFO_REQUESTED", entity=application, changes={"notes": notes})
    notify(
        application.broker.user,
        "Broker application needs information",
        f"{application.insurer.display_name} requested more information: {notes}",
        "broker",
        "/broker/applications",
    )
    return application


@transaction.atomic
def reject_application(application, actor, notes):
    if application.status not in {
        BrokerApplication.Status.SUBMITTED,
        BrokerApplication.Status.MORE_INFO,
    }:
        raise ValidationError("Only open applications can be rejected.")
    from_status = application.status
    application.status = BrokerApplication.Status.REJECTED
    application.reviewed_by = actor
    application.reviewed_at = timezone.now()
    application.decision_notes = notes
    application.save(update_fields=["status", "reviewed_by", "reviewed_at", "decision_notes", "updated_at"])
    _application_history(application, actor, from_status, notes)
    log_action(actor, "BROKER_APPLICATION_REJECTED", entity=application, changes={"notes": notes})
    notify(
        application.broker.user,
        "Broker application rejected",
        f"{application.insurer.display_name} rejected your application: {notes}",
        "broker",
        "/broker/applications",
    )
    return application


@transaction.atomic
def withdraw_application(application, actor, notes=""):
    if application.broker.user_id != actor.id:
        raise PermissionDenied("Only the owning broker can withdraw this application.")
    if application.status in {
        BrokerApplication.Status.APPROVED,
        BrokerApplication.Status.REJECTED,
        BrokerApplication.Status.WITHDRAWN,
    }:
        raise ValidationError("This application can no longer be withdrawn.")
    from_status = application.status
    application.status = BrokerApplication.Status.WITHDRAWN
    application.decision_notes = notes or application.decision_notes
    application.save(update_fields=["status", "decision_notes", "updated_at"])
    _application_history(application, actor, from_status, notes)
    log_action(actor, "BROKER_APPLICATION_WITHDRAWN", entity=application, changes={"from": from_status})
    _notify_insurer(
        application.insurer,
        "Broker application withdrawn",
        f"{application.broker.display_name} withdrew the application to {application.insurer.display_name}.",
    )
    return application


@transaction.atomic
def approve_application(application, actor, notes="", expires_at=None):
    if application.status not in {
        BrokerApplication.Status.SUBMITTED,
        BrokerApplication.Status.MORE_INFO,
    }:
        raise ValidationError("Only open applications can be approved.")
    assert_broker_can_operate(application.broker)
    if InsurerBrokerAppointment.objects.filter(
        broker=application.broker, insurer=application.insurer, status=InsurerBrokerAppointment.Status.ACTIVE
    ).exists():
        raise ValidationError("An active appointment already exists for this broker and insurer.")
    if hasattr(application, "appointment"):
        raise ValidationError("This application already produced an appointment.")
    from_status = application.status
    now = timezone.now()
    appointment = InsurerBrokerAppointment.objects.create(
        broker=application.broker,
        insurer=application.insurer,
        application=application,
        status=InsurerBrokerAppointment.Status.ACTIVE,
        effective_from=now.date(),
        expires_at=expires_at,
        notes=notes,
        created_by=actor,
        activated_at=now,
    )
    application.status = BrokerApplication.Status.APPROVED
    application.reviewed_by = actor
    application.reviewed_at = now
    application.decision_notes = notes
    application.save(update_fields=["status", "reviewed_by", "reviewed_at", "decision_notes", "updated_at"])
    _application_history(application, actor, from_status, notes)
    _appointment_history(appointment, actor, "", "Created from approved application")
    log_action(actor, "BROKER_APPLICATION_APPROVED", entity=application, changes={"notes": notes})
    log_action(actor, "BROKER_APPOINTMENT_CREATED", entity=appointment)
    notify(
        application.broker.user,
        "Broker appointment approved",
        f"You are now appointed by {application.insurer.display_name}. Appointment {appointment.appointment_number}.",
        "broker",
        "/broker/appointments",
    )
    return appointment


@transaction.atomic
def suspend_appointment(appointment, actor, reason):
    if appointment.status != InsurerBrokerAppointment.Status.ACTIVE:
        raise ValidationError("Only active appointments can be suspended.")
    from_status = appointment.status
    appointment.status = InsurerBrokerAppointment.Status.SUSPENDED
    appointment.suspension_reason = reason
    appointment.suspended_at = timezone.now()
    appointment.save(update_fields=["status", "suspension_reason", "suspended_at", "updated_at"])
    _appointment_history(appointment, actor, from_status, reason)
    log_action(actor, "BROKER_APPOINTMENT_SUSPENDED", entity=appointment, changes={"reason": reason})
    notify(
        appointment.broker.user,
        "Broker appointment suspended",
        f"{appointment.insurer.display_name} suspended appointment {appointment.appointment_number}.",
        "broker",
        "/broker/appointments",
    )
    return appointment


@transaction.atomic
def expire_appointment(appointment, actor=None, notes="Expired"):
    if appointment.status not in {
        InsurerBrokerAppointment.Status.ACTIVE,
        InsurerBrokerAppointment.Status.SUSPENDED,
    }:
        return appointment
    from_status = appointment.status
    appointment.status = InsurerBrokerAppointment.Status.EXPIRED
    appointment.expired_at = timezone.now()
    appointment.save(update_fields=["status", "expired_at", "updated_at"])
    _appointment_history(appointment, actor, from_status, notes)
    log_action(actor, "BROKER_APPOINTMENT_EXPIRED", entity=appointment, changes={"notes": notes})
    notify(
        appointment.broker.user,
        "Broker appointment expired",
        f"Appointment {appointment.appointment_number} with {appointment.insurer.display_name} has expired.",
        "broker",
        "/broker/appointments",
    )
    return appointment


@transaction.atomic
def withdraw_appointment(appointment, actor, notes=""):
    if appointment.status in {
        InsurerBrokerAppointment.Status.WITHDRAWN,
        InsurerBrokerAppointment.Status.RENEWED,
    }:
        raise ValidationError("This appointment can no longer be withdrawn.")
    from_status = appointment.status
    appointment.status = InsurerBrokerAppointment.Status.WITHDRAWN
    appointment.withdrawn_at = timezone.now()
    appointment.notes = notes or appointment.notes
    appointment.save(update_fields=["status", "withdrawn_at", "notes", "updated_at"])
    _appointment_history(appointment, actor, from_status, notes)
    log_action(actor, "BROKER_APPOINTMENT_WITHDRAWN", entity=appointment, changes={"notes": notes})
    other_party = appointment.broker.user if actor.id != appointment.broker.user_id else None
    if other_party:
        notify(
            other_party,
            "Broker appointment withdrawn",
            f"Appointment {appointment.appointment_number} with {appointment.insurer.display_name} was withdrawn.",
            "broker",
            "/broker/appointments",
        )
    return appointment


@transaction.atomic
def renew_appointment(appointment, actor, expires_at, notes=""):
    if appointment.status != InsurerBrokerAppointment.Status.EXPIRED:
        raise ValidationError("Only expired appointments can be renewed.")
    if InsurerBrokerAppointment.objects.filter(
        broker=appointment.broker, insurer=appointment.insurer, status=InsurerBrokerAppointment.Status.ACTIVE
    ).exists():
        raise ValidationError("An active appointment already exists for this broker and insurer.")
    assert_broker_can_operate(appointment.broker)
    now = timezone.now()
    renewal = InsurerBrokerAppointment.objects.create(
        broker=appointment.broker,
        insurer=appointment.insurer,
        application=None,
        renewal_of=appointment,
        status=InsurerBrokerAppointment.Status.ACTIVE,
        effective_from=now.date(),
        expires_at=expires_at,
        notes=notes,
        created_by=actor,
        activated_at=now,
    )
    from_status = appointment.status
    appointment.status = InsurerBrokerAppointment.Status.RENEWED
    appointment.save(update_fields=["status", "updated_at"])
    _appointment_history(appointment, actor, from_status, f"Renewed by {renewal.appointment_number}")
    _appointment_history(renewal, actor, "", f"Renewal of {appointment.appointment_number}")
    log_action(actor, "BROKER_APPOINTMENT_RENEWED", entity=renewal, changes={"from": appointment.appointment_number})
    notify(
        appointment.broker.user,
        "Broker appointment renewed",
        f"Appointment {renewal.appointment_number} with {appointment.insurer.display_name} is active.",
        "broker",
        "/broker/appointments",
    )
    return renewal


def expire_due_appointments():
    due = InsurerBrokerAppointment.objects.filter(
        status__in=[
            InsurerBrokerAppointment.Status.ACTIVE,
            InsurerBrokerAppointment.Status.SUSPENDED,
        ],
        expires_at__lt=timezone.now().date(),
    )
    for appointment in due:
        expire_appointment(appointment, None, "Expired automatically")
