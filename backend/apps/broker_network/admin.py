from django.contrib import admin

from .models import (
    BrokerApplication,
    BrokerApplicationHistory,
    BrokerDocument,
    BrokerProfile,
    InsurerBrokerAppointment,
    InsurerBrokerAppointmentHistory,
)


@admin.register(BrokerProfile)
class BrokerProfileAdmin(admin.ModelAdmin):
    list_display = ("broker_number", "display_name", "broker_type", "status", "license_number", "created_at")
    list_filter = ("broker_type", "status")
    search_fields = ("broker_number", "display_name", "license_number", "user__email")


@admin.register(BrokerDocument)
class BrokerDocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "broker", "document_type", "status", "created_at")
    list_filter = ("document_type", "status")
    search_fields = ("title", "original_name", "broker__display_name")


@admin.register(BrokerApplication)
class BrokerApplicationAdmin(admin.ModelAdmin):
    list_display = ("application_number", "broker", "insurer", "status", "submitted_at", "created_at")
    list_filter = ("status",)
    search_fields = ("application_number", "broker__display_name", "insurer__display_name")


@admin.register(InsurerBrokerAppointment)
class InsurerBrokerAppointmentAdmin(admin.ModelAdmin):
    list_display = (
        "appointment_number",
        "broker",
        "insurer",
        "status",
        "effective_from",
        "expires_at",
        "created_at",
    )
    list_filter = ("status",)
    search_fields = ("appointment_number", "broker__display_name", "insurer__display_name")


admin.site.register(BrokerApplicationHistory)
admin.site.register(InsurerBrokerAppointmentHistory)
