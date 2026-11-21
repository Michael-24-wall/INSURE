import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.common.models import TimeStampedModel
from apps.common.utils import generate_reference
from apps.organizations.models import Membership

from .schemas import validate_assessment_module_definition, validate_rule_set_definition


class ConfigurationStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    SUBMITTED = "submitted", "Submitted"
    UNDER_REVIEW = "under_review", "Under Review"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    INACTIVE = "inactive", "Inactive"


class AssessmentStatus(models.TextChoices):
    NOT_STARTED = "not_started", "Not Started"
    PENDING_INFORMATION = "pending_information", "Pending Information"
    SUBMITTED = "submitted", "Submitted"
    INITIAL_REVIEW = "initial_review", "Initial Review"
    UNDERWRITING_REVIEW = "underwriting_review", "Underwriting Review"
    REFERRED = "referred", "Referred"
    ADDITIONAL_INFORMATION_REQUIRED = "additional_information_required", "Additional Information Required"
    APPROVED = "approved", "Approved"
    APPROVED_WITH_CONDITIONS = "approved_with_conditions", "Approved With Conditions"
    DECLINED = "declined", "Declined"
    WITHDRAWN = "withdrawn", "Withdrawn"
    EXPIRED = "expired", "Expired"


class Decision(models.TextChoices):
    APPROVED = "approved", "Approved"
    APPROVED_WITH_CONDITIONS = "approved_with_conditions", "Approved With Conditions"
    DECLINED = "declined", "Declined"
    PENDING_EXTERNAL_ASSESSMENT = "pending_external_assessment", "Pending External Assessment"


def new_assessment_reference():
    return generate_reference("UW")


class UnderwritingRuleSet(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    insurer = models.ForeignKey(
        "insurance.Insurer",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="underwriting_rule_sets",
    )
    product = models.ForeignKey(
        "product_catalog.InsuranceProduct",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="underwriting_rule_sets",
    )
    category_profile = models.ForeignKey(
        "product_catalog.CategoryProfile",
        on_delete=models.PROTECT,
        related_name="underwriting_rule_sets",
    )
    version = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, choices=ConfigurationStatus.choices, default=ConfigurationStatus.DRAFT)
    definition = models.JSONField(default=dict)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_underwriting_rule_sets",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_underwriting_rule_sets",
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="submitted_underwriting_rule_sets",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_underwriting_rule_sets",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="approved_underwriting_rule_sets",
    )
    rejected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="rejected_underwriting_rule_sets",
    )

    class Meta:
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(
                fields=["category_profile", "version"],
                condition=models.Q(insurer__isnull=True, product__isnull=True),
                name="unique_platform_underwriting_version",
            ),
            models.UniqueConstraint(
                fields=["insurer", "product", "version"],
                condition=models.Q(insurer__isnull=False, product__isnull=False),
                name="unique_insurer_underwriting_version",
            ),
        ]
        indexes = [
            models.Index(fields=["category_profile", "status", "version"], name="uw_rules_category_idx"),
            models.Index(fields=["insurer", "product", "status"], name="uw_rules_owner_idx"),
        ]

    def clean(self):
        if self.product_id and self.insurer_id and self.product.insurer_id != self.insurer_id:
            raise ValidationError("The product does not belong to the selected insurer")
        if self.product_id and self.product.category_profile_id != self.category_profile_id:
            raise ValidationError("The product does not belong to the selected category")
        if self.insurer_id and not self.product_id:
            raise ValidationError("Insurer-specific rule sets must be linked to a product")
        validate_rule_set_definition(self.definition)

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        scope = self.insurer.display_name if self.insurer else "Platform"
        return f"{scope} underwriting rules v{self.version}"


class UnderwritingAssessmentModule(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    category_profile = models.OneToOneField(
        "product_catalog.CategoryProfile",
        on_delete=models.PROTECT,
        related_name="underwriting_module",
    )
    version = models.PositiveIntegerField(default=1)
    active = models.BooleanField(default=True, db_index=True)
    definition = models.JSONField(default=dict)

    class Meta:
        ordering = ["category_profile__display_name"]

    def clean(self):
        validate_assessment_module_definition(self.definition)

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.category_profile.display_name} assessment module v{self.version}"


