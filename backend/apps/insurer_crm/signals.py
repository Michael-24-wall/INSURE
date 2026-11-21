from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.organizations.models import Membership

from .services import deactivate_assignments_for_membership


@receiver(post_save, sender=Membership)
def release_assignments_for_inactive_membership(sender, instance, **kwargs):
    deactivate_assignments_for_membership(instance)
