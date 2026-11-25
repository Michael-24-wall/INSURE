import uuid

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel


class RenewalCase(TimeStampedModel):
    class Status(models.TextChoices):
        NEW = "new", "New"
        CONTACTED = "contacted", "Contacted"
        IN_PROGRESS = "in_progress", "In Progress"
        QUOTE_SENT = "quote_sent", "Quote Sent"
        COMPLETED = "completed", "Completed"
        CLOSED = "closed", "Closed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    policy = models.ForeignKey("insurance.Policy", on_delete=models.CASCADE, related_name="renewal_cases")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW, db_index=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_renewal_cases",
    )
    due_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_renewal_cases",
    )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["policy"],
                condition=~models.Q(status__in=["completed", "closed"]),
                name="unique_active_renewal_case_per_policy",
            )
        ]

    def __str__(self):
        return f"{self.policy.policy_number}: {self.status}"
