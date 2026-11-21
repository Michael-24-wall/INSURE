from django.apps import AppConfig


class CustomerAttributionConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.customer_attribution"
    verbose_name = "Customer attribution and broker referrals"
