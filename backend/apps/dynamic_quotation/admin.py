from django.contrib import admin

from .models import (
    DynamicApplication,
    DynamicQuotation,
    EligibilityRuleSet,
    PremiumCalculation,
    PricingConfiguration,
    QuotationDocument,
    QuotationEvent,
    QuestionnaireSchema,
    SensitiveDataConsent,
    SensitiveQuotationAnswer,
)


@admin.register(QuestionnaireSchema)
class QuestionnaireSchemaAdmin(admin.ModelAdmin):
    list_display = ("__str__", "category_profile", "version", "status", "approved_at")
    list_filter = ("status", "category_profile")
    search_fields = ("insurer__display_name", "product__name", "category_profile__display_name")


@admin.register(PricingConfiguration)
class PricingConfigurationAdmin(admin.ModelAdmin):
    list_display = ("__str__", "category_profile", "version", "status", "approved_at")
    list_filter = ("strategy", "status", "category_profile")
    search_fields = ("insurer__display_name", "product__name")


@admin.register(EligibilityRuleSet)
class EligibilityRuleSetAdmin(admin.ModelAdmin):
    list_display = ("__str__", "category_profile", "version", "status", "approved_at")
    list_filter = ("status", "category_profile")
    search_fields = ("insurer__display_name", "product__name")


@admin.register(DynamicQuotation)
class DynamicQuotationAdmin(admin.ModelAdmin):
    list_display = ("reference", "customer", "insurer", "product", "status", "pricing_status", "created_at")
    list_filter = ("status", "pricing_status", "eligibility_result", "category_profile")
    search_fields = ("reference", "customer__email", "product__name", "insurer__display_name")
    readonly_fields = ("answers", "questionnaire_snapshot", "product_snapshot", "attribution_snapshot")


@admin.register(SensitiveDataConsent)
class SensitiveDataConsentAdmin(admin.ModelAdmin):
    list_display = ("quotation", "version", "granted_at", "withdrawn_at")
    search_fields = ("quotation__reference",)


@admin.register(SensitiveQuotationAnswer)
class SensitiveQuotationAnswerAdmin(admin.ModelAdmin):
    list_display = ("quotation", "question_key", "data_category")
    search_fields = ("quotation__reference", "question_key")
    readonly_fields = ("answer",)


admin.site.register(PremiumCalculation)
admin.site.register(QuotationEvent)
admin.site.register(QuotationDocument)
admin.site.register(DynamicApplication)
