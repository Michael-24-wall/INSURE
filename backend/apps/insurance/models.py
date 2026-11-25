import uuid
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from apps.common.models import SoftDeleteModel, TimeStampedModel
from apps.organizations.models import Organization

from .renewal_models import RenewalCase


class InsuranceCategory(TimeStampedModel):
    class Status(models.TextChoices):
        LIVE = "live", "Live"
        EXPANDING = "expanding", "Expanding"
        COMING_SOON = "coming_soon", "Coming Soon"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=120)
    tagline = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.EXPANDING, db_index=True)
    display_order = models.PositiveIntegerField(default=0, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["display_order", "name"]
        verbose_name_plural = "insurance categories"

    def __str__(self):
        return self.name

    @property
    def is_live(self):
        return self.status == self.Status.LIVE


class InsurerApplication(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under Review"
        INFORMATION_REQUIRED = "information_required", "Information Required"
        RESUBMITTED = "resubmitted", "Resubmitted"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        SUSPENDED = "suspended", "Suspended"
        EXPIRED = "expired", "Expired"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    application_number = models.CharField(max_length=40, unique=True, db_index=True)
    organization = models.OneToOneField(
        Organization, on_delete=models.CASCADE, related_name="insurer_application"
    )
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT, db_index=True)
    company_name = models.CharField(max_length=255)
    trading_name = models.CharField(max_length=255, blank=True)
    registration_number = models.CharField(max_length=100, blank=True)
    incorporation_country = models.CharField(max_length=100, default="Kenya")
    year_established = models.PositiveSmallIntegerField(null=True, blank=True)
    tax_id = models.CharField(max_length=100, blank=True)
    regulator_name = models.CharField(max_length=180, default="Insurance Regulatory Authority")
    regulator_jurisdiction = models.CharField(max_length=100, default="Kenya")
    regulator_reference = models.CharField(max_length=120, blank=True)
    license_number = models.CharField(max_length=120, blank=True)
    license_issue_date = models.DateField(null=True, blank=True)
    license_expiry_date = models.DateField(null=True, blank=True)
    website = models.URLField(blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.CharField(max_length=255, blank=True)
    county = models.CharField(max_length=100, blank=True)
    description = models.TextField(blank=True)
    representative_name = models.CharField(max_length=150, blank=True)
    representative_position = models.CharField(max_length=100, blank=True)
    representative_email = models.EmailField(blank=True)
    representative_phone = models.CharField(max_length=30, blank=True)
    representative_national_id = models.CharField(max_length=50, blank=True)
    interested_categories = models.ManyToManyField(
        InsuranceCategory, blank=True, related_name="insurer_applications"
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    suspended_at = models.DateTimeField(null=True, blank=True)
    status_reason = models.TextField(blank=True)
    internal_notes = models.TextField(blank=True)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="submitted_insurer_applications",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="reviewed_insurer_applications",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="approved_insurer_applications",
    )

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.application_number:
            from apps.common.utils import generate_reference

            self.application_number = generate_reference("IA", 10)
        super().save(*args, **kwargs)

    @property
    def is_editable(self):
        return self.status in {
            self.Status.DRAFT,
            self.Status.INFORMATION_REQUIRED,
            self.Status.REJECTED,
        }

    @property
    def is_approved(self):
        return self.status == self.Status.APPROVED

    @property
    def license_is_expired(self):
        return bool(self.license_expiry_date and self.license_expiry_date < timezone.now().date())

    def __str__(self):
        return f"{self.application_number} - {self.company_name}"


class InsurerDocument(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending Review"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"
        REPLACEMENT_REQUIRED = "replacement_required", "Replacement Required"
        REPLACED = "replaced", "Replaced"

    class DocumentType(models.TextChoices):
        CERTIFICATE_OF_INCORPORATION = "certificate_of_incorporation", "Certificate of Incorporation"
        IRA_LICENSE = "ira_license", "Regulatory / IRA Licence"
        TAX_COMPLIANCE = "tax_compliance", "Tax Compliance Certificate"
        CR12 = "cr12", "CR12 / Directors Extract"
        AUDITED_FINANCIALS = "audited_financials", "Audited Financial Statements"
        PROFESSIONAL_INDEMNITY = "professional_indemnity", "Professional Indemnity"
        REPRESENTATIVE_ID = "representative_id", "Authorised Representative ID"
        BOARD_RESOLUTION = "board_resolution", "Board Resolution"
        OTHER = "other", "Other Supporting Document"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    application = models.ForeignKey(
        InsurerApplication, on_delete=models.CASCADE, related_name="documents"
    )
    document_type = models.CharField(max_length=40, choices=DocumentType.choices)
    file = models.FileField(upload_to="insurer-applications/documents/")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    notes = models.TextField(blank=True)
    expires_at = models.DateField(null=True, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="uploaded_insurer_documents",
    )
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="verified_insurer_documents",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    replaces = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="replacements"
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.application.application_number} - {self.get_document_type_display()}"


class InsurerDocumentHistory(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(InsurerDocument, on_delete=models.CASCADE, related_name="history")
    action = models.CharField(max_length=40, db_index=True)
    from_status = models.CharField(max_length=30, blank=True)
    to_status = models.CharField(max_length=30, blank=True)
    reason = models.TextField(blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )

    class Meta:
        ordering = ["-created_at"]


class Insurer(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.OneToOneField(Organization, on_delete=models.CASCADE, related_name="insurer_profile")
    display_name = models.CharField(max_length=255)
    license_number = models.CharField(max_length=100, blank=True)
    license_expiry_date = models.DateField(null=True, blank=True)
    description = models.TextField(blank=True)
    rating = models.DecimalField(max_digits=3, decimal_places=2, default=Decimal("4.00"))
    claims_payout_ratio = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["display_name"]

    def __str__(self):
        return self.display_name

    @property
    def is_verified(self):
        return self.organization.status == Organization.Status.VERIFIED

    @property
    def license_is_expired(self):
        return bool(self.license_expiry_date and self.license_expiry_date < timezone.now().date())

    @property
    def is_marketplace_visible(self):
        return bool(
            self.is_active
            and self.organization.status == Organization.Status.VERIFIED
            and not self.license_is_expired
        )


class InsurerCategoryAuthorisation(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        SUSPENDED = "suspended", "Suspended"
        EXPIRED = "expired", "Expired"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    insurer = models.ForeignKey(Insurer, on_delete=models.CASCADE, related_name="category_authorisations")
    category = models.ForeignKey(InsuranceCategory, on_delete=models.PROTECT, related_name="insurer_authorisations")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    regulator_reference = models.CharField(max_length=120, blank=True)
    effective_from = models.DateField(null=True, blank=True)
    expires_at = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="approved_category_authorisations",
    )
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["category__display_order", "category__name"]
        constraints = [
            models.UniqueConstraint(fields=["insurer", "category"], name="unique_insurer_category_authorisation")
        ]

    @property
    def is_valid(self):
        today = timezone.now().date()
        return bool(
            self.status == self.Status.APPROVED
            and (self.effective_from is None or self.effective_from <= today)
            and (self.expires_at is None or self.expires_at >= today)
        )

    def __str__(self):
        return f"{self.insurer.display_name} - {self.category.name}: {self.status}"


class InsurerStatusHistory(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    application = models.ForeignKey(
        InsurerApplication, on_delete=models.CASCADE, related_name="status_history"
    )
    from_status = models.CharField(max_length=30, blank=True)
    to_status = models.CharField(max_length=30)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.application.application_number}: {self.from_status} -> {self.to_status}"


class Product(TimeStampedModel, SoftDeleteModel):
    class Category(models.TextChoices):
        COMPREHENSIVE = "comprehensive", "Comprehensive"
        THIRD_PARTY = "third_party", "Third Party Only"
        THIRD_PARTY_FIRE_THEFT = "third_party_fire_theft", "Third Party, Fire & Theft"
        COMMERCIAL = "commercial", "Commercial Motor"
        MOTORCYCLE = "motorcycle", "Motorcycle"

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

    class PricingMode(models.TextChoices):
        CALCULATED = "calculated", "Calculated premium"
        REQUEST_QUOTE = "request_quote", "Quotation required"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    insurer = models.ForeignKey(Insurer, on_delete=models.CASCADE, related_name="products")
    line = models.ForeignKey(
        InsuranceCategory, null=True, blank=True, on_delete=models.PROTECT, related_name="products"
    )
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=60)
    category = models.CharField(max_length=40, choices=Category.choices, blank=True, db_index=True)
    status = models.CharField(
        max_length=30, choices=Status.choices, default=Status.PUBLISHED, db_index=True
    )
    pricing_mode = models.CharField(
        max_length=20, choices=PricingMode.choices, default=PricingMode.CALCULATED
    )
    description = models.TextField(blank=True)
    base_premium_rate = models.DecimalField(
        max_digits=7, decimal_places=4, default=Decimal("5.0000"),
        help_text="Percentage of sum insured used as base premium.",
    )
    minimum_premium = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("5000.00"))
    excess_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("10000.00"))
    min_vehicle_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    max_vehicle_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("100000000.00"))
    min_vehicle_year = models.PositiveIntegerField(default=1990)
    benefits = models.JSONField(default=list, blank=True)
    exclusions = models.JSONField(default=list, blank=True)
    terms = models.TextField(blank=True)
    eligibility = models.TextField(blank=True)
    category_details = models.JSONField(default=dict, blank=True)
    documents_required = models.JSONField(default=list, blank=True)
    is_featured = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True, db_index=True)
    version = models.PositiveIntegerField(default=1)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="approved_products",
    )

    class Meta:
        ordering = ["insurer__display_name", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["insurer", "code"],
                condition=models.Q(deleted_at__isnull=True),
                name="unique_active_product_code_per_insurer",
            )
        ]

    def __str__(self):
        return f"{self.insurer.display_name} - {self.name}"

    @property
    def has_valid_authorisation(self):
        if not self.line_id:
            return False
        auth = self.insurer.category_authorisations.filter(category_id=self.line_id).first()
        return bool(auth and auth.is_valid)

    @property
    def is_marketplace_visible(self):
        today = timezone.now().date()
        if not (
            self.is_active
            and self.status == self.Status.PUBLISHED
            and self.insurer.is_marketplace_visible
        ):
            return False
        if self.effective_from and self.effective_from > today:
            return False
        if self.effective_to and self.effective_to < today:
            return False
        return self.has_valid_authorisation

    def supports_vehicle(self, vehicle, sum_insured=None):
        value = sum_insured or vehicle.estimated_value
        return (
            self.is_active
            and self.is_marketplace_visible
            and self.min_vehicle_value <= value <= self.max_vehicle_value
            and vehicle.manufacturing_year >= self.min_vehicle_year
        )

    def snapshot(self):
        return {
            "name": self.name,
            "code": self.code,
            "line": self.line.slug if self.line_id else "",
            "category": self.category,
            "pricing_mode": self.pricing_mode,
            "description": self.description,
            "base_premium_rate": str(self.base_premium_rate),
            "minimum_premium": str(self.minimum_premium),
            "excess_amount": str(self.excess_amount),
            "benefits": self.benefits,
            "exclusions": self.exclusions,
            "terms": self.terms,
            "eligibility": self.eligibility,
            "category_details": self.category_details,
            "documents_required": self.documents_required,
            "effective_from": self.effective_from.isoformat() if self.effective_from else None,
            "effective_to": self.effective_to.isoformat() if self.effective_to else None,
        }


