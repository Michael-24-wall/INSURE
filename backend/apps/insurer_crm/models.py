import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.common.models import TimeStampedModel
from apps.insurance.models import Application, Insurer


class ApplicationAssignment(TimeStampedModel):
    application = models.OneToOneField(
        Application, on_delete=models.CASCADE, related_name="crm_assignment"
    )
    insurer = models.ForeignKey(
        Insurer, on_delete=models.CASCADE, related_name="application_assignments"
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="crm_assigned_applications",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="crm_assigned_by_applications",
    )
    previous_assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="crm_previously_assigned_applications",
    )
    reason = models.TextField(blank=True)
    assigned_at = models.DateTimeField(default=timezone.now, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["-assigned_at"]
        indexes = [
            models.Index(fields=["insurer", "is_active", "assigned_at"], name="crm_assign_insurer_active_idx"),
            models.Index(fields=["assigned_to", "assigned_at"], name="crm_assign_user_time_idx"),
        ]

    def __str__(self):
        return f"{self.application.application_number}: {self.assigned_to_id or 'unassigned'}"


class ApplicationAssignmentHistory(TimeStampedModel):
    class Action(models.TextChoices):
        ASSIGNED = "assigned", "Assigned"
        REASSIGNED = "reassigned", "Reassigned"
        REMOVED = "removed", "Assignment removed"
        DEACTIVATED = "deactivated", "Assignee no longer eligible"

    application = models.ForeignKey(
        Application, on_delete=models.CASCADE, related_name="assignment_history"
    )
    insurer = models.ForeignKey(
        Insurer, on_delete=models.CASCADE, related_name="assignment_history"
    )
    action = models.CharField(max_length=20, choices=Action.choices, db_index=True)
    from_assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="crm_assignment_history_from",
    )
    to_assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="crm_assignment_history_to",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="crm_assignment_actions",
    )
    reason = models.TextField(blank=True)
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-occurred_at"]

    def __str__(self):
        return f"{self.application.application_number}: {self.action}"


class ApplicationStatusHistory(TimeStampedModel):
    application = models.ForeignKey(
        Application, on_delete=models.CASCADE, related_name="crm_status_history"
    )
    insurer = models.ForeignKey(
        Insurer, on_delete=models.CASCADE, related_name="application_status_history"
    )
    from_status = models.CharField(max_length=30, blank=True)
    to_status = models.CharField(max_length=30, db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="crm_application_status_actions",
    )
    reason = models.TextField(blank=True)
    source = models.CharField(max_length=60, blank=True)
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-occurred_at"]
        indexes = [
            models.Index(fields=["insurer", "occurred_at"], name="crm_status_insurer_time_idx"),
            models.Index(fields=["actor", "occurred_at"], name="crm_status_actor_time_idx"),
            models.Index(fields=["application", "to_status", "occurred_at"], name="crm_status_app_status_time_idx"),
        ]

    def __str__(self):
        return f"{self.application.application_number}: {self.from_status or '-'} -> {self.to_status}"


class CustomerNote(TimeStampedModel):
    class Visibility(models.TextChoices):
        INTERNAL = "internal", "Insurer team"
        MANAGER = "manager", "Managers only"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    insurer = models.ForeignKey(
        Insurer, on_delete=models.CASCADE, related_name="customer_notes"
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="insurer_customer_notes"
    )
    application = models.ForeignKey(
        Application,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="customer_notes",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="authored_insurer_customer_notes",
    )
    visibility = models.CharField(
        max_length=20, choices=Visibility.choices, default=Visibility.INTERNAL, db_index=True
    )
    note = models.TextField()

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.customer.email}: {self.visibility}"


class CommunicationEvent(TimeStampedModel):
    class Channel(models.TextChoices):
        IN_APP = "in_app", "In-app notification"
        EMAIL = "email", "Email"
        SYSTEM = "system", "System record"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    insurer = models.ForeignKey(
        Insurer, on_delete=models.CASCADE, related_name="communication_events"
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="insurer_communication_events"
    )
    application = models.ForeignKey(
        Application,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="communication_events",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="authored_insurer_communication_events",
    )
    event = models.CharField(max_length=60, db_index=True)
    channel = models.CharField(
        max_length=20, choices=Channel.choices, default=Channel.SYSTEM, db_index=True
    )
    subject = models.CharField(max_length=180)
    message = models.TextField(blank=True)
    link = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.customer.email}: {self.event}"


class ApplicationDocumentRequest(TimeStampedModel):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        SUBMITTED = "submitted", "Submitted"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    insurer = models.ForeignKey(
        Insurer, on_delete=models.CASCADE, related_name="application_document_requests"
    )
    application = models.ForeignKey(
        Application, on_delete=models.CASCADE, related_name="document_requests"
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="application_document_requests",
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="requested_application_documents",
    )
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    reference = models.CharField(max_length=255, blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.REQUESTED, db_index=True
    )
    reviewer_note = models.TextField(blank=True)
    due_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["insurer", "status"], name="crm_doc_insurer_status_idx"),
            models.Index(fields=["application", "status"], name="crm_doc_app_status_idx"),
            models.Index(fields=["due_at", "status"], name="crm_doc_due_status_idx"),
        ]

    def __str__(self):
        return f"{self.application.application_number}: {self.name}"
