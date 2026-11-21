import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.common.models import TimeStampedModel
from apps.insurance.models import InsuranceCategory, Insurer

from .schemas import validate_category_configuration, validate_product_configuration


class CategoryProfile(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    category = models.OneToOneField(
        InsuranceCategory, on_delete=models.PROTECT, related_name="catalog_profile"
    )
    stable_code = models.SlugField(max_length=60, unique=True)
    display_name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    icon = models.CharField(max_length=80)
    active = models.BooleanField(default=True, db_index=True)
    publication_available = models.BooleanField(default=False, db_index=True)
    regulatory_classification = models.JSONField(default=dict, blank=True)
    supported_configuration = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["category__display_order", "display_name"]

    def __str__(self):
        return self.display_name


class CategoryConfiguration(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    category_profile = models.ForeignKey(
        CategoryProfile, on_delete=models.PROTECT, related_name="configurations"
    )
    schema_version = models.PositiveIntegerField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    data = models.JSONField(default=dict, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["category_profile__display_name", "-schema_version"]
        unique_together = ("category_profile", "schema_version")

    def __str__(self):
        return f"{self.category_profile.stable_code} schema v{self.schema_version}"

    def save(self, *args, **kwargs):
        validate_category_configuration(self.data)
        super().save(*args, **kwargs)


class InsuranceProduct(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under Review"
        INFORMATION_REQUIRED = "information_required", "Information Required"
        APPROVED = "approved", "Approved"
        PUBLISHED = "published", "Published"
        REJECTED = "rejected", "Rejected"
        SUSPENDED = "suspended", "Suspended"
        EXPIRED = "expired", "Expired"
        WITHDRAWN = "withdrawn", "Withdrawn"

    class CustomerType(models.TextChoices):
        INDIVIDUAL = "individual", "Individual"
        BUSINESS = "business", "Business"
        GROUP = "group", "Group"
        ALL = "all", "All customer types"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    insurer = models.ForeignKey(Insurer, on_delete=models.PROTECT, related_name="catalog_products")
    category_profile = models.ForeignKey(
        CategoryProfile, on_delete=models.PROTECT, related_name="products"
    )
    name = models.CharField(max_length=180)
    code = models.CharField(max_length=60)
    description = models.TextField(blank=True)
    target_customer_type = models.CharField(
        max_length=20, choices=CustomerType.choices, default=CustomerType.ALL
    )
    product_features = models.JSONField(default=list, blank=True)
    terms_and_conditions = models.TextField(blank=True)
    pricing_configuration_reference = models.CharField(max_length=180, blank=True)
    underwriting_configuration_reference = models.CharField(max_length=180, blank=True)
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT, db_index=True)
    version = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=False, db_index=True)
    rejection_reason = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-created_at"]
        unique_together = ("insurer", "code")
        indexes = [
            models.Index(fields=["status", "is_active"]),
            models.Index(fields=["category_profile", "status"]),
        ]

    def __str__(self):
        return f"{self.name} ({self.code})"

    @property
    def is_published(self):
        return self.status == self.Status.PUBLISHED and self.is_active


class ProductConfiguration(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(InsuranceProduct, on_delete=models.CASCADE, related_name="configurations")
    category_configuration = models.ForeignKey(
        CategoryConfiguration, on_delete=models.PROTECT, related_name="product_configurations"
    )
    values = models.JSONField(default=dict, blank=True)
    schema_version = models.PositiveIntegerField()
    version = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["product", "-version"]
        unique_together = ("product", "version")

    def save(self, *args, **kwargs):
        validate_product_configuration(self.values, self.category_configuration)
        super().save(*args, **kwargs)


class CoverageGroup(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(InsuranceProduct, on_delete=models.CASCADE, related_name="coverage_groups")
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    display_order = models.PositiveIntegerField(default=0)
    is_optional_package = models.BooleanField(default=False)
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["display_order", "name"]


class CoverageItem(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(InsuranceProduct, on_delete=models.CASCADE, related_name="coverage_items")
    group = models.ForeignKey(
        CoverageGroup, null=True, blank=True, on_delete=models.SET_NULL, related_name="coverage_items"
    )
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    coverage_type = models.SlugField(max_length=60)
    coverage_limit = models.DecimalField(
        max_digits=18, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)]
    )
    currency = models.CharField(max_length=8, default="KES")
    deductible_or_excess = models.DecimalField(
        max_digits=18, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)]
    )
    waiting_period_days = models.PositiveIntegerField(null=True, blank=True)
    eligibility_conditions = models.TextField(blank=True)
    exclusions = models.TextField(blank=True)
    is_mandatory = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["display_order", "name"]


class CoveragePackage(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(InsuranceProduct, on_delete=models.CASCADE, related_name="coverage_packages")
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    coverage_items = models.ManyToManyField(CoverageItem, related_name="packages", blank=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "name"]


class ProductExclusion(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(InsuranceProduct, on_delete=models.CASCADE, related_name="exclusions")
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    applies_to = models.CharField(max_length=160, blank=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "title"]


class EligibilityRequirement(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(InsuranceProduct, on_delete=models.CASCADE, related_name="eligibility_requirements")
    label = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    requirement_type = models.SlugField(max_length=60, default="information")
    is_mandatory = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "label"]


class RequiredDocument(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(InsuranceProduct, on_delete=models.CASCADE, related_name="required_documents")
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    is_mandatory = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "name"]


class ProductAddOn(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(InsuranceProduct, on_delete=models.CASCADE, related_name="add_ons")
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    coverage_summary = models.TextField(blank=True)
    pricing_configuration_reference = models.CharField(max_length=180, blank=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "name"]


class ProductVersion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(InsuranceProduct, on_delete=models.CASCADE, related_name="versions")
    version_number = models.PositiveIntegerField()
    status = models.CharField(max_length=30)
    snapshot = models.JSONField(default=dict)
    change_summary = models.TextField(blank=True)
    approval_reference = models.CharField(max_length=180, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["product", "-version_number"]
        unique_together = ("product", "version_number")


class ProductModerationEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(InsuranceProduct, on_delete=models.CASCADE, related_name="moderation_events")
    action = models.CharField(max_length=40, db_index=True)
    from_status = models.CharField(max_length=30, blank=True)
    to_status = models.CharField(max_length=30, blank=True)
    reason = models.TextField(blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
