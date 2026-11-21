import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.common.models import TimeStampedModel
from apps.common.utils import generate_reference
from apps.insurance.models import Insurer


def broker_document_path(instance, filename):
    safe_name = str(filename or "document").replace("/", "_").replace("\\", "_")
    return f"brokers/{instance.broker_id}/documents/{safe_name}"


def generate_broker_number():
    while True:
        candidate = generate_reference("BRK", 10)
        if not BrokerProfile.objects.filter(broker_number=candidate).exists():
            return candidate


def generate_broker_application_number():
    while True:
        candidate = generate_reference("BAPP", 10)
        if not BrokerApplication.objects.filter(application_number=candidate).exists():
            return candidate


def generate_appointment_number():
    while True:
        candidate = generate_reference("APT", 10)
        if not InsurerBrokerAppointment.objects.filter(appointment_number=candidate).exists():
            return candidate


class BrokerProfile(TimeStampedModel):
    class Type(models.TextChoices):
        INDIVIDUAL = "individual", "Individual broker"
        AGENCY = "agency", "Brokerage agency"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending verification"
        MORE_INFO = "more_info", "More information required"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"
        SUSPENDED = "suspended", "Suspended"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="broker_profile")
    organization = models.ForeignKey(
        "organizations.Organization",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="broker_profiles",
    )
    broker_number = models.CharField(max_length=30, unique=True, default=generate_broker_number, db_index=True)
    broker_type = models.CharField(max_length=20, choices=Type.choices, default=Type.INDIVIDUAL, db_index=True)
    display_name = models.CharField(max_length=255)
    registration_number = models.CharField(max_length=100, blank=True)
    license_number = models.CharField(max_length=100, blank=True)
    license_expiry_date = models.DateField(null=True, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.CharField(max_length=255, blank=True)
    country = models.CharField(max_length=100, blank=True, default="Kenya")
    county = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="verified_brokers",
    )
    verification_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["display_name"]

    def __str__(self):
        return f"{self.display_name} ({self.broker_number})"

    @property
    def license_is_expired(self):
        return bool(self.license_expiry_date and self.license_expiry_date < timezone.now().date())

    @property
    def can_operate(self):
        return bool(
            self.status == self.Status.VERIFIED
            and self.user.is_active
            and not self.license_is_expired
        )


class BrokerDocument(TimeStampedModel):
    class Type(models.TextChoices):
        LICENSE = "license", "Broker licence"
        CERTIFICATE = "certificate", "Professional certificate"
        IDENTIFICATION = "identification", "Identification document"
        TAX = "tax", "Tax document"
        OTHER = "other", "Other supporting document"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    broker = models.ForeignKey(BrokerProfile, on_delete=models.CASCADE, related_name="documents")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="uploaded_broker_documents",
    )
    document_type = models.CharField(max_length=30, choices=Type.choices, default=Type.OTHER, db_index=True)
    title = models.CharField(max_length=255)
    file = models.FileField(upload_to=broker_document_path)
    original_name = models.CharField(max_length=255, blank=True)
    content_type = models.CharField(max_length=120, blank=True)
    size = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_broker_documents",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.broker.display_name} - {self.title}"


class BrokerApplication(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        MORE_INFO = "more_info", "More information required"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    application_number = models.CharField(
        max_length=30, unique=True, default=generate_broker_application_number, db_index=True
    )
    broker = models.ForeignKey(BrokerProfile, on_delete=models.CASCADE, related_name="applications")
    insurer = models.ForeignKey(Insurer, on_delete=models.PROTECT, related_name="broker_applications")
    documents = models.ManyToManyField(BrokerDocument, blank=True, related_name="applications")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    notes = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_broker_applications",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    decision_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["broker", "insurer"],
                condition=~Q(status__in=["rejected", "withdrawn"]),
                name="unique_active_broker_application",
            )
        ]

    def __str__(self):
        return f"{self.application_number}: {self.broker.display_name} -> {self.insurer.display_name}"


class BrokerApplicationHistory(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    application = models.ForeignKey(BrokerApplication, on_delete=models.CASCADE, related_name="history")
    from_status = models.CharField(max_length=30, blank=True)
    to_status = models.CharField(max_length=30)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="broker_application_history",
    )
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.application.application_number}: {self.from_status or '-'} -> {self.to_status}"


class InsurerBrokerAppointment(TimeStampedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        EXPIRED = "expired", "Expired"
        WITHDRAWN = "withdrawn", "Withdrawn"
        RENEWED = "renewed", "Renewed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    appointment_number = models.CharField(
        max_length=30, unique=True, default=generate_appointment_number, db_index=True
    )
    broker = models.ForeignKey(BrokerProfile, on_delete=models.CASCADE, related_name="appointments")
    insurer = models.ForeignKey(Insurer, on_delete=models.PROTECT, related_name="broker_appointments")
    application = models.OneToOneField(
        BrokerApplication,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="appointment",
    )
    renewal_of = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="renewals",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    effective_from = models.DateField(default=timezone.localdate)
    expires_at = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    suspension_reason = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_broker_appointments",
    )
    activated_at = models.DateTimeField(null=True, blank=True)
    suspended_at = models.DateTimeField(null=True, blank=True)
    expired_at = models.DateTimeField(null=True, blank=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["broker", "insurer"],
                condition=Q(status="active"),
                name="unique_active_broker_appointment",
            )
        ]

    def __str__(self):
        return f"{self.appointment_number}: {self.broker.display_name} -> {self.insurer.display_name}"

    @property
    def is_expired(self):
        return bool(self.expires_at and self.expires_at < timezone.now().date())

    @property
    def can_create_referrals(self):
        return bool(
            self.status == self.Status.ACTIVE
            and not self.is_expired
            and self.broker.can_operate
        )


class InsurerBrokerAppointmentHistory(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    appointment = models.ForeignKey(
        InsurerBrokerAppointment, on_delete=models.CASCADE, related_name="history"
    )
    from_status = models.CharField(max_length=30, blank=True)
    to_status = models.CharField(max_length=30)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="broker_appointment_history",
    )
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.appointment.appointment_number}: {self.from_status or '-'} -> {self.to_status}"
