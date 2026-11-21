from django.contrib import admin

from .models import (
    UnderwritingAssessment,
    UnderwritingAssessmentModule,
    UnderwritingAuthority,
    UnderwritingCondition,
    UnderwritingDocumentRequirement,
    UnderwritingEvent,
    UnderwritingRuleSet,
)


@admin.register(UnderwritingRuleSet)
class UnderwritingRuleSetAdmin(admin.ModelAdmin):
    list_display = ("__str__", "category_profile", "version", "status", "approved_at")
    list_filter = ("status", "category_profile")
    search_fields = ("insurer__display_name", "product__name", "category_profile__display_name")


@admin.register(UnderwritingAssessmentModule)
class UnderwritingAssessmentModuleAdmin(admin.ModelAdmin):
    list_display = ("__str__", "category_profile", "version", "active")
    list_filter = ("active", "category_profile")


@admin.register(UnderwritingAuthority)
class UnderwritingAuthorityAdmin(admin.ModelAdmin):
    list_display = ("__str__", "role", "can_review", "can_approve", "can_decline", "active")
    list_filter = ("role", "active")


@admin.register(UnderwritingAssessment)
class UnderwritingAssessmentAdmin(admin.ModelAdmin):
    list_display = ("reference", "customer", "insurer", "product", "status", "decision", "created_at")
    list_filter = ("status", "decision", "category_profile")
    search_fields = ("reference", "customer__email", "product__name", "insurer__display_name")
    readonly_fields = ("input_snapshot", "product_snapshot", "questionnaire_snapshot", "module_snapshot", "rule_snapshot")


admin.site.register(UnderwritingEvent)
admin.site.register(UnderwritingDocumentRequirement)
admin.site.register(UnderwritingCondition)
