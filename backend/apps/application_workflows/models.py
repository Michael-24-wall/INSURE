import uuid

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel
from apps.common.utils import generate_reference

from .categories import APPLICATION_SCHEMA_VERSION, validate_application_data


def new_workflow_reference():
    return generate_reference("APPW", 12)


def application_document_path(instance, filename):
    safe_name = str(filename or "document").replace("/", "_").replace("\\", "_")
    return f"applications/{instance.workflow_id}/documents/{safe_name}"


class WorkflowStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    SUBMITTED = "submitted", "Submitted"
    VALIDATION_PENDING = "validation_pending", "Validation Pending"
    DOCUMENTS_REQUIRED = "documents_required", "Documents Required"
    DOCUMENTS_SUBMITTED = "documents_submitted", "Documents Submitted"
    DOCUMENTS_UNDER_REVIEW = "documents_under_review", "Documents Under Review"
    INFORMATION_REQUIRED = "information_required", "Information Required"
    UNDERWRITING_REVIEW = "underwriting_review", "Underwriting Review"
    PENDING_INSURER_DECISION = "pending_insurer_decision", "Pending Insurer Decision"
    APPROVED = "approved", "Approved"
    APPROVED_WITH_CONDITIONS = "approved_with_conditions", "Approved With Conditions"
    DECLINED = "declined", "Declined"
    WITHDRAWN = "withdrawn", "Withdrawn"
    EXPIRED = "expired", "Expired"
    READY_FOR_POLICY_ISSUANCE = "ready_for_policy_issuance", "Ready For Policy Issuance"
    POLICY_ISSUED = "policy_issued", "Policy Issued"


class ApplicationWorkflow(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference = models.CharField(max_length=40, unique=True, default=new_workflow_reference, db_index=True)
    application = models.OneToOneField(
        "dynamic_quotation.DynamicApplication",
        on_delete=models.CASCADE,
        related_name="workflow",
    )
    category_profile = models.ForeignKey(
        "product_catalog.CategoryProfile",
        on_delete=models.PROTECT,
        related_name="application_workflows",
    )
    category_code = models.SlugField(max_length=60)
    status = models.CharField(max_length=32, choices=WorkflowStatus.choices, default=WorkflowStatus.DRAFT, db_index=True)
    application_schema_version = models.PositiveIntegerField(default=APPLICATION_SCHEMA_VERSION)
    quotation_schema_version = models.PositiveIntegerField(null=True, blank=True)
    product_version_number = models.PositiveIntegerField(null=True, blank=True)
    product_snapshot = models.JSONField(default=dict, blank=True)
    quotation_snapshot = models.JSONField(default=dict, blank=True)
    attribution_snapshot = models.JSONField(default=dict, blank=True)
    underwriting_reference = models.CharField(max_length=40, blank=True, db_index=True)
    attribution = models.ForeignKey(
        "customer_attribution.CustomerAttribution",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="application_workflows",
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_application_workflows",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_by_application_workflows",
    )
    assigned_at = models.DateTimeField(null=True, blank=True)
    assignment_reason = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    validated_at = models.DateTimeField(null=True, blank=True)
    documents_reviewed_at = models.DateTimeField(null=True, blank=True)
    underwriting_ready_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    last_transition_at = models.DateTimeField(null=True, blank=True)
    policy_issuance_verified = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"], name="awf_status_created_idx"),
            models.Index(fields=["category_code", "status"], name="awf_category_status_idx"),
            models.Index(fields=["assigned_to", "status"], name="awf_assignee_status_idx"),
        ]

    def __str__(self):
        return self.reference

    @property
    def insurer(self):
        return self.application.insurer

    @property
    def customer(self):
        return self.application.customer

    @property
    def customer_id(self):
        return self.application.customer_id

    @property
    def quotation(self):
        return self.application.quotation

    @property
    def underwriting_case(self):
        return getattr(self.application, "underwriting_assessment", None)

    @property
    def broker(self):
        if self.attribution_id:
            return self.attribution.broker
        broker_id = (self.attribution_snapshot or {}).get("broker_id")
        if not broker_id:
            return None
        from apps.broker_network.models import BrokerProfile

        return BrokerProfile.objects.filter(pk=broker_id).first()

    @property
    def is_final(self):
        return self.status in {
            WorkflowStatus.APPROVED,
            WorkflowStatus.APPROVED_WITH_CONDITIONS,
            WorkflowStatus.DECLINED,
            WorkflowStatus.WITHDRAWN,
            WorkflowStatus.EXPIRED,
            WorkflowStatus.READY_FOR_POLICY_ISSUANCE,
            WorkflowStatus.POLICY_ISSUED,
        }


class ApplicationWorkflowEvent(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workflow = models.ForeignKey(ApplicationWorkflow, on_delete=models.CASCADE, related_name="events")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="application_workflow_events",
    )
    action = models.CharField(max_length=60, db_index=True)
    from_status = models.CharField(max_length=32, blank=True)
    to_status = models.CharField(max_length=32, blank=True)
    reason = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.workflow.reference}:{self.action}"