class ProductVersion(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="versions")
    version_number = models.PositiveIntegerField()
    status = models.CharField(max_length=30, choices=Product.Status.choices)
    snapshot = models.JSONField(default=dict)
    change_summary = models.CharField(max_length=255, blank=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="product_versions",
    )

    class Meta:
        ordering = ["-version_number"]
        constraints = [
            models.UniqueConstraint(fields=["product", "version_number"], name="unique_product_version")
        ]

    def __str__(self):
        return f"{self.product.name} v{self.version_number}"


class ProductDeal(TimeStampedModel):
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

    class DiscountType(models.TextChoices):
        PERCENTAGE = "percentage", "Percentage"
        FIXED = "fixed", "Fixed amount"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    insurer = models.ForeignKey(Insurer, on_delete=models.CASCADE, related_name="deals")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="deals")
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    discount_type = models.CharField(max_length=20, choices=DiscountType.choices)
    discount_value = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT, db_index=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="created_product_deals",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="approved_product_deals",
    )

    class Meta:
        ordering = ["-created_at"]

    @property
    def is_live(self):
        now = timezone.now()
        return bool(
            self.status == self.Status.PUBLISHED
            and self.starts_at <= now <= self.ends_at
            and self.product.is_marketplace_visible
        )

    def __str__(self):
        return f"{self.product.name} - {self.title}"


