import secrets
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.broker_network.models import BrokerProfile, InsurerBrokerAppointment
from apps.common.models import TimeStampedModel
from apps.common.utils import generate_reference
from apps.insurance.models import Insurer


REFERRAL_CONSENT_VERSION = "broker-attribution-v1"
REFERRAL_CONSENT_TEXT = (
    "I agree that AutoInsure Connect may record the broker who referred me and share my name, "
    "contact details, insurer selection, and quotation/application status with that broker and "
    "the selected insurer for this insurance enquiry."
)


def generate_referral_code():
    while True:
        candidate = f"REF-{secrets.token_hex(12).upper()}"
        if not BrokerReferralCode.objects.filter(code=candidate).exists():
            return candidate


def generate_referral_reference():
    while True:
        candidate = generate_reference("CR", 10)
        if not CustomerReferral.objects.filter(reference=candidate).exists():
            return candidate


def generate_attribution_reference():
    while True:
        candidate = generate_reference("ATTR", 10)
        if not CustomerAttribution.objects.filter(reference=candidate).exists():
            return candidate


def generate_change_request_reference():
    while True:
        candidate = generate_reference("ACR", 10)
        if not AttributionChangeRequest.objects.filter(reference=candidate).exists():
            return candidate


class BrokerReferralCode(TimeStampedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        DISABLED = "disabled", "Disabled"
        EXPIRED = "expired", "Expired"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference = models.CharField(max_length=30, unique=True, default=generate_referral_reference, db_index=True)
    broker = models.ForeignKey(BrokerProfile, on_delete=models.CASCADE, related_name="referral_codes")
    insurer = models.ForeignKey(Insurer, on_delete=models.PROTECT, related_name="broker_referral_codes")
    code = models.CharField(max_length=60, unique=True, default=generate_referral_code, db_index=True)
    label = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_broker_referral_codes",
    )
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["broker", "insurer"],
                condition=Q(status="active"),
                name="unique_active_broker_referral_code",
            )
        ]

    def __str__(self):
        return f"{self.code}: {self.broker.display_name} -> {self.insurer.display_name}"

    @property
    def is_expired(self):
        return bool(self.expires_at and self.expires_at <= timezone.now())

    @property
    def is_usable(self):
        return self.status == self.Status.ACTIVE and not self.is_expired


class CustomerReferral(TimeStampedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        PENDING_REVIEW = "pending_review", "Pending review"
        SUPERSEDED = "superseded", "Superseded"
        REVOKED = "revoked", "Revoked"
        EXPIRED = "expired", "Expired"
        REJECTED = "rejected", "Rejected"

    class Source(models.TextChoices):
        REFERRAL_CODE = "referral_code", "Referral code"
        BROKER_SELECTION = "broker_selection", "Broker selection"
        CHANGE_REQUEST = "change_request", "Attribution change request"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference = models.CharField(max_length=30, unique=True, default=generate_referral_reference, db_index=True)
    code = models.ForeignKey(
        BrokerReferralCode,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="referrals",
    )
    code_value = models.CharField(max_length=60, blank=True)
    broker = models.ForeignKey(BrokerProfile, on_delete=models.PROTECT, related_name="customer_referrals")
    insurer = models.ForeignKey(Insurer, on_delete=models.PROTECT, related_name="customer_referrals")
    appointment = models.ForeignKey(
        InsurerBrokerAppointment,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="customer_referrals",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="customer_referrals",
    )
    source = models.CharField(max_length=30, choices=Source.choices, default=Source.REFERRAL_CODE, db_index=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    consent_granted = models.BooleanField(default=False)
    consent_method = models.CharField(max_length=50, blank=True)
    consent_text = models.TextField(blank=True)
    consent_reference = models.CharField(max_length=120, blank=True)
    consent_at = models.DateTimeField(null=True, blank=True)
    attributed_at = models.DateTimeField(default=timezone.now)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "broker", "insurer"],
                condition=Q(status="active"),
                name="unique_active_customer_referral",
            )
        ]

    def __str__(self):
        return f"{self.reference}: {self.customer.email} -> {self.broker.display_name}"


