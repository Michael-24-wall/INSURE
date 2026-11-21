from django.apps import AppConfig


class InsurerCrmConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.insurer_crm"
    label = "insurer_crm"
    verbose_name = "Insurer CRM"

    def ready(self):
        from . import signals  # noqa: F401
