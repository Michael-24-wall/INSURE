import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.common.models import TimeStampedModel
from apps.common.utils import generate_reference

from .schemas import (
    validate_eligibility_definition,
    validate_pricing_definition,
    validate_questionnaire_definition,
)


class ConfigurationStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    SUBMITTED = "submitted", "Submitted"
    UNDER_REVIEW = "under_review", "Under Review"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    INACTIVE = "inactive", "Inactive"


def new_quotation_reference():
    return generate_reference("DQ")


def new_application_reference():
    return generate_reference("DAPP")


class InsurerConfiguration(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    insurer = models.ForeignKey(
        "insurance.Insurer",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="dynamic_%(class)ss",
    )
    product = models.ForeignKey(
        "product_catalog.InsuranceProduct",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="dynamic_%(class)ss",
    )
    category_profile = models.ForeignKey(
        "product_catalog.CategoryProfile",
        on_delete=models.PROTECT,
        related_name="dynamic_%(class)ss",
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
        related_name="created_dynamic_%(class)ss",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_dynamic_%(class)ss",
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="submitted_dynamic_%(class)ss",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_dynamic_%(class)ss",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="approved_dynamic_%(class)ss",
    )
    rejected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="rejected_dynamic_%(class)ss",
    )

    class Meta:
        abstract = True
        ordering = ["-version"]

    def validate_definition(self):
        raise NotImplementedError

    def clean(self):
        if self.product_id and self.insurer_id and self.product.insurer_id != self.insurer_id:
            raise ValidationError("The product does not belong to the selected insurer")
        if self.product_id and self.product.category_profile_id != self.category_profile_id:
            raise ValidationError("The product does not belong to the selected category")
        if self.insurer_id and not self.product_id:
            raise ValidationError("Insurer-specific configurations must be linked to a product")
        self.validate_definition()

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)


class QuestionnaireSchema(InsurerConfiguration):
    class Meta(InsurerConfiguration.Meta):
        db_table = "dq_questionnaire_schema"
        constraints = [
            models.UniqueConstraint(
                fields=["category_profile", "version"],
                condition=models.Q(insurer__isnull=True, product__isnull=True),
                name="unique_platform_questionnaire_version",
            ),
            models.UniqueConstraint(
                fields=["insurer", "product", "version"],
                condition=models.Q(insurer__isnull=False, product__isnull=False),
                name="unique_insurer_questionnaire_version",
            ),
        ]
        indexes = [
            models.Index(fields=["category_profile", "status", "version"], name="dq_questionnaire_status_idx"),
            models.Index(fields=["insurer", "product", "status"], name="dq_questionnaire_owner_idx"),
        ]

    def validate_definition(self):
        validate_questionnaire_definition(self.definition)

    def __str__(self):
        scope = self.insurer.display_name if self.insurer else "Platform"
        return f"{scope} questionnaire v{self.version}"


class PricingConfiguration(InsurerConfiguration):
    class Strategy(models.TextChoices):
        FIXED_PREMIUM = "fixed_premium", "Fixed Premium"
        RATE_TABLE = "rate_table", "Rate Table"
        DETERMINISTIC_RULE = "deterministic_rule", "Deterministic Rule"
        EXTERNAL_API = "external_api", "External Pricing API"
        MANUAL_ASSESSMENT = "manual_assessment", "Manual Assessment"

    strategy = models.CharField(max_length=30, choices=Strategy.choices)

    class Meta(InsurerConfiguration.Meta):
        db_table = "dq_pricing_configuration"
        constraints = [
            models.UniqueConstraint(
                fields=["category_profile", "version"],
                condition=models.Q(insurer__isnull=True, product__isnull=True),
                name="unique_platform_pricing_version",
            ),
            models.UniqueConstraint(
                fields=["insurer", "product", "version"],
                condition=models.Q(insurer__isnull=False, product__isnull=False),
                name="unique_insurer_pricing_version",
            ),
        ]
        indexes = [
            models.Index(fields=["category_profile", "status", "version"], name="dq_pricing_status_idx"),
            models.Index(fields=["insurer", "product", "status"], name="dq_pricing_owner_idx"),
        ]

    def validate_definition(self):
        validate_pricing_definition(self.strategy, self.definition)

    def __str__(self):
        scope = self.insurer.display_name if self.insurer else "Platform"
        return f"{scope} {self.strategy} v{self.version}"


