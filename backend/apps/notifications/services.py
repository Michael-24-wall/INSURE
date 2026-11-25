from .channels import get_channels
from .models import NotificationDelivery, NotificationPreference


def _record_delivery(user, notification, channel, delivery_status, provider_reference="", error=""):
    return NotificationDelivery.objects.create(
        user=user,
        notification=notification,
        channel=channel,
        status=delivery_status,
        provider_reference=provider_reference,
        error=error,
    )


def notify(user, title, message, category="system", link=""):
    if user is None:
        return None
    preference, _ = NotificationPreference.objects.get_or_create(user=user)
    result = None
    outcomes = []
    for channel in get_channels():
        name = channel.name
        if name == "email" and not preference.email:
            outcomes.append(
                (name, NotificationDelivery.Status.SKIPPED, "", "Email notifications are disabled.")
            )
            continue
        if name == "sms" and not preference.sms:
            outcomes.append(
                (name, NotificationDelivery.Status.SKIPPED, "", "SMS notifications are disabled.")
            )
            continue
        sent = channel.send(user, title, message, category, link)
        if name == "in_app":
            result = sent
            outcomes.append(
                (
                    name,
                    NotificationDelivery.Status.SENT if sent else NotificationDelivery.Status.SKIPPED,
                    "",
                    "" if sent else "In-app notification was not created.",
                )
            )
        elif name == "email":
            outcomes.append(
                (
                    name,
                    NotificationDelivery.Status.PENDING if sent else NotificationDelivery.Status.FAILED,
                    str(getattr(sent, "id", "") or ""),
                    "" if sent else "Email notification could not be queued.",
                )
            )
        else:
            outcomes.append(
                (name, NotificationDelivery.Status.SKIPPED, "", "SMS provider is not configured.")
            )
    for name, delivery_status, provider_reference, error in outcomes:
        _record_delivery(user, result, name, delivery_status, provider_reference, error)
    return result


def notify_many(users, title, message, category="system", link=""):
    return [notify(u, title, message, category, link) for u in users if u]