class UnderwritingAuthority(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    insurer = models.ForeignKey(
        "insurance.Insurer",
        on_delete=models.PROTECT,
        related_name="underwriting_authorities",
    )
    category_profile = models.ForeignKey(
        "product_catalog.CategoryProfile",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="underwriting_authorities",
    )
    role = models.CharField(max_length=40, choices=Membership.Role.choices)
    can_review = models.BooleanField(default=True)
    can_approve = models.BooleanField(default=False)
    can_decline = models.BooleanField(default=False)
    max_sum_insured = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["insurer__display_name", "role"]
        constraints = [
            models.UniqueConstraint(
                fields=["insurer", "category_profile", "role"],
                name="unique_underwriting_authority_scope",
            )
        ]

    def __str__(self):
        scope = self.category_profile.display_name if self.category_profile else "All categories"
        return f"{self.insurer.display_name}:{scope}:{self.role}"


class UnderwritingAssessment(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference = models.CharField(max_length=40, unique=True, db_index=True, default=new_assessment_reference)
    application = models.OneToOneField(
        "dynamic_quotation.DynamicApplication",
        on_delete=models.PROTECT,
        related_name="underwriting_assessment",
    )
    quotation = models.OneToOneField(
        "dynamic_quotation.DynamicQuotation",
        on_delete=models.PROTECT,
        related_name="underwriting_assessment",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="underwriting_assessments",
    )
    insurer = models.ForeignKey(
        "insurance.Insurer",
        on_delete=models.PROTECT,
        related_name="underwriting_assessments",
    )
    product = models.ForeignKey(
        "product_catalog.InsuranceProduct",
        on_delete=models.PROTECT,
        related_name="underwriting_assessments",
    )
    product_version = models.ForeignKey(
        "product_catalog.ProductVersion",
        on_delete=models.PROTECT,
        related_name="underwriting_assessments",
    )
    category_profile = models.ForeignKey(
        "product_catalog.CategoryProfile",
        on_delete=models.PROTECT,
        related_name="underwriting_assessments",
    )
    questionnaire_schema = models.ForeignKey(
        "dynamic_quotation.QuestionnaireSchema",
        on_delete=models.PROTECT,
        related_name="underwriting_assessments",
    )
    module = models.ForeignKey(
        UnderwritingAssessmentModule,
        on_delete=models.PROTECT,
        related_name="assessments",
    )
    rule_set = models.ForeignKey(
        UnderwritingRuleSet,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="assessments",
    )
    status = models.CharField(max_length=32, choices=AssessmentStatus.choices, default=AssessmentStatus.NOT_STARTED, db_index=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_underwriting_assessments",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_by_underwriting_assessments",
    )
    assigned_at = models.DateTimeField(null=True, blank=True)
    assignment_reason = models.TextField(blank=True)
    input_snapshot = models.JSONField(default=dict)
    product_snapshot = models.JSONField(default=dict)
    questionnaire_snapshot = models.JSONField(default=dict)
    module_snapshot = models.JSONField(default=dict)
    rule_snapshot = models.JSONField(default=dict)
    sensitive_answer_count = models.PositiveIntegerField(default=0)
    recommendation = models.JSONField(default=dict)
    assessment_summary = models.JSONField(default=dict)
    decision = models.CharField(max_length=32, choices=Decision.choices, blank=True)
    decision_reason = models.TextField(blank=True)
    decision_notes = models.TextField(blank=True)
    authority_role = models.CharField(max_length=40, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="decided_underwriting_assessments",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["insurer", "status"], name="uw_assessment_insurer_idx"),
            models.Index(fields=["customer", "status"], name="uw_assessment_customer_idx"),
            models.Index(fields=["category_profile", "status"], name="uw_assessment_category_idx"),
        ]

    def __str__(self):
        return self.reference

    @property
    def is_final(self):
        return self.status in {
            AssessmentStatus.APPROVED,
            AssessmentStatus.APPROVED_WITH_CONDITIONS,
            AssessmentStatus.DECLINED,
            AssessmentStatus.WITHDRAWN,
            AssessmentStatus.EXPIRED,
        }


class UnderwritingEvent(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    assessment = models.ForeignKey(
        UnderwritingAssessment,
        on_delete=models.CASCADE,
        related_name="events",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="underwriting_events",
    )
    action = models.CharField(max_length=60, db_index=True)
    from_status = models.CharField(max_length=32, blank=True)
    to_status = models.CharField(max_length=32, blank=True)
    reason = models.TextField(blank=True)
    metadata = models.JSONField(default=dict)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.assessment.reference}:{self.action}"


class UnderwritingDocumentRequirement(TimeStampedModel):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        SUBMITTED = "submitted", "Submitted"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"
        EXPIRED = "expired", "Expired"

    class Sensitivity(models.TextChoices):
        STANDARD = "standard", "Standard"
        SENSITIVE = "sensitive", "Sensitive"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    assessment = models.ForeignKey(
        UnderwritingAssessment,
        on_delete=models.CASCADE,
        related_name="document_requirements",
    )
    key = models.CharField(max_length=80)
    document_type = models.CharField(max_length=80)
    label = models.CharField(max_length=180)
    instructions = models.TextField(blank=True)
    required = models.BooleanField(default=True)
    sensitivity = models.CharField(max_length=20, choices=Sensitivity.choices, default=Sensitivity.STANDARD)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED, db_index=True)
    due_at = models.DateTimeField(null=True, blank=True)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="requested_underwriting_documents",
    )
    submitted_document = models.ForeignKey(
        "dynamic_quotation.QuotationDocument",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="underwriting_requirements",
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_underwriting_documents",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewer_note = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["assessment", "key"], name="unique_underwriting_requirement_key")
        ]

    def __str__(self):
        return f"{self.assessment.reference}:{self.document_type}"


class UnderwritingCondition(TimeStampedModel):
    class Kind(models.TextChoices):
        CONDITION = "condition", "Condition"
        EXCLUSION = "exclusion", "Exclusion"
        LIMITATION = "limitation", "Limitation"
        EXTERNAL_ASSESSMENT = "external_assessment", "External Assessment"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SATISFIED = "satisfied", "Satisfied"
        WAIVED = "waived", "Waived"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    assessment = models.ForeignKey(
        UnderwritingAssessment,
        on_delete=models.CASCADE,
        related_name="conditions",
    )
    kind = models.CharField(max_length=24, choices=Kind.choices)
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    required_action = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    due_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_underwriting_conditions",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_underwriting_conditions",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["kind", "title"]

    def __str__(self):
        return f"{self.assessment.reference}:{self.title}"