class EligibilityRuleSet(InsurerConfiguration):
    class Meta(InsurerConfiguration.Meta):
        db_table = "dq_eligibility_rule_set"
        constraints = [
            models.UniqueConstraint(
                fields=["category_profile", "version"],
                condition=models.Q(insurer__isnull=True, product__isnull=True),
                name="unique_platform_eligibility_version",
            ),
            models.UniqueConstraint(
                fields=["insurer", "product", "version"],
                condition=models.Q(insurer__isnull=False, product__isnull=False),
                name="unique_insurer_eligibility_version",
            ),
        ]
        indexes = [
            models.Index(fields=["category_profile", "status", "version"], name="dq_eligibility_status_idx"),
            models.Index(fields=["insurer", "product", "status"], name="dq_eligibility_owner_idx"),
        ]

    def validate_definition(self):
        validate_eligibility_definition(self.definition)

    def __str__(self):
        scope = self.insurer.display_name if self.insurer else "Platform"
        return f"{scope} eligibility v{self.version}"


class DynamicQuotation(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING_REVIEW = "pending_review", "Pending Insurer Review"
        UNDER_REVIEW = "under_review", "Under Review"
        QUOTED = "quoted", "Quoted"
        DECLINED = "declined", "Declined"
        WITHDRAWN = "withdrawn", "Withdrawn"
        EXPIRED = "expired", "Expired"
        CONVERTED = "converted", "Converted"

    class EligibilityResult(models.TextChoices):
        ELIGIBLE = "eligible", "Eligible"
        INSURER_REVIEW = "insurer_review", "Insurer Review Required"
        NOT_ELIGIBLE = "not_eligible", "Not Eligible"
        REQUIRES_INFORMATION = "requires_information", "Additional Information Required"

    class PricingStatus(models.TextChoices):
        CALCULATED = "calculated", "Calculated"
        INSURER_REVIEW = "insurer_review", "Insurer Review Required"
        UNAVAILABLE = "unavailable", "Unavailable"
        MANUAL = "manual", "Manual Quotation"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference = models.CharField(max_length=40, unique=True, db_index=True, default=new_quotation_reference)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="dynamic_quotations",
    )
    category_profile = models.ForeignKey(
        "product_catalog.CategoryProfile",
        on_delete=models.PROTECT,
        related_name="dynamic_quotations",
    )
    insurer = models.ForeignKey(
        "insurance.Insurer",
        on_delete=models.PROTECT,
        related_name="dynamic_quotations",
    )
    product = models.ForeignKey(
        "product_catalog.InsuranceProduct",
        on_delete=models.PROTECT,
        related_name="dynamic_quotations",
    )
    product_version = models.ForeignKey(
        "product_catalog.ProductVersion",
        on_delete=models.PROTECT,
        related_name="dynamic_quotations",
    )
    questionnaire_schema = models.ForeignKey(
        QuestionnaireSchema,
        on_delete=models.PROTECT,
        related_name="quotations",
    )
    pricing_configuration = models.ForeignKey(
        PricingConfiguration,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="quotations",
    )
    eligibility_rule_set = models.ForeignKey(
        EligibilityRuleSet,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="quotations",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING_REVIEW, db_index=True)
    customer_type = models.CharField(max_length=20, default="individual")
    currency = models.CharField(max_length=8, blank=True)
    questionnaire_snapshot = models.JSONField(default=dict)
    product_snapshot = models.JSONField(default=dict)
    answers = models.JSONField(default=dict)
    eligibility_result = models.CharField(
        max_length=24,
        choices=EligibilityResult.choices,
        default=EligibilityResult.INSURER_REVIEW,
    )
    eligibility_reasons = models.JSONField(default=list)
    pricing_status = models.CharField(max_length=20, choices=PricingStatus.choices, default=PricingStatus.INSURER_REVIEW)
    message = models.TextField(blank=True)
    attribution_snapshot = models.JSONField(default=dict)
    consent_snapshot = models.JSONField(default=dict)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_dynamic_quotations",
    )
    review_notes = models.TextField(blank=True)
    declined_reason = models.TextField(blank=True)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)
    converted_at = models.DateTimeField(null=True, blank=True)
    converted_application = models.ForeignKey(
        "dynamic_quotation.DynamicApplication",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="source_quotations",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["customer", "status"], name="dq_customer_status_idx"),
            models.Index(fields=["insurer", "status"], name="dq_insurer_status_idx"),
            models.Index(fields=["product", "status"], name="dq_product_status_idx"),
        ]

    def __str__(self):
        return self.reference


