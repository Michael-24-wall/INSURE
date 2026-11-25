from django.contrib import admin

from .models import Commission, InsurerPaymentSetting, Payment, Refund, Transaction


class TransactionInline(admin.TabularInline):
    model = Transaction
    extra = 0
    readonly_fields = ("reference", "raw_response", "created_at")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("reference", "user", "purpose", "amount", "method", "status", "verified_at", "created_at")
    list_filter = ("status", "method", "purpose")
    search_fields = ("reference", "provider_reference", "user__email", "receipt_number")
    inlines = [TransactionInline]


@admin.register(InsurerPaymentSetting)
class InsurerPaymentSettingAdmin(admin.ModelAdmin):
    list_display = ("insurer", "method", "status", "enabled", "currency", "allowlist_documented", "verified_at")
    list_filter = ("method", "status", "enabled", "currency")
    search_fields = ("insurer__display_name", "paybill", "bank", "account")
    readonly_fields = ("verified_at", "created_at", "updated_at")


admin.site.register(Refund)
admin.site.register(Commission)
admin.site.register(Transaction)
