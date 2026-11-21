from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.dynamic_quotation.models import DynamicApplication


@receiver(post_save, sender=DynamicApplication, dispatch_uid="application_workflows_create_workflow")
def create_workflow_for_application(sender, instance, created, raw, **kwargs):
    if created and not raw:
        from .services import ensure_workflow

        ensure_workflow(instance)
