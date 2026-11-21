from django.contrib import admin

from .models import (
    CategoryConfiguration,
    CategoryProfile,
    CoverageGroup,
    CoverageItem,
    CoveragePackage,
    EligibilityRequirement,
    InsuranceProduct,
    ProductAddOn,
    ProductConfiguration,
    ProductExclusion,
    ProductModerationEvent,
    ProductVersion,
    RequiredDocument,
)


@admin.register(CategoryProfile)
class CategoryProfileAdmin(admin.ModelAdmin):
    list_display = ("display_name", "stable_code", "active", "publication_available", "updated_at")
    list_filter = ("active", "publication_available")
    search_fields = ("display_name", "stable_code", "description")


@admin.register(CategoryConfiguration)
class CategoryConfigurationAdmin(admin.ModelAdmin):
    list_display = ("category_profile", "schema_version", "status", "approved_at")
    list_filter = ("status", "category_profile")


@admin.register(InsuranceProduct)
class InsuranceProductAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "insurer", "category_profile", "status", "version", "is_active")
    list_filter = ("status", "is_active", "category_profile")
    search_fields = ("name", "code", "description")


admin.site.register(CoverageGroup)
admin.site.register(CoverageItem)
admin.site.register(CoveragePackage)
admin.site.register(ProductExclusion)
admin.site.register(EligibilityRequirement)
admin.site.register(RequiredDocument)
admin.site.register(ProductAddOn)
admin.site.register(ProductConfiguration)
admin.site.register(ProductVersion)
admin.site.register(ProductModerationEvent)
