"""Celery tasks for out-of-band notification delivery."""
import logging
import secrets

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def _support_footer():
    if not settings.SUPPORT_EMAIL:
        return ""
    return f"\n\nNeed help? Contact {settings.SUPPORT_EMAIL}."


@shared_task
def send_notification_email(user_id, title, message, link=""):
    from apps.accounts.models import User

    user = User.objects.filter(pk=user_id).first()
    if not user or not user.email:
        return
    body = message
    if link:
        url = link if link.startswith("http") else f"{settings.FRONTEND_URL}{link}"
        body = f"{message}\n\n{url}"
    send_mail(title, f"{body}{_support_footer()}", settings.DEFAULT_FROM_EMAIL, [user.email])


@shared_task
def send_verification_email(user_id, token):
    from apps.accounts.models import EmailVerificationToken, User

    user = User.objects.filter(pk=user_id).first()
    if not user or not user.email:
        return
    verification = EmailVerificationToken.objects.filter(user=user, token=token, used_at__isnull=True).first()
    if not verification or verification.otp_attempts >= verification.MAX_OTP_ATTEMPTS:
        return
    raw_otp = f"{secrets.randbelow(900000) + 100000}"
    url = f"{settings.FRONTEND_URL}/verify-email?token={token}"
    try:
        send_mail(
            "Your AutoInsure Connect verification code",
            (
                "Welcome to AutoInsure Connect. Verify your email address to activate your account.\n\n"
                f"Your 6-digit verification code is: {raw_otp}\n\n"
                f"Enter the code on the verification screen within 10 minutes.\n\n"
                f"You can also use this verification link, which expires in 3 days:\n{url}"
                f"{_support_footer()}"
            ),
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
        )
    except Exception:
        logger.exception("Failed to send verification email for user %s", user_id)
        return
    verification.set_otp(raw_otp)


@shared_task
def send_password_reset_email(user_id, token):
    from apps.accounts.models import User

    user = User.objects.filter(pk=user_id).first()
    if not user or not user.email:
        return
    url = f"{settings.FRONTEND_URL}/reset-password?token={token}"
    send_mail(
        "Reset your AutoInsure Connect password",
        (
            "A password reset was requested for your account. Use the link below to choose a new password:\n\n"
            f"{url}\n\nThis link expires in 2 hours. If you did not request a reset, you can ignore this email."
            f"{_support_footer()}"
        ),
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
    )


@shared_task
def send_password_changed_email(user_id, ip_address=""):
    from apps.accounts.models import User

    if not settings.ENABLE_SECURITY_ALERTS:
        return
    user = User.objects.filter(pk=user_id).first()
    if not user or not user.email:
        return
    reset_url = f"{settings.FRONTEND_URL}/forgot-password"
    lines = [
        f"Hello {user.first_name or user.email},",
        "",
        "The password for your AutoInsure Connect account was changed.",
    ]
    if ip_address:
        lines.extend(["", f"Request IP: {ip_address}"])
    lines.extend(
        [
            "",
            "If you made this change, no action is needed.",
            f"If you did not, reset your password immediately: {reset_url}",
        ]
    )
    footer = _support_footer()
    if footer:
        lines.append(footer)
    send_mail(
        "Your AutoInsure Connect password was changed",
        "\n".join(lines),
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
    )