class SensitiveDataConsent(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quotation = models.ForeignKey(
        DynamicQuotation,
        on_delete=models.CASCADE,
        related_name="consents",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="sensitive_data_consents",
    )
    purpose = models.CharField(max_length=200)
    text = models.TextField()
    version = models.CharField(max_length=60)
    method = models.CharField(max_length=80)
    data_categories = models.JSONField(default=list)
    granted_at = models.DateTimeField(null=True, blank=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def is_active(self):
        return self.granted_at is not None and self.withdrawn_at is None

    def __str__(self):
        return f"{self.quotation.reference}:{self.version}"


class SensitiveQuotationAnswer(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quotation = models.ForeignKey(
        DynamicQuotation,
        on_delete=models.CASCADE,
        related_name="sensitive_answers",
    )
    consent = models.ForeignKey(
        SensitiveDataConsent,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="answers",
    )
    question_key = models.CharField(max_length=64)
    answer = models.JSONField(default=dict)
    data_category = models.CharField(max_length=60, default="sensitive")

    class Meta:
        ordering = ["question_key"]
        constraints = [
            models.UniqueConstraint(fields=["quotation", "question_key"], name="unique_sensitive_quotation_answer")
        ]

    def __str__(self):
        return f"{self.quotation.reference}:{self.question_key}"


class PremiumCalculation(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quotation = models.OneToOneField(
        DynamicQuotation,
        on_delete=models.CASCADE,
        related_name="premium_calculation",
    )
    insurer = models.ForeignKey(
        "insurance.Insurer",
        on_delete=models.PROTECT,
        related_name="dynamic_premium_calculations",
    )
    product_version = models.ForeignKey(
        "product_catalog.ProductVersion",
        on_delete=models.PROTECT,
        related_name="premium_calculations",
    )
    pricing_configuration = models.ForeignKey(
        PricingConfiguration,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="premium_calculations",
    )
    strategy = models.CharField(max_length=30)
    strategy_version = models.PositiveIntegerField(default=1)
    calculation_method = models.CharField(max_length=20, default="automatic")
    currency = models.CharField(max_length=8)
    input_values = models.JSONField(default=dict)
    base_premium = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    taxes = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    fees = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    discounts = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    loadings = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    final_premium = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    notes = models.TextField(blank=True)
    calculated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="calculated_dynamic_premiums",
    )
    calculated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.quotation.reference}:{self.final_premium} {self.currency}"


class QuotationEvent(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quotation = models.ForeignKey(
        DynamicQuotation,
        on_delete=models.CASCADE,
        related_name="events",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="dynamic_quotation_events",
    )
    action = models.CharField(max_length=60, db_index=True)
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20, blank=True)
    reason = models.TextField(blank=True)
    metadata = models.JSONField(default=dict)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.quotation.reference}:{self.action}"


class QuotationDocument(TimeStampedModel):
    class Sensitivity(models.TextChoices):
        STANDARD = "standard", "Standard"
        SENSITIVE = "sensitive", "Sensitive"

    class ScanStatus(models.TextChoices):
        UNVERIFIED = "unverified", "Unverified"
        APPROVED = "approved", "Approved"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quotation = models.ForeignKey(
        DynamicQuotation,
        on_delete=models.CASCADE,
        related_name="documents",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="uploaded_dynamic_quotation_documents",
    )
    document_type = models.CharField(max_length=80)
    file = models.FileField(upload_to="dynamic_quotations/documents/")
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=120, blank=True)
    size = models.PositiveBigIntegerField(default=0)
    sensitivity = models.CharField(max_length=20, choices=Sensitivity.choices, default=Sensitivity.STANDARD)
    scan_status = models.CharField(max_length=20, choices=ScanStatus.choices, default=ScanStatus.UNVERIFIED)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.original_name


class DynamicApplication(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under Review"
        INFORMATION_REQUIRED = "information_required", "Information Required"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference = models.CharField(max_length=40, unique=True, db_index=True, default=new_application_reference)
    quotation = models.OneToOneField(
        DynamicQuotation,
        on_delete=models.PROTECT,
        related_name="application",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="dynamic_applications",
    )
    insurer = models.ForeignKey(
        "insurance.Insurer",
        on_delete=models.PROTECT,
        related_name="dynamic_applications",
    )
    product = models.ForeignKey(
        "product_catalog.InsuranceProduct",
        on_delete=models.PROTECT,
        related_name="dynamic_applications",
    )
    product_version = models.ForeignKey(
        "product_catalog.ProductVersion",
        on_delete=models.PROTECT,
        related_name="dynamic_applications",
    )
    premium_calculation = models.ForeignKey(
        PremiumCalculation,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="applications",
    )
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.DRAFT, db_index=True)
    notes = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.reference