class ApplicationCategoryData(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workflow = models.OneToOneField(ApplicationWorkflow, on_delete=models.CASCADE, related_name="category_data")
    schema_code = models.SlugField(max_length=60)
    schema_version = models.PositiveIntegerField(default=APPLICATION_SCHEMA_VERSION)
    data = models.JSONField(default=dict, blank=True)
    completeness = models.JSONField(default=dict, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_application_category_data",
    )

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"{self.workflow.reference}:{self.schema_code}"

    def save(self, *args, **kwargs):
        if self.data:
            validate_application_data(self.schema_code, self.schema_version, self.data)
        super().save(*args, **kwargs)


class ApplicationDocumentRequirement(TimeStampedModel):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under Review"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"
        EXPIRED = "expired", "Expired"
        WAIVED = "waived", "Waived"

    class Sensitivity(models.TextChoices):
        STANDARD = "standard", "Standard"
        SENSITIVE = "sensitive", "Sensitive"

    class Source(models.TextChoices):
        PRODUCT_CATALOG = "product_catalog", "Product Catalogue"
        UNDERWRITING = "underwriting", "Underwriting"
        CATEGORY_STRUCTURE = "category_structure", "Category Structure"
        MANUAL = "manual", "Manual Request"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workflow = models.ForeignKey(ApplicationWorkflow, on_delete=models.CASCADE, related_name="document_requirements")
    key = models.CharField(max_length=80)
    document_type = models.CharField(max_length=80)
    label = models.CharField(max_length=180)
    instructions = models.TextField(blank=True)
    required = models.BooleanField(default=True)
    sensitivity = models.CharField(max_length=20, choices=Sensitivity.choices, default=Sensitivity.STANDARD)
    source = models.CharField(max_length=24, choices=Source.choices, default=Source.MANUAL)
    source_reference = models.CharField(max_length=120, blank=True)
    product_schema_version = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED, db_index=True)
    due_at = models.DateTimeField(null=True, blank=True, db_index=True)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="requested_workflow_documents",
    )
    submitted_document = models.ForeignKey(
        "ApplicationDocument",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="requirements",
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_application_documents",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewer_note = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["workflow", "key"], name="unique_application_requirement_key")
        ]

    def __str__(self):
        return f"{self.workflow.reference}:{self.document_type}"


class ApplicationDocument(TimeStampedModel):
    class VerificationStatus(models.TextChoices):
        UNVERIFIED = "unverified", "Unverified"
        VERIFIED = "verified", "Verified"
        REPLACED = "replaced", "Replaced"
        REJECTED = "rejected", "Rejected"

    class Sensitivity(models.TextChoices):
        STANDARD = "standard", "Standard"
        SENSITIVE = "sensitive", "Sensitive"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workflow = models.ForeignKey(ApplicationWorkflow, on_delete=models.CASCADE, related_name="documents")
    requirement = models.ForeignKey(
        ApplicationDocumentRequirement,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="documents",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="uploaded_application_documents",
    )
    document_type = models.CharField(max_length=80)
    file = models.FileField(upload_to=application_document_path)
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=120, blank=True)
    size = models.PositiveBigIntegerField(default=0)
    sensitivity = models.CharField(max_length=20, choices=Sensitivity.choices, default=Sensitivity.STANDARD)
    verification_status = models.CharField(
        max_length=20,
        choices=VerificationStatus.choices,
        default=VerificationStatus.UNVERIFIED,
        db_index=True,
    )
    version = models.PositiveIntegerField(default=1)
    is_current = models.BooleanField(default=True, db_index=True)
    replaces = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="replacements",
    )
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="verified_application_documents",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    reviewer_note = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(fields=["workflow", "document_type", "version"], name="unique_application_document_version")
        ]

    def __str__(self):
        return f"{self.original_name} v{self.version}"


class ApplicationDecision(TimeStampedModel):
    class Outcome(models.TextChoices):
        APPROVED = "approved", "Approved"
        APPROVED_WITH_CONDITIONS = "approved_with_conditions", "Approved With Conditions"
        DECLINED = "declined", "Declined"
        PENDING_EXTERNAL_ASSESSMENT = "pending_external_assessment", "Pending External Assessment"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workflow = models.ForeignKey(ApplicationWorkflow, on_delete=models.CASCADE, related_name="decisions")
    outcome = models.CharField(max_length=40, choices=Outcome.choices)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    conditions = models.JSONField(default=list, blank=True)
    authority_role = models.CharField(max_length=40, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="application_decisions",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_snapshot = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.workflow.reference}:{self.outcome}"


class ApplicationNote(TimeStampedModel):
    class Visibility(models.TextChoices):
        CUSTOMER = "customer", "Customer and insurer"
        INSURER = "insurer", "Insurer only"
        BROKER = "broker", "Broker"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workflow = models.ForeignKey(ApplicationWorkflow, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="application_notes",
    )
    visibility = models.CharField(max_length=20, choices=Visibility.choices, default=Visibility.CUSTOMER)
    body = models.TextField()

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.workflow.reference}:note"


class ApplicationIssuanceHandoff(TimeStampedModel):
    class Status(models.TextChoices):
        NOT_READY = "not_ready", "Not Ready"
        READY = "ready", "Ready"
        BLOCKED = "blocked", "Blocked"
        ISSUED = "issued", "Issued"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workflow = models.OneToOneField(ApplicationWorkflow, on_delete=models.CASCADE, related_name="issuance_handoff")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NOT_READY)
    blockers = models.JSONField(default=list, blank=True)
    requirements_snapshot = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="application_issuance_handoffs",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_application_issuance_handoffs",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    external_reference = models.CharField(max_length=120, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.workflow.reference}:handoff"
