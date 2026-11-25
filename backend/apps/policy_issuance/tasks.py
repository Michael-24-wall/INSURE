from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.services import log_action
from apps.notifications.services import notify

from .models import MultilinePolicy
from .renewal_models import MultilineRenewalCase
from .renewal_services import create_renewal_case


@shared_task
def send_multiline_renewal_reminders():
    today = timezone.now().date()
    window_days = int(getattr(settings, "POLICY_RENEWAL_REMINDER_DAYS", 30))
    horizon = today + timedelta(days=window_days)
    policies = (
        MultilinePolicy.objects.filter(
            status=MultilinePolicy.Status.ACTIVE,
            end_date__gte=today,
            end_date__lte=horizon,
        )
        .select_related("customer", "category_profile", "product", "product_version", "application", "workflow")
        .order_by("end_date")
    )
    sent = 0
    for policy in policies:
        with transaction.atomic():
            case = (
                MultilineRenewalCase.objects.select_for_update()
                .filter(source_policy=policy)
                .exclude(status__in=[MultilineRenewalCase.Status.COMPLETED, MultilineRenewalCase.Status.CLOSED])
                .first()
            )
            if case is None:
                try:
                    case = create_renewal_case(policy, context_snapshot={"source": "renewal_reminder"})
                except ValidationError:
                    continue
            if case.reminder_sent_at:
                continue
            notify(
                policy.customer,
                "Multiline policy renewal reminder",
                f"Your {policy.category_profile.display_name} policy {policy.policy_number} expires on "
                f"{policy.end_date}. Review your renewal options.",
                "policy",
                f"/customer/multiline-policies/{policy.id}",
            )
            case.reminder_sent_at = timezone.now()
            case.save(update_fields=["reminder_sent_at", "updated_at"])
            log_action(None, "multiline_renewal_case.reminder_sent", case, changes={"channel": "in_app"})
            sent += 1
    return sent
