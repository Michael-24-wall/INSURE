from django.contrib import admin

from .models import DamageRecord, Inspection, MultilineAssessment


class DamageInline(admin.TabularInline):
    model = DamageRecord
    extra = 0


@admin.register(Inspection)
class InspectionAdmin(admin.ModelAdmin):
    list_display = ("inspection_number", "vehicle", "inspection_type", "status", "inspector", "scheduled_at")
    list_filter = ("status", "inspection_type")
    search_fields = ("inspection_number", "vehicle__registration_number", "inspector__email")
    inlines = [DamageInline]


admin.site.register(DamageRecord)


@admin.register(MultilineAssessment)
class MultilineAssessmentAdmin(admin.ModelAdmin):
    list_display = ("assessment_number", "category_code", "status", "inspector", "recommendation", "scheduled_at")
    list_filter = ("status", "category_code", "recommendation")
    search_fields = ("assessment_number", "multiline_policy__policy_number", "claim__claim_number")
