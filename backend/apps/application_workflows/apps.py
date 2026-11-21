from django.apps import AppConfig


class ApplicationWorkflowsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.application_workflows"
    label = "application_workflows"
    verbose_name = "Application Workflows"

    def ready(self):
        from . import signals
