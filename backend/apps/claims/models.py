import uuid

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel


class Claim(TimeStampedModel):
    class SubjectKind(models.TextChoices):
        MOTOR = "motor", "Motor"
        MULTILINE = "multiline", "Multiline"

    class Type(models.TextChoices):
        INCIDENT = "incident", "Incident"
        LOSS = "loss", "Loss"
        DAMAGE = "damage", "Damage"
        ILLNESS = "illness", "Illness"
        HOSPITALIZATION = "hospitalization", "Hospitalization"
        TREATMENT = "treatment", "Treatment"
        LIABILITY = "liability", "Liability"
        ACCIDENT = "accident", "Accident"
        THEFT = "theft", "Theft"
        FIRE = "fire", "Fire"
        THIRD_PARTY = "third_party", "Third Party Liability"
        WINDSHIELD = "windshield", "Windshield"
        OTHER = "other", "Other"
        DEATH = "death", "Death"
        COVERED_EVENT = "covered_event", "Covered Event"
        CRITICAL_ILLNESS = "critical_illness", "Critical Illness"
        PROPERTY_DAMAGE = "property_damage", "Property Damage"
        BUSINESS_INTERRUPTION = "business_interruption", "Business Interruption"
        FLOOD = "flood", "Flood"
        STORM = "storm", "Storm"
        MEDICAL = "medical", "Medical"
        BAGGAGE = "baggage", "Baggage"
        CANCELLATION = "cancellation", "Cancellation"
        DELAY = "delay", "Delay"
        PERSONAL_LIABILITY = "personal_liability", "Personal Liability"
        CARGO_LOSS = "cargo_loss", "Cargo Loss"
        CARGO_DAMAGE = "cargo_damage", "Cargo Damage"
        CROP_DAMAGE = "crop_damage", "Crop Damage"
        LIVESTOCK_LOSS = "livestock_loss", "Livestock Loss"
        FARM_PROPERTY = "farm_property", "Farm Property"
        WEATHER_EVENT = "weather_event", "Weather Event"
        DISABILITY = "disability", "Disability"
        MEDICAL_EXPENSES = "medical_expenses", "Medical Expenses"
        LEGAL_NOTICE = "legal_notice", "Legal Notice"
        BODILY_INJURY = "bodily_injury", "Bodily Injury"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under Review"
        INFO_REQUIRED = "info_required", "Additional Information Required"
        INSPECTION_SCHEDULED = "inspection_scheduled", "Inspection Scheduled"
        ASSESSMENT = "assessment", "Under Assessment"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        SETTLED = "settled", "Settled"
        CLOSED = "closed", "Closed"
        WITHDRAWN = "withdrawn", "Withdrawn"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    claim_number = models.CharField(max_length=30, unique=True, db_index=True)
    subject_kind = models.CharField(
        max_length=20, choices=SubjectKind.choices, default=SubjectKind.MOTOR, db_index=True
    )
    policy = models.ForeignKey(
        "insurance.Policy", null=True, blank=True, on_delete=models.PROTECT, related_name="claims"
    )
    multiline_policy = models.ForeignKey(
        "policy_issuance.MultilinePolicy", null=True, blank=True, on_delete=models.PROTECT, related_name="claims"
    )
    workflow = models.ForeignKey(
        "application_workflows.ApplicationWorkflow",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="claims",
    )
    dynamic_application = models.ForeignKey(
        "dynamic_quotation.DynamicApplication",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="claims",
    )
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="claims")
    claim_type = models.CharField(max_length=30, choices=Type.choices)
    incident_date = models.DateField()
    incident_time = models.TimeField(null=True, blank=True)
    location = models.CharField(max_length=255)
    description = models.TextField()
    police_report_number = models.CharField(max_length=100, blank=True)
    amount_claimed = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.SUBMITTED, db_index=True)
    officer = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_claims"
    )
    decision_notes = models.TextField(blank=True)
    approved_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    settled_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    settlement_reference = models.CharField(max_length=120, blank=True)
    settled_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["officer", "status"], name="claims_officer_status_idx"),
            models.Index(fields=["created_at", "status"], name="claims_created_status_idx"),
            models.Index(fields=["settled_at", "status"], name="claims_settled_status_idx"),
        ]

    def __str__(self):
        return self.claim_number

    @property
    def subject(self):
        return self.multiline_policy if self.subject_kind == self.SubjectKind.MULTILINE else self.policy

    @property
    def insurer(self):
        return self.subject.insurer if self.subject else None

    @property
    def insurer_id(self):
        return self.subject.insurer_id if self.subject else None

    @property
    def insurer_organization_id(self):
        return self.insurer.organization_id if self.insurer else None

    @property
    def coverage_start(self):
        return self.subject.start_date if self.subject else None

    @property
    def coverage_end(self):
        return self.subject.end_date if self.subject else None

    @property
    def coverage_sum_insured(self):
        return self.subject.sum_insured if self.subject else None

    @property
    def subject_summary(self):
        subject = self.subject
        if not subject:
            return {}
        if self.subject_kind == self.SubjectKind.MULTILINE:
            return {
                "kind": self.subject_kind,
                "policy_number": subject.policy_number,
                "reference": subject.reference,
                "category_code": subject.category_code,
                "insurer_name": subject.insurer.display_name,
                "label": f"{subject.policy_number} — {subject.category_code}",
            }
        vehicle = subject.vehicle
        return {
            "kind": self.subject_kind,
            "policy_number": subject.policy_number,
            "registration_number": vehicle.registration_number,
            "make": vehicle.make,
            "model": vehicle.model,
            "label": vehicle.registration_number,
        }


class ClaimDocument(TimeStampedModel):
    class DocType(models.TextChoices):
        POLICE_REPORT = "police_report", "Police Report"
        PHOTO = "photo", "Photograph"
        ESTIMATE = "estimate", "Repair Estimate"
        INVOICE = "invoice", "Invoice"
        ID = "id", "Identification"
        MEDICAL = "medical", "Medical Report"
        OTHER = "other", "Other"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    claim = models.ForeignKey(Claim, on_delete=models.CASCADE, related_name="documents")
    document_type = models.CharField(max_length=40, choices=DocType.choices, default=DocType.OTHER)
    file = models.FileField(upload_to="claims/documents/%Y/%m/")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    is_verified = models.BooleanField(default=False)
    ai_classification = models.CharField(max_length=100, blank=True)
    ai_confidence = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    checksum = models.CharField(max_length=64, blank=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.claim.claim_number} - {self.document_type}"


class ClaimStatusHistory(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    claim = models.ForeignKey(Claim, on_delete=models.CASCADE, related_name="status_history")
    from_status = models.CharField(max_length=30, blank=True)
    to_status = models.CharField(max_length=30)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.claim.claim_number}: {self.from_status} -> {self.to_status}"