class CustomerAttribution(TimeStampedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SUPERSEDED = "superseded", "Superseded"
        REVOKED = "revoked", "Revoked"
        CHANGE_PENDING = "change_pending", "Change pending"

    class Source(models.TextChoices):
        REFERRAL_CODE = "referral_code", "Referral code"
        BROKER_SELECTION = "broker_selection", "Broker selection"
        CHANGE_REQUEST = "change_request", "Approved change request"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference = models.CharField(max_length=30, unique=True, default=generate_attribution_reference, db_index=True)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="broker_attributions",
    )
    broker = models.ForeignKey(BrokerProfile, on_delete=models.PROTECT, related_name="customer_attributions")
    insurer = models.ForeignKey(Insurer, on_delete=models.PROTECT, related_name="customer_attributions")
    referral = models.OneToOneField(
        CustomerReferral,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="attribution",
    )
    source = models.CharField(max_length=30, choices=Source.choices, default=Source.REFERRAL_CODE, db_index=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    consent_granted = models.BooleanField(default=False)
    consent_method = models.CharField(max_length=50, blank=True)
    consent_text = models.TextField(blank=True)
    consent_version = models.CharField(max_length=60, default=REFERRAL_CONSENT_VERSION)
    consent_at = models.DateTimeField(null=True, blank=True)
    attributed_at = models.DateTimeField(default=timezone.now)
    attributed_by_process = models.CharField(max_length=80, default="public_customer_registration")
    reason = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_customer_attributions",
    )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "insurer"],
                condition=Q(status="active"),
                name="unique_active_customer_attribution",
            )
        ]

    def __str__(self):
        return f"{self.reference}: {self.customer.email} -> {self.broker.display_name}"

    @property
    def is_active(self):
        return self.status == self.Status.ACTIVE


class AttributionHistory(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    attribution = models.ForeignKey(CustomerAttribution, on_delete=models.CASCADE, related_name="history")
    from_status = models.CharField(max_length=30, blank=True)
    to_status = models.CharField(max_length=30)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="customer_attribution_history",
    )
    reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.attribution.reference}: {self.from_status or '-'} -> {self.to_status}"


class AttributionChangeRequest(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"

    class Action(models.TextChoices):
        REVOKE = "revoke", "Remove broker attribution"
        REPLACE = "replace", "Replace broker attribution"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference = models.CharField(max_length=30, unique=True, default=generate_change_request_reference, db_index=True)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="attribution_change_requests",
    )
    attribution = models.ForeignKey(CustomerAttribution, on_delete=models.PROTECT, related_name="change_requests")
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="requested_attribution_changes",
    )
    action = models.CharField(max_length=20, choices=Action.choices)
    new_referral = models.ForeignKey(
        CustomerReferral,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="change_requests",
    )
    reason = models.TextField(blank=True)
    customer_confirmed = models.BooleanField(default=False)
    customer_confirmed_at = models.DateTimeField(null=True, blank=True)
    customer_confirmation_method = models.CharField(max_length=60, default="authenticated_dashboard")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_attribution_change_requests",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.reference}: {self.customer.email} ({self.action})"


class WorkflowAttribution(TimeStampedModel):
    class Source(models.TextChoices):
        DIRECT = "direct", "Direct customer"
        BROKER_REFERRAL = "broker_referral", "Broker referred"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="workflow_attributions",
    )
    insurer = models.ForeignKey(
        Insurer,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="workflow_attributions",
    )
    quotation_request = models.OneToOneField(
        "insurance.QuotationRequest",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="attribution_record",
    )
    application = models.OneToOneField(
        "insurance.Application",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="attribution_record",
    )
    referral = models.ForeignKey(
        CustomerReferral,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="workflow_attributions",
    )
    attribution = models.ForeignKey(
        CustomerAttribution,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="workflow_attributions",
    )
    broker = models.ForeignKey(
        BrokerProfile,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="workflow_attributions",
    )
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.DIRECT, db_index=True)
    referral_source = models.CharField(max_length=40, default="direct")
    attributed_at = models.DateTimeField(default=timezone.now)
    consent_reference = models.CharField(max_length=120, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quotation_request__isnull=False) | Q(application__isnull=False),
                name="workflow_attribution_requires_workflow_object",
            )
        ]

    def __str__(self):
        target = self.quotation_request_id or self.application_id
        return f"{self.source}: {target}"


class ReferralValidationAttempt(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code_fingerprint = models.CharField(max_length=64, db_index=True)
    reason = models.CharField(max_length=60, db_index=True)
    endpoint = models.CharField(max_length=80, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.reason}: {self.code_fingerprint[:12]}"
