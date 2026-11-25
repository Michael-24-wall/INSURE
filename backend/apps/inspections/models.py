import uuid

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel
from apps.common.utils import generate_reference


def default_assessment_reference():
    return generate_reference("MLA", 10)


ZONES = [
    {"key": "front_bumper", "label": "Front Bumper", "side": "front"},
    {"key": "bonnet", "label": "Bonnet", "side": "front"},
    {"key": "windshield", "label": "Windshield", "side": "front"},
    {"key": "front_left_door", "label": "Front Left Door", "side": "left"},
    {"key": "rear_left_door", "label": "Rear Left Door", "side": "left"},
    {"key": "front_right_door", "label": "Front Right Door", "side": "right"},
    {"key": "rear_right_door", "label": "Rear Right Door", "side": "right"},
    {"key": "roof", "label": "Roof", "side": "top"},
    {"key": "rear_bumper", "label": "Rear Bumper", "side": "rear"},
    {"key": "boot", "label": "Boot / Trunk", "side": "rear"},
    {"key": "rear_windshield", "label": "Rear Windshield", "side": "rear"},
    {"key": "left_front_wheel", "label": "Left Front Wheel", "side": "left"},
    {"key": "right_front_wheel", "label": "Right Front Wheel", "side": "right"},
    {"key": "left_rear_wheel", "label": "Left Rear Wheel", "side": "left"},
    {"key": "right_rear_wheel", "label": "Right Rear Wheel", "side": "right"},
    {"key": "headlights", "label": "Headlights", "side": "front"},
    {"key": "taillights", "label": "Taillights", "side": "rear"},
    {"key": "side_mirrors", "label": "Side Mirrors", "side": "left"},
    {"key": "interior", "label": "Interior", "side": "top"},
    {"key": "engine", "label": "Engine / Mechanical", "side": "front"},
]
ZONE_KEYS = {z["key"] for z in ZONES}


class Inspection(TimeStampedModel):
    class Type(models.TextChoices):
        PRE_INSURANCE = "pre_insurance", "Pre-Insurance Inspection"
        CLAIM_ASSESSMENT = "claim_assessment", "Claim Assessment"
        RENEWAL = "renewal", "Renewal Inspection"
        PERIODIC = "periodic", "Periodic Inspection"

    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        SCHEDULED = "scheduled", "Scheduled"
        IN_PROGRESS = "in_progress", "In Progress"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    inspection_number = models.CharField(max_length=30, unique=True, db_index=True)
    organization = models.ForeignKey(
        "organizations.Organization", null=True, blank=True, on_delete=models.SET_NULL, related_name="inspections"
    )
    inspector = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="inspections"
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="requested_inspections"
    )
    vehicle = models.ForeignKey("vehicles.Vehicle", on_delete=models.CASCADE, related_name="inspections")
    application = models.ForeignKey(
        "insurance.Application", null=True, blank=True, on_delete=models.SET_NULL, related_name="inspections"
    )
    policy = models.ForeignKey(
        "insurance.Policy", null=True, blank=True, on_delete=models.SET_NULL, related_name="inspections"
    )
    claim = models.ForeignKey(
        "claims.Claim", null=True, blank=True, on_delete=models.SET_NULL, related_name="inspections"
    )
    inspection_type = models.CharField(max_length=30, choices=Type.choices, default=Type.PRE_INSURANCE)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED, db_index=True)
    scheduled_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    location = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)
    report_summary = models.TextField(blank=True)
    report_file = models.FileField(upload_to="inspections/reports/", null=True, blank=True)
    overall_condition = models.CharField(
        max_length=20,
        choices=[("excellent", "Excellent"), ("good", "Good"), ("fair", "Fair"), ("poor", "Poor")],
        blank=True,
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.inspection_number


class DamageRecord(TimeStampedModel):
    class Severity(models.TextChoices):
        MINOR = "minor", "Minor"
        MODERATE = "moderate", "Moderate"
        SEVERE = "severe", "Severe"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    inspection = models.ForeignKey(Inspection, on_delete=models.CASCADE, related_name="damages")
    zone = models.CharField(max_length=50)
    severity = models.CharField(max_length=20, choices=Severity.choices, default=Severity.MINOR)
    description = models.TextField(blank=True)
    photo = models.FileField(upload_to="inspections/damages/", null=True, blank=True)
    estimated_repair_cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    ai_assisted = models.BooleanField(default=False)
    ai_confidence = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.inspection.inspection_number} - {self.zone}"


class MultilineAssessment(TimeStampedModel):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        SCHEDULED = "scheduled", "Scheduled"
        IN_PROGRESS = "in_progress", "In Progress"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    class Recommendation(models.TextChoices):
        APPROVE = "approve", "Approve"
        REVIEW = "review", "Further Review"
        DECLINE = "decline", "Decline"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    assessment_number = models.CharField(
        max_length=30, unique=True, db_index=True, default=default_assessment_reference
    )
    claim = models.ForeignKey(
        "claims.Claim", null=True, blank=True, on_delete=models.PROTECT, related_name="multiline_assessments"
    )
    multiline_policy = models.ForeignKey(
        "policy_issuance.MultilinePolicy",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="multiline_assessments",
    )
    workflow = models.ForeignKey(
        "application_workflows.ApplicationWorkflow",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="multiline_assessments",
    )
    category_code = models.SlugField(max_length=60, db_index=True, default="motor")
    organization = models.ForeignKey(
        "organizations.Organization", null=True, blank=True, on_delete=models.SET_NULL, related_name="multiline_assessments"
    )
    inspector = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="multiline_assessments"
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="requested_multiline_assessments"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED, db_index=True)
    scheduled_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    location = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)
    findings = models.JSONField(default=dict, blank=True)
    report_summary = models.TextField(blank=True)
    report_file = models.FileField(upload_to="inspections/multiline-reports/", null=True, blank=True)
    recommendation = models.CharField(max_length=20, choices=Recommendation.choices, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "category_code"], name="mla_status_category_idx"),
            models.Index(fields=["inspector", "status"], name="mla_inspector_status_idx"),
        ]

    def __str__(self):
        return self.assessment_number

    @property
    def subject(self):
        return self.multiline_policy if self.multiline_policy_id else (self.claim.subject if self.claim_id else None)

    @property
    def insurer(self):
        subject = self.subject
        if self.claim_id:
            return self.claim.insurer
        return subject.insurer if subject else None

    @property
    def customer(self):
        if self.claim_id:
            return self.claim.customer
        return self.multiline_policy.customer if self.multiline_policy_id else None

    @property
    def insurer_organization_id(self):
        return self.insurer.organization_id if self.insurer else None

    @property
    def subject_summary(self):
        subject = self.subject
        if not subject:
            return {}
        return {
            "policy_number": subject.policy_number,
            "reference": subject.reference,
            "category_code": self.category_code,
            "label": f"{subject.policy_number} — {self.category_code}",
        }
