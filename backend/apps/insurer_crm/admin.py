from django.contrib import admin

from .models import (
    ApplicationAssignment,
    ApplicationAssignmentHistory,
    ApplicationDocumentRequest,
    ApplicationStatusHistory,
    CommunicationEvent,
    CustomerNote,
)


@admin.register(ApplicationAssignment)
class ApplicationAssignmentAdmin(admin.ModelAdmin):
    list_display = ["application", "insurer", "assigned_to", "assigned_by", "assigned_at", "is_active"]
    list_filter = ["is_active", "insurer"]
    search_fields = ["application__application_number", "assigned_to__email"]


@admin.register(ApplicationAssignmentHistory)
class ApplicationAssignmentHistoryAdmin(admin.ModelAdmin):
    list_display = ["application", "action", "from_assignee", "to_assignee", "actor", "occurred_at"]
    list_filter = ["action", "insurer"]
    search_fields = ["application__application_number"]


@admin.register(ApplicationStatusHistory)
class ApplicationStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ["application", "from_status", "to_status", "actor", "occurred_at"]
    list_filter = ["to_status", "insurer"]
    search_fields = ["application__application_number"]


@admin.register(ApplicationDocumentRequest)
class ApplicationDocumentRequestAdmin(admin.ModelAdmin):
    list_display = ["application", "name", "customer", "status", "due_at", "created_at"]
    list_filter = ["status", "insurer"]
    search_fields = ["application__application_number", "name", "customer__email"]


@admin.register(CustomerNote)
class CustomerNoteAdmin(admin.ModelAdmin):
    list_display = ["customer", "application", "author", "visibility", "created_at"]
    list_filter = ["visibility", "insurer"]
    search_fields = ["customer__email", "application__application_number"]


@admin.register(CommunicationEvent)
class CommunicationEventAdmin(admin.ModelAdmin):
    list_display = ["customer", "application", "event", "channel", "subject", "created_at"]
    list_filter = ["channel", "event", "insurer"]
    search_fields = ["customer__email", "application__application_number", "subject"]
