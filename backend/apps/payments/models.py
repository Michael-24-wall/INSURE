import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.common.models import TimeStampedModel
from apps.common.utils import generate_reference


def default_payment_reference():
    return generate_reference("PAY", 10)


class InsurerPaymentSetting(TimeStampedModel):
    class Method(models.TextChoices):
        MPESA = "mpesa", "M-Pesa"
        CARD = "card", "Card"
        BANK = "bank", "Bank Transfer"

    class Status(models.TextChoices):
        UNVERIFIED = "unverified", "Unverified"
        VERIFIED = "verified", "Verified"
        SUSPENDED = "suspended", "Suspended"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    insurer = models.ForeignKey(
        "insurance.Insurer", on_delete=models.CASCADE, related_name="payment_settings"
    )
    method = models.CharField(max_length=20, choices=Method.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.UNVERIFIED, db_index=True)
    enabled = models.BooleanField(default=True)
    currency = models.CharField(max_length=3, default="KES")
    paybill = models.CharField(max_length=60, blank=True)
    bank = models.CharField(max_length=120, blank=True)
    account = models.CharField(max_length=120, blank=True)
    checkout_url = models.CharField(max_length=255, blank=True)
    instructions = models.TextField(blank=True)
    secret_reference = models.CharField(max_length=120, blank=True)
    callback_url_hint = models.CharField(max_length=255, blank=True)
    allowlist_documented = models.BooleanField(default=False)
    callback_auth_reference = models.CharField(max_length=255, blank=True)
    callback_ip_allowlist = models.JSONField(default=list, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="verified_insurer_payment_settings",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_insurer_payment_settings",
    )

    class Meta:
        ordering = ["insurer__display_name", "method"]
        constraints = [
            models.UniqueConstraint(fields=["insurer", "method"], name="uniq_insurer_payment_method"),
        ]

    def __str__(self):
        return f"{self.insurer_id}:{self.method}"


class Payment(TimeStampedModel):
    class Purpose(models.TextChoices):
        PREMIUM = "premium", "Insurance Premium"
        CLAIM_EXCESS = "claim_excess", "Claim Excess"
        INSPECTION_FEE = "inspection_fee", "Inspection Fee"
        OTHER = "other", "Other"

    class Method(models.TextChoices):
        MPESA = "mpesa", "M-Pesa"
        CARD = "card", "Card"
        BANK = "bank", "Bank Transfer"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        SUCCEEDED = "succeeded", "Succeeded"
        SETTLED = "settled", "Settled"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        REFUNDED = "refunded", "Refunded"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference = models.CharField(max_length=40, unique=True, db_index=True, default=default_payment_reference)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="payments")
    insurer = models.ForeignKey(
        "insurance.Insurer", null=True, blank=True, on_delete=models.SET_NULL, related_name="direct_payments"
    )
    payment_setting = models.ForeignKey(
        InsurerPaymentSetting, null=True, blank=True, on_delete=models.SET_NULL, related_name="payments"
    )
    purpose = models.CharField(max_length=30, choices=Purpose.choices, default=Purpose.PREMIUM, db_index=True)
    application = models.ForeignKey(
        "insurance.Application", null=True, blank=True, on_delete=models.SET_NULL, related_name="payments"
    )
    dynamic_application = models.ForeignKey(
        "dynamic_quotation.DynamicApplication",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="payments",
    )
    product = models.ForeignKey(
        "product_catalog.InsuranceProduct",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="catalog_payments",
    )
    legacy_product = models.ForeignKey(
        "insurance.Product",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="legacy_payments",
    )
    policy = models.ForeignKey(
        "insurance.Policy", null=True, blank=True, on_delete=models.SET_NULL, related_name="payments"
    )
    claim = models.ForeignKey("claims.Claim", null=True, blank=True, on_delete=models.SET_NULL, related_name="payments")
    inspection = models.ForeignKey(
        "inspections.Inspection", null=True, blank=True, on_delete=models.SET_NULL, related_name="payments"
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default="KES")
    method = models.CharField(max_length=20, choices=Method.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    provider = models.CharField(max_length=40, blank=True)
    provider_reference = models.CharField(max_length=120, blank=True, db_index=True)
    checkout_request_id = models.CharField(max_length=120, blank=True, db_index=True)
    merchant_reference = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    idempotency_key = models.CharField(max_length=120, unique=True, null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="verified_payments"
    )
    settled_at = models.DateTimeField(null=True, blank=True)
    receipt_number = models.CharField(max_length=40, blank=True, db_index=True)
    destination_snapshot = models.JSONField(default=dict, blank=True)
    provider_evidence = models.JSONField(default=dict, blank=True)
    confirmation_source = models.CharField(max_length=40, blank=True, db_index=True)
    reconciliation_reference = models.CharField(max_length=120, blank=True)
    reconciliation_source = models.CharField(max_length=60, blank=True)
    reconciled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"], name="payments_status_time_idx"),
            models.Index(fields=["verified_at", "status"], name="payments_verified_status_idx"),
            models.Index(fields=["method", "status"], name="payments_method_status_idx"),
        ]

    def __str__(self):
        return self.reference

    @property
    def is_final(self):
        return self.status in {self.Status.SUCCEEDED, self.Status.FAILED, self.Status.CANCELLED, self.Status.REFUNDED}


class Transaction(models.Model):
    class Type(models.TextChoices):
        CHARGE = "charge", "Charge"
        REFUND = "refund", "Refund"
        ADJUSTMENT = "adjustment", "Adjustment"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name="transactions")
    type = models.CharField(max_length=20, choices=Type.choices, default=Type.CHARGE)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SUCCEEDED)
    reference = models.CharField(max_length=120, blank=True, db_index=True)
    raw_response = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.type} {self.amount} - {self.payment.reference}"


class Refund(TimeStampedModel):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"
        REJECTED = "rejected", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refunds")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED)
    reference = models.CharField(max_length=120, blank=True)
    idempotency_key = models.CharField(max_length=120, unique=True, null=True, blank=True)
    processed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "completed_at"], name="refunds_status_completed_idx"),
        ]

    def __str__(self):
        return f"Refund {self.amount} for {self.payment.reference}"


class Commission(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        PAYABLE = "payable", "Payable"
        PAID = "paid", "Paid"
        REVERSED = "reversed", "Reversed"
        DISPUTED = "disputed", "Disputed"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    policy = models.ForeignKey("insurance.Policy", on_delete=models.CASCADE, related_name="commissions")
    agent = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="commissions")
    organization = models.ForeignKey(
        "organizations.Organization", null=True, blank=True, on_delete=models.SET_NULL, related_name="commissions"
    )
    dealership = models.ForeignKey(
        "organizations.Organization", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dealer_commissions",
    )
    rate = models.DecimalField(max_digits=5, decimal_places=2, default=10)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"], name="commissions_status_time_idx"),
        ]

    def __str__(self):
        return f"Commission {self.amount} for {self.policy.policy_number}"
