from django.contrib import admin

from .models import (
    AttributionChangeRequest,
    AttributionHistory,
    BrokerReferralCode,
    CustomerAttribution,
    CustomerReferral,
    ReferralValidationAttempt,
    WorkflowAttribution,
)


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(BrokerReferralCode)
class BrokerReferralCodeAdmin(ReadOnlyAdmin):
    list_display = ("reference", "broker", "insurer", "status", "expires_at", "last_used_at", "created_at")
    list_filter = ("status", "insurer")
    search_fields = ("reference", "code", "broker__display_name", "insurer__display_name")


@admin.register(CustomerReferral)
class CustomerReferralAdmin(ReadOnlyAdmin):
    list_display = ("reference", "customer", "broker", "insurer", "source", "status", "attributed_at")
    list_filter = ("status", "source")
    search_fields = ("reference", "customer__email", "broker__display_name")


@admin.register(CustomerAttribution)
class CustomerAttributionAdmin(ReadOnlyAdmin):
    list_display = ("reference", "customer", "broker", "insurer", "source", "status", "attributed_at")
    list_filter = ("status", "source")
    search_fields = ("reference", "customer__email", "broker__display_name")


@admin.register(AttributionChangeRequest)
class AttributionChangeRequestAdmin(ReadOnlyAdmin):
    list_display = ("reference", "customer", "action", "status", "customer_confirmed", "reviewed_at")
    list_filter = ("status", "action")
    search_fields = ("reference", "customer__email")


@admin.register(WorkflowAttribution)
class WorkflowAttributionAdmin(ReadOnlyAdmin):
    list_display = ("customer", "insurer", "broker", "source", "referral_source", "attributed_at")
    list_filter = ("source", "referral_source")
    search_fields = ("customer__email", "broker__display_name")


@admin.register(ReferralValidationAttempt)
class ReferralValidationAttemptAdmin(ReadOnlyAdmin):
    list_display = ("code_fingerprint", "reason", "endpoint", "created_at")
    list_filter = ("reason", "endpoint")
    search_fields = ("code_fingerprint",)


admin.site.register(AttributionHistory, ReadOnlyAdmin)
