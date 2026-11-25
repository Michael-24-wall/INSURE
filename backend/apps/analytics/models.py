import uuid

from django.conf import settings
from django.db import models


class MarketplaceEvent(models.Model):
    class EventType(models.TextChoices):
        PRODUCT_VIEW = "product_view", "Public product view"
        DEAL_VIEW = "deal_view", "Public deal view"
        INSURER_VIEW = "insurer_view", "Public insurer profile view"
        ENQUIRY = "enquiry", "Insurance line enquiry"
        QUOTE_REQUEST = "quote_request", "Quote request"
        APPLICATION_SUBMITTED = "application_submitted", "Application submitted"
        CONVERSION = "conversion", "Verified conversion"
        CONTENT_VIEW = "content_view", "Broker content view"
        CONTENT_SAVE = "content_save", "Broker content saved by customer"
        CONTENT_FOLLOW = "content_follow", "Broker publisher followed by customer"
        CONTENT_ENQUIRY = "content_enquiry", "Broker content enquiry"
        CONTENT_REPORT = "content_report", "Broker content report"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_type = models.CharField(max_length=40, choices=EventType.choices, db_index=True)
    product = models.ForeignKey(
        "insurance.Product", null=True, blank=True, on_delete=models.SET_NULL, related_name="marketplace_events"
    )
    deal = models.ForeignKey(
        "insurance.ProductDeal", null=True, blank=True, on_delete=models.SET_NULL, related_name="marketplace_events"
    )
    insurer = models.ForeignKey(
        "insurance.Insurer", null=True, blank=True, on_delete=models.SET_NULL, related_name="marketplace_events"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="marketplace_events"
    )
    subject_hash = models.CharField(max_length=64, blank=True, db_index=True)
    target_type = models.CharField(max_length=60, blank=True, db_index=True)
    target_id = models.CharField(max_length=64, blank=True, db_index=True)
    publisher_type = models.CharField(max_length=60, blank=True)
    publisher_id = models.CharField(max_length=64, blank=True)
    dedupe_key = models.CharField(max_length=255, unique=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["event_type", "created_at"], name="analytics_event_type_time_idx"),
            models.Index(fields=["insurer", "created_at"], name="analytics_insurer_time_idx"),
            models.Index(fields=["product", "created_at"], name="analytics_product_time_idx"),
            models.Index(fields=["target_type", "target_id", "created_at"], name="analytics_target_time_idx"),
            models.Index(fields=["publisher_type", "publisher_id", "created_at"], name="analytics_publisher_idx"),
        ]

    def __str__(self):
        return f"{self.event_type}: {self.dedupe_key}"
