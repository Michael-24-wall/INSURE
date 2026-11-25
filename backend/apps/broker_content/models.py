import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.common.models import TimeStampedModel


class BrokerContent(TimeStampedModel):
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
        TAKEN_DOWN = "taken_down", "Taken Down"

    class ContentType(models.TextChoices):
        ARTICLE = "article", "Article"
        GUIDE = "guide", "Guide"
        EDUCATIONAL = "educational", "Educational"
        ANNOUNCEMENT = "announcement", "Announcement"
        OFFER_UPDATE = "offer_update", "Offer Update"

    class RiskLevel(models.TextChoices):
        LOW = "low", "Low"
        HIGH = "high", "High"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    broker = models.ForeignKey(
        "broker_network.BrokerProfile", on_delete=models.PROTECT, related_name="content_items"
    )
    slug = models.SlugField(max_length=220, unique=True)
    title = models.CharField(max_length=180)
    summary = models.TextField()
    body = models.TextField()
    content_type = models.CharField(
        max_length=30, choices=ContentType.choices, default=ContentType.ARTICLE, db_index=True
    )
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT, db_index=True)
    is_active = models.BooleanField(default=False, db_index=True)
    insurer = models.ForeignKey(
        "insurance.Insurer", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    product = models.ForeignKey(
        "insurance.Product", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    deal = models.ForeignKey(
        "insurance.ProductDeal", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    catalog_product = models.ForeignKey(
        "product_catalog.InsuranceProduct", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    effective_from = models.DateField(null=True, blank=True, db_index=True)
    effective_to = models.DateField(null=True, blank=True, db_index=True)
    risk_level = models.CharField(
        max_length=10, choices=RiskLevel.choices, default=RiskLevel.LOW, db_index=True
    )
    risk_reasons = models.JSONField(default=list, blank=True)
    version = models.PositiveIntegerField(default=1)
    internal_notes = models.TextField(blank=True)
    rejection_reason = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    taken_down_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "is_active"], name="brokercontent_status_idx"),
            models.Index(fields=["broker", "status"], name="brokercontent_broker_idx"),
            models.Index(fields=["insurer", "status"], name="brokercontent_insurer_idx"),
        ]

    def __str__(self):
        return self.title

    @property
    def is_date_valid(self):
        today = timezone.localdate()
        return bool(
            (self.effective_from is None or self.effective_from <= today)
            and (self.effective_to is None or self.effective_to >= today)
        )

    @property
    def is_public_visible(self):
        return bool(
            self.status == self.Status.PUBLISHED
            and self.is_active
            and self.taken_down_at is None
            and self.is_date_valid
        )

    @property
    def linked_insurer(self):
        if self.insurer_id:
            return self.insurer
        if self.product_id:
            return self.product.insurer
        if self.deal_id:
            return self.deal.insurer
        if self.catalog_product_id:
            return self.catalog_product.insurer
        return None

    @property
    def is_offer_linked(self):
        return bool(self.insurer_id or self.product_id or self.deal_id or self.catalog_product_id)


class BrokerContentVersion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    content = models.ForeignKey(BrokerContent, on_delete=models.CASCADE, related_name="versions")
    version_number = models.PositiveIntegerField()
    status = models.CharField(max_length=30)
    snapshot = models.JSONField(default=dict)
    change_summary = models.TextField(blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["content", "-version_number"]
        unique_together = ("content", "version_number")


class BrokerContentModerationEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    content = models.ForeignKey(BrokerContent, on_delete=models.CASCADE, related_name="moderation_events")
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


class ContentReport(TimeStampedModel):
    class Reason(models.TextChoices):
        MISLEADING = "misleading", "Misleading information"
        PROHIBITED_CLAIM = "prohibited_claim", "Prohibited claim"
        OUTDATED = "outdated", "Outdated information"
        INAPPROPRIATE = "inappropriate", "Inappropriate content"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        UNDER_REVIEW = "under_review", "Under Review"
        DISMISSED = "dismissed", "Dismissed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    content = models.ForeignKey(BrokerContent, on_delete=models.CASCADE, related_name="reports")
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reason = models.CharField(max_length=30, choices=Reason.choices)
    details = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["content", "reporter"],
                condition=Q(reporter__isnull=False),
                name="unique_content_reporter_report",
            )
        ]


class ContentTakedown(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    content = models.ForeignKey(BrokerContent, on_delete=models.CASCADE, related_name="takedowns")
    report = models.ForeignKey(
        ContentReport, null=True, blank=True, on_delete=models.SET_NULL, related_name="takedowns"
    )
    reason = models.TextField()
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class CustomerSavedContent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_broker_content"
    )
    content = models.ForeignKey(BrokerContent, on_delete=models.CASCADE, related_name="saved_by_customers")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        unique_together = ("customer", "content")


class CustomerFollowedPublisher(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="followed_broker_publishers"
    )
    broker = models.ForeignKey(
        "broker_network.BrokerProfile", on_delete=models.CASCADE, related_name="followed_by_customers"
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        unique_together = ("customer", "broker")


class ContentEnquiry(TimeStampedModel):
    class Status(models.TextChoices):
        NEW = "new", "New"
        REVIEWED = "reviewed", "Reviewed"
        CLOSED = "closed", "Closed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="broker_content_enquiries"
    )
    content = models.ForeignKey(BrokerContent, on_delete=models.CASCADE, related_name="enquiries")
    broker = models.ForeignKey(
        "broker_network.BrokerProfile", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    insurer = models.ForeignKey(
        "insurance.Insurer", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    subject = models.CharField(max_length=180, blank=True)
    message = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW, db_index=True)

    class Meta:
        ordering = ["-created_at"]
