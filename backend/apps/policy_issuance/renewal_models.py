import uuid

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel


class MultilineRenewalCase(TimeStampedModel):
    class Status(models.TextChoices):
        NEW = "new", "New"
        CONTACTED = "contacted", "Contacted"
        IN_PROGRESS = "in_progress", "In Progress"
        QUOTE_SENT = "quote_sent", "Quote Sent"
        COMPLETED = "completed", "Completed"
        CLOSED = "closed", "Closed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source_policy = models.ForeignKey(
        "policy_issuance.MultilinePolicy",
        on_delete=models.CASCADE,
        related_name="multiline_renewal_cases",
    )
    renewed_policy = models.OneToOneField(
        "policy_issuance.MultilinePolicy",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="multiline_renewal_source",
    )
    renewal_workflow = models.OneToOneField(
        "application_workflows.ApplicationWorkflow",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="multiline_renewal_case",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="multiline_renewal_customer_cases",
    )
    insurer = models.ForeignKey(
        "insurance.Insurer",
        on_delete=models.PROTECT,
        related_name="multiline_renewal_cases",
    )
    category_profile = models.ForeignKey(
        "product_catalog.CategoryProfile",
        on_delete=models.PROTECT,
        related_name="multiline_renewal_cases",
    )
    category_code = models.SlugField(max_length=60, db_index=True)
    renewal_mode = models.CharField(max_length=40, db_index=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW, db_index=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_multiline_renewal_cases",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_multiline_renewal_cases",
    )
    due_date = models.DateField(null=True, blank=True)
    requested_start_date = models.DateField(null=True, blank=True)
    requested_end_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    context_snapshot = models.JSONField(default=dict, blank=True)
    source_snapshot = models.JSONField(default=dict, blank=True)
    reminder_sent_at = models.DateTimeField(null=True, blank=True)
    quote_sent_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["insurer", "status"], name="mlr_insurer_status_idx"),
            models.Index(fields=["category_code", "status"], name="mlr_category_status_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["source_policy"],
                condition=~models.Q(status__in=["completed", "closed"]),
                name="unique_active_multiline_renewal_case_per_policy",
            )
        ]

    def __str__(self):
        return f"{self.source_policy_id}: {self.status}"
