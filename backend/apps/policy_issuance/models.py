import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.common.models import TimeStampedModel
from apps.common.utils import generate_reference


def default_policy_reference():
    return generate_reference("MLP", 10)


def default_policy_number():
    return generate_reference("POL-MLINE", 8)


class MultilinePolicy(TimeStampedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        CANCELLED = "cancelled", "Cancelled"
        EXPIRED = "expired", "Expired"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference = models.CharField(max_length=40, unique=True, db_index=True, default=default_policy_reference)
    policy_number = models.CharField(max_length=40, unique=True, db_index=True, default=default_policy_number)
    workflow = models.OneToOneField(
        "application_workflows.ApplicationWorkflow",
        on_delete=models.PROTECT,
        related_name="multiline_policy",
    )
    application = models.OneToOneField(
        "dynamic_quotation.DynamicApplication",
        on_delete=models.PROTECT,
        related_name="multiline_policy",
    )
    handoff = models.OneToOneField(
        "application_workflows.ApplicationIssuanceHandoff",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="multiline_policy",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="multiline_policies",
    )
    insurer = models.ForeignKey(
        "insurance.Insurer",
        on_delete=models.PROTECT,
        related_name="multiline_policies",
    )
    product = models.ForeignKey(
        "product_catalog.InsuranceProduct",
        on_delete=models.PROTECT,
        related_name="multiline_policies",
    )
    product_version = models.ForeignKey(
        "product_catalog.ProductVersion",
        on_delete=models.PROTECT,
        related_name="multiline_policies",
    )
    category_profile = models.ForeignKey(
        "product_catalog.CategoryProfile",
        on_delete=models.PROTECT,
        related_name="multiline_policies",
    )
    category_code = models.SlugField(max_length=60, db_index=True)
    premium_calculation = models.ForeignKey(
        "dynamic_quotation.PremiumCalculation",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="multiline_policies",
    )
    payment = models.ForeignKey(
        "payments.Payment",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="multiline_policies",
    )
    start_date = models.DateField()
    end_date = models.DateField()
    premium = models.DecimalField(max_digits=18, decimal_places=2, validators=[MinValueValidator(0)])
    currency = models.CharField(max_length=8)
    sum_insured = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    issued_at = models.DateTimeField(db_index=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="issued_multiline_policies",
    )
    provider_reference = models.CharField(max_length=120, blank=True, db_index=True)
    certificate = models.FileField(upload_to="policies/multiline/certificates/", blank=True)
    product_snapshot = models.JSONField(default=dict, blank=True)
    schedule_snapshot = models.JSONField(default=dict, blank=True)
    conditions_snapshot = models.JSONField(default=list, blank=True)
    premium_snapshot = models.JSONField(default=dict, blank=True)
    issuance_snapshot = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-issued_at"]
        indexes = [
            models.Index(fields=["status", "issued_at"], name="mlp_status_issued_idx"),
            models.Index(fields=["insurer", "category_code"], name="mlp_insurer_category_idx"),
        ]

    def __str__(self):
        return self.policy_number
