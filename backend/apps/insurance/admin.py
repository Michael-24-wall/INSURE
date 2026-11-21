from django.contrib import admin

from .models import (
    Application,
    CategoryInterest,
    CoverageOption,
    InsuranceCategory,
    Insurer,
    InsurerApplication,
    InsurerCategoryAuthorisation,
    InsurerDocument,
    Policy,
    Product,
    ProductDeal,
    ProductVersion,
    Quotation,
    QuotationRequest,
)


class CoverageInline(admin.TabularInline):
    model = CoverageOption
    extra = 0


class InsurerDocumentInline(admin.TabularInline):
    model = InsurerDocument
    extra = 0


@admin.register(InsuranceCategory)
class InsuranceCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "status", "display_order", "is_active")
    list_filter = ("status", "is_active")
    search_fields = ("name", "slug", "tagline")


@admin.register(CategoryInterest)
class CategoryInterestAdmin(admin.ModelAdmin):
    list_display = ("category", "customer", "status", "created_at")
    list_filter = ("status", "category")
    search_fields = ("customer__email", "category__name", "message")


@admin.register(InsurerApplication)
class InsurerApplicationAdmin(admin.ModelAdmin):
    list_display = ("application_number", "company_name", "status", "license_number", "license_expiry_date", "created_at")
    list_filter = ("status", "regulator_jurisdiction", "interested_categories")
    search_fields = ("application_number", "company_name", "registration_number", "license_number")
    inlines = [InsurerDocumentInline]
    filter_horizontal = ("interested_categories",)


@admin.register(InsurerDocument)
class InsurerDocumentAdmin(admin.ModelAdmin):
    list_display = ("application", "document_type", "status", "verified_by", "created_at")
    list_filter = ("status", "document_type")
    search_fields = ("application__application_number", "application__company_name")


@admin.register(Insurer)
class InsurerAdmin(admin.ModelAdmin):
    list_display = ("display_name", "organization", "license_number", "license_expiry_date", "is_active", "rating")
    list_filter = ("is_active",)
    search_fields = ("display_name", "license_number", "organization__name")


@admin.register(InsurerCategoryAuthorisation)
class InsurerCategoryAuthorisationAdmin(admin.ModelAdmin):
    list_display = ("insurer", "category", "status", "effective_from", "expires_at")
    list_filter = ("status", "category")
    search_fields = ("insurer__display_name", "category__name", "regulator_reference")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "insurer", "line", "category", "status", "pricing_mode", "is_active", "version")
    list_filter = ("line", "category", "status", "pricing_mode", "is_active", "insurer")
    search_fields = ("name", "code", "insurer__display_name")
    inlines = [CoverageInline]


@admin.register(ProductVersion)
class ProductVersionAdmin(admin.ModelAdmin):
    list_display = ("product", "version_number", "status", "change_summary", "created_at")
    list_filter = ("status",)
    search_fields = ("product__name", "change_summary")


@admin.register(ProductDeal)
class ProductDealAdmin(admin.ModelAdmin):
    list_display = ("title", "product", "insurer", "status", "starts_at", "ends_at")
    list_filter = ("status", "discount_type", "insurer")
    search_fields = ("title", "product__name", "insurer__display_name")


@admin.register(QuotationRequest)
class QuotationRequestAdmin(admin.ModelAdmin):
    list_display = ("request_number", "customer", "vehicle", "coverage_type", "status", "created_at")
    list_filter = ("status", "coverage_type")
    search_fields = ("request_number", "customer__email", "vehicle__registration_number")


@admin.register(Quotation)
class QuotationAdmin(admin.ModelAdmin):
    list_display = ("quotation_number", "request", "insurer", "premium", "status", "source")
    list_filter = ("status", "source", "insurer")
    search_fields = ("quotation_number", "request__request_number")


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("application_number", "customer", "vehicle", "status", "submitted_at")
    list_filter = ("status",)
    search_fields = ("application_number", "customer__email", "vehicle__registration_number")


@admin.register(Policy)
class PolicyAdmin(admin.ModelAdmin):
    list_display = ("policy_number", "customer", "insurer", "product", "status", "start_date", "end_date", "premium")
    list_filter = ("status", "insurer", "product")
    search_fields = ("policy_number", "customer__email", "vehicle__registration_number")
