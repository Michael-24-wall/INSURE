import ipaddress
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)


def generate_reference(prefix: str, length: int = 8) -> str:
    stamp = timezone.now().strftime("%y%m%d")
    rand = secrets.token_hex(length // 2).upper()
    return f"{prefix}-{stamp}-{rand}"


def add_days(days: int):
    return timezone.now() + timedelta(days=days)


def _parsed_ip(value):
    try:
        return ipaddress.ip_address((value or "").strip())
    except ValueError:
        return None


def _is_trusted_proxy(remote, cidrs):
    address = _parsed_ip(remote)
    if address is None:
        return False
    for cidr in cidrs or []:
        try:
            if address in ipaddress.ip_network(str(cidr), strict=False):
                return True
        except ValueError:
            continue
    return False


def client_ip(request):
    remote = request.META.get("REMOTE_ADDR", "")
    if _is_trusted_proxy(remote, getattr(settings, "TRUSTED_PROXY_CIDRS", [])):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        for value in [item.strip() for item in forwarded.split(",") if item.strip()]:
            if _parsed_ip(value):
                return value
    return remote


def mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 4:
        return "*" * len(value)
    return value[:2] + "*" * (len(value) - 4) + value[-2:]


def safe_enqueue(task, *args, **kwargs):
    """Queue a Celery task without ever raising (best-effort dispatch).

    A broker outage must never break the synchronous request path.
    """
    try:
        return task.delay(*args, **kwargs)
    except Exception:
        logger.exception("Failed to enqueue task %s", getattr(task, "name", task))
        return None