class ProductDealStatusHistory(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    deal = models.ForeignKey(ProductDeal, on_delete=models.CASCADE, related_name="status_history")
    from_status = models.CharField(max_length=30, blank=True)
    to_status = models.CharField(max_length=30)
    reason = models.TextField(blank=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )

    class Meta:
        ordering = ["-created_at"]


class CoverageOption(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="coverage_options")
    name = models.CharField(max_length=150)
    description = models.CharField(max_length=255, blank=True)
    premium_rate = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal("0.0000"))
    limit_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    is_default = models.BooleanField(default=False)

    class Meta:
        ordering = ["product", "name"]

    def __str__(self):
        return f"{self.product.name} - {self.name}"


class CategoryInterest(TimeStampedModel):
    class Status(models.TextChoices):
        RECEIVED = "received", "Received"
        CONTACTED = "contacted", "Contacted"
        CLOSED = "closed", "Closed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="category_interests")
    category = models.ForeignKey(InsuranceCategory, on_delete=models.PROTECT, related_name="interests")
    details = models.JSONField(default=dict, blank=True)
    message = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RECEIVED, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "category interests"

    def __str__(self):
        return f"{self.customer} - {self.category}"


class QuotationRequest(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        UNDER_REVIEW = "under_review", "Under Review"
        MORE_INFO = "more_info", "More Information Required"
        QUOTED = "quoted", "Quotes Received"
        SELECTED = "selected", "Quotation Selected"
        CONVERTED = "converted", "Converted to Application"
        REJECTED = "rejected", "Rejected"
        EXPIRED = "expired", "Expired"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request_number = models.CharField(max_length=30, unique=True, db_index=True)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="quotation_requests")
    vehicle = models.ForeignKey("vehicles.Vehicle", on_delete=models.CASCADE, related_name="quotation_requests")
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL, related_name="quotation_requests")
    insurer = models.ForeignKey(
        Insurer, null=True, blank=True, on_delete=models.SET_NULL, related_name="directed_quotation_requests",
        help_text="Target insurer for dealer-originated requests. Blank means open marketplace.",
    )
    coverage_type = models.CharField(max_length=40, choices=Product.Category.choices)
    sum_insured = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal("1"))])
    desired_start_date = models.DateField()
    notes = models.TextField(blank=True)
    dealership = models.ForeignKey(
        "organizations.Organization", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dealer_quotation_requests",
    )
    dealership_branch = models.ForeignKey(
        "business_network.DealerBranch", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="quotation_requests",
    )
    partnership = models.ForeignKey(
        "business_network.Partnership", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="quotation_requests",
    )
    consent = models.ForeignKey(
        "business_network.CustomerConsent", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="quotation_requests",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    insurer_notes = models.TextField(blank=True)
    clarification_note = models.TextField(blank=True)
    clarification_requested_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="reviewed_quotation_requests",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.request_number

    @property
    def is_expired(self):
        return self.expires_at <= timezone.now()


class Quotation(TimeStampedModel):
    class Status(models.TextChoices):
        RECEIVED = "received", "Received"
        MORE_INFO = "more_info", "More Information Required"
        SELECTED = "selected", "Selected"
        REJECTED = "rejected", "Rejected"
        EXPIRED = "expired", "Expired"

    class Source(models.TextChoices):
        INTERNAL = "internal", "Platform Engine (insurer published rates)"
        PROVIDER_API = "provider_api", "Provider API"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quotation_number = models.CharField(max_length=30, unique=True, db_index=True)
    request = models.ForeignKey(QuotationRequest, on_delete=models.CASCADE, related_name="quotations")
    insurer = models.ForeignKey(Insurer, on_delete=models.CASCADE, related_name="quotations")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="quotations")
    sum_insured = models.DecimalField(max_digits=14, decimal_places=2)
    premium = models.DecimalField(max_digits=14, decimal_places=2)
    taxes = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    fees = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    other_charges = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    excess_amount = models.DecimalField(max_digits=12, decimal_places=2)
    benefits = models.JSONField(default=list, blank=True)
    exclusions = models.JSONField(default=list, blank=True)
    coverage_limits = models.JSONField(default=dict, blank=True)
    deductibles = models.JSONField(default=dict, blank=True)
    terms = models.TextField(blank=True)
    valid_until = models.DateTimeField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RECEIVED, db_index=True)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.INTERNAL)
    provider_reference = models.CharField(max_length=120, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["premium"]
        constraints = [
            models.UniqueConstraint(fields=["request", "insurer", "product"], name="unique_quote_per_product")
        ]

    def __str__(self):
        return self.quotation_number

    @property
    def total_payable(self):
        return self.premium + self.taxes + self.fees + self.other_charges


class Application(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under Review"
        MORE_INFO = "more_info", "Additional Information Required"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"
        POLICY_ISSUED = "policy_issued", "Policy Issued"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    application_number = models.CharField(max_length=30, unique=True, db_index=True)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="insurance_applications")
    quotation = models.OneToOneField(Quotation, on_delete=models.PROTECT, related_name="application")
    vehicle = models.ForeignKey("vehicles.Vehicle", on_delete=models.PROTECT, related_name="insurance_applications")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    agent = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="agent_applications"
    )
    dealership = models.ForeignKey(
        "organizations.Organization", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dealer_applications",
    )
    dealership_branch = models.ForeignKey(
        "business_network.DealerBranch", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="applications",
    )
    partnership = models.ForeignKey(
        "business_network.Partnership", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="applications",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_applications"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)
    provider_reference = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.application_number

    @property
    def insurer(self):
        return self.quotation.insurer


class Policy(TimeStampedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        EXPIRED = "expired", "Expired"
        CANCELLED = "cancelled", "Cancelled"
        LAPSED = "lapsed", "Lapsed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    policy_number = models.CharField(max_length=40, unique=True, db_index=True)
    application = models.OneToOneField(Application, on_delete=models.PROTECT, related_name="policy")
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="policies")
    insurer = models.ForeignKey(Insurer, on_delete=models.PROTECT, related_name="policies")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="policies")
    vehicle = models.ForeignKey("vehicles.Vehicle", on_delete=models.PROTECT, related_name="policies")
    start_date = models.DateField()
    end_date = models.DateField()
    premium = models.DecimalField(max_digits=14, decimal_places=2)
    sum_insured = models.DecimalField(max_digits=14, decimal_places=2)
    excess_amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    issued_at = models.DateTimeField(default=timezone.now)
    provider_reference = models.CharField(max_length=120, blank=True)
    certificate = models.FileField(upload_to="policies/certificates/", null=True, blank=True)
    renewal_reminder_sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.policy_number

    @property
    def is_active(self):
        today = timezone.now().date()
        return self.status == self.Status.ACTIVE and self.start_date <= today <= self.end_date
