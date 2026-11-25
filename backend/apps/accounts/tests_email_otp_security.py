import json
import re
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import EmailVerificationToken, User
from apps.common.tests_utils import make_user
from apps.notifications.tasks import send_verification_email


def _pending_user(email, otp="482913"):
    user = make_user(email)
    user.email_verified = False
    user.save(update_fields=["email_verified"])
    token = EmailVerificationToken.objects.create(
        user=user, expires_at=timezone.now() + timezone.timedelta(days=3)
    )
    token.set_otp(otp)
    return user, token


def _email_otp(message):
    match = re.search(r"verification code is: (\d{6})", message.body)
    return match.group(1) if match else None


class EmailOtpSecurityTests(TestCase):
    def setUp(self):
        cache.clear()
        mail.outbox = []

    def test_otp_generation_uses_secure_random_range_and_hash(self):
        user = make_user("otp.generation@example.com")
        token = EmailVerificationToken.objects.create(
            user=user, expires_at=timezone.now() + timezone.timedelta(days=3)
        )
        with patch("apps.notifications.tasks.send_mail") as send_mail:
            send_verification_email(user.id, str(token.token))
        raw_otp = re.search(r"verification code is: (\d{6})", send_mail.call_args.args[1]).group(1)
        token.refresh_from_db()
        self.assertRegex(raw_otp, r"^\d{6}$")
        self.assertGreaterEqual(int(raw_otp), 100000)
        self.assertLessEqual(int(raw_otp), 999999)
        self.assertNotEqual(token.otp_hash, raw_otp)
        self.assertTrue(token.check_otp(raw_otp))
        self.assertIsNotNone(token.otp_expires_at)
        self.assertLessEqual(token.otp_expires_at - timezone.now(), timezone.timedelta(minutes=10))
        self.assertGreater(token.otp_expires_at - timezone.now(), timezone.timedelta(minutes=9))

    def test_valid_otp_verifies_and_invalidates_otp(self):
        user, token = _pending_user("otp.valid@example.com")
        response = self.client.post(
            "/api/v1/auth/verify-email/", {"email": user.email, "otp": "482913"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        token.refresh_from_db()
        user.refresh_from_db()
        self.assertIsNotNone(token.used_at)
        self.assertIsNone(token.otp_hash)
        self.assertIsNone(token.otp_expires_at)
        self.assertTrue(user.email_verified)

    def test_invalid_otp_is_rejected_and_counted(self):
        user, token = _pending_user("otp.invalid@example.com")
        response = self.client.post(
            "/api/v1/auth/verify-email/", {"email": user.email, "otp": "111111"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Invalid or expired verification code.", response.json()["detail"])
        token.refresh_from_db()
        user.refresh_from_db()
        self.assertEqual(token.otp_attempts, 1)
        self.assertFalse(user.email_verified)

    def test_expired_otp_is_rejected_but_token_link_still_works(self):
        user, token = _pending_user("otp.expired@example.com")
        token.otp_expires_at = timezone.now() - timezone.timedelta(minutes=1)
        token.save(update_fields=["otp_expires_at"])
        otp_response = self.client.post(
            "/api/v1/auth/verify-email/", {"email": user.email, "otp": "482913"}, content_type="application/json"
        )
        self.assertEqual(otp_response.status_code, 400)
        link_response = self.client.post(
            "/api/v1/auth/verify-email/", {"token": str(token.token)}, content_type="application/json"
        )
        self.assertEqual(link_response.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.email_verified)

    def test_reused_otp_cannot_verify_twice(self):
        user, _token = _pending_user("otp.reuse@example.com")
        first = self.client.post(
            "/api/v1/auth/verify-email/", {"email": user.email, "otp": "482913"}, content_type="application/json"
        )
        second = self.client.post(
            "/api/v1/auth/verify-email/", {"email": user.email, "otp": "482913"}, content_type="application/json"
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 400)
        user.refresh_from_db()
        self.assertTrue(user.email_verified)

    def test_five_incorrect_attempts_invalidate_otp(self):
        user, token = _pending_user("otp.attempts@example.com")
        for _ in range(5):
            response = self.client.post(
                "/api/v1/auth/verify-email/", {"email": user.email, "otp": "000000"}, content_type="application/json"
            )
            self.assertEqual(response.status_code, 400)
        token.refresh_from_db()
        self.assertEqual(token.otp_attempts, 5)
        self.assertIsNone(token.otp_hash)
        self.assertIsNone(token.otp_expires_at)
        valid = self.client.post(
            "/api/v1/auth/verify-email/", {"email": user.email, "otp": "482913"}, content_type="application/json"
        )
        self.assertEqual(valid.status_code, 400)

    def test_resend_invalidates_old_code_and_accepts_new_code(self):
        user, token = _pending_user("otp.resend@example.com")
        token.otp_sent_at = timezone.now() - timezone.timedelta(minutes=2)
        token.save(update_fields=["otp_sent_at"])
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                "/api/v1/auth/verify-email/resend/", {"email": user.email}, content_type="application/json"
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        new_otp = _email_otp(mail.outbox[0])
        self.assertIsNotNone(new_otp)
        token.refresh_from_db()
        self.assertNotEqual(new_otp, "482913")
        self.assertTrue(token.check_otp(new_otp))
        old = self.client.post(
            "/api/v1/auth/verify-email/", {"email": user.email, "otp": "482913"}, content_type="application/json"
        )
        self.assertEqual(old.status_code, 400)
        fresh = self.client.post(
            "/api/v1/auth/verify-email/", {"email": user.email, "otp": new_otp}, content_type="application/json"
        )
        self.assertEqual(fresh.status_code, 200)

    def test_resend_cooldown_prevents_second_email(self):
        user = make_user("otp.cooldown@example.com")
        user.email_verified = False
        user.save(update_fields=["email_verified"])
        EmailVerificationToken.objects.create(
            user=user, expires_at=timezone.now() + timezone.timedelta(days=3)
        )
        with self.captureOnCommitCallbacks(execute=True):
            first = self.client.post(
                "/api/v1/auth/verify-email/resend/", {"email": user.email}, content_type="application/json"
            )
        with self.captureOnCommitCallbacks(execute=True):
            second = self.client.post(
                "/api/v1/auth/verify-email/resend/", {"email": user.email}, content_type="application/json"
            )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)

    def test_failed_attempts_cannot_be_bypassed_by_resend(self):
        user, token = _pending_user("otp.resend.limit@example.com")
        for _ in range(5):
            self.client.post(
                "/api/v1/auth/verify-email/", {"email": user.email, "otp": "000000"}, content_type="application/json"
            )
        with self.captureOnCommitCallbacks(execute=True):
            resend = self.client.post(
                "/api/v1/auth/verify-email/resend/", {"email": user.email}, content_type="application/json"
            )
        self.assertEqual(resend.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)
        token.refresh_from_db()
        self.assertEqual(token.otp_attempts, 5)
        self.assertIsNone(token.otp_hash)

    def test_resend_rate_limit_is_enforced_without_account_disclosure(self):
        email = "otp.resend.rate@example.com"
        statuses = []
        last_body = ""
        for _ in range(6):
            response = self.client.post(
                "/api/v1/auth/verify-email/resend/", {"email": email}, content_type="application/json"
            )
            statuses.append(response.status_code)
            last_body = json.dumps(response.json())
        self.assertEqual(statuses, [200, 200, 200, 200, 200, 429])
        self.assertNotIn(email, last_body)

    def test_verification_rate_limit_is_enforced_without_account_disclosure(self):
        user, _token = _pending_user("otp.verify.rate@example.com")
        statuses = []
        last_body = ""
        for _ in range(21):
            response = self.client.post(
                "/api/v1/auth/verify-email/", {"email": user.email, "otp": "999999"}, content_type="application/json"
            )
            statuses.append(response.status_code)
            last_body = json.dumps(response.json())
        self.assertEqual(statuses[:20], [400] * 20)
        self.assertEqual(statuses[20], 429)
        self.assertNotIn(user.email, last_body)

    def test_email_delivery_failure_does_not_store_otp_or_log_it(self):
        user = make_user("otp.email.failure@example.com")
        token = EmailVerificationToken.objects.create(
            user=user, expires_at=timezone.now() + timezone.timedelta(days=3)
        )
        with patch("apps.notifications.tasks.secrets.randbelow", return_value=382913), patch(
            "apps.notifications.tasks.send_mail", side_effect=Exception("smtp down")
        ), self.assertLogs("apps.notifications.tasks", level="ERROR") as logs:
            send_verification_email(user.id, str(token.token))
        token.refresh_from_db()
        self.assertIsNone(token.otp_hash)
        self.assertIsNone(token.otp_sent_at)
        self.assertIsNone(token.otp_expires_at)
        self.assertNotIn("482913", "\n".join(logs.output))

    def test_existing_verified_account_is_not_unverified(self):
        user, token = _pending_user("otp.verified@example.com")
        user.email_verified = True
        user.save(update_fields=["email_verified"])
        with self.captureOnCommitCallbacks(execute=True):
            resend = self.client.post(
                "/api/v1/auth/verify-email/resend/", {"email": user.email}, content_type="application/json"
            )
        self.assertEqual(resend.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)
        response = self.client.post(
            "/api/v1/auth/verify-email/", {"email": user.email, "otp": "482913"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        token.refresh_from_db()
        self.assertTrue(user.email_verified)
        self.assertIsNotNone(token.used_at)

    def test_unauthorized_verification_attempts_are_generic(self):
        unknown = self.client.post(
            "/api/v1/auth/verify-email/", {"email": "nobody@example.com", "otp": "123456"}, content_type="application/json"
        )
        malformed = self.client.post(
            "/api/v1/auth/verify-email/", {"email": "someone@example.com"}, content_type="application/json"
        )
        self.assertEqual(unknown.status_code, 400)
        self.assertEqual(malformed.status_code, 400)
        self.assertNotIn("nobody@example.com", json.dumps(unknown.json()))
        self.assertFalse(User.objects.filter(email__iexact="nobody@example.com").exists())

    def test_otp_is_not_exposed_in_api_responses(self):
        with self.captureOnCommitCallbacks(execute=True):
            registration = self.client.post(
                "/api/v1/auth/register/customer/",
                {
                    "email": "otp.response@example.com",
                    "password": "Strong@12345",
                    "first_name": "Otp",
                    "last_name": "Response",
                },
                content_type="application/json",
            )
        self.assertEqual(registration.status_code, 201)
        raw_otp = _email_otp(mail.outbox[0])
        self.assertIsNotNone(raw_otp)
        self.assertNotIn(raw_otp, json.dumps(registration.json()))
        verification = self.client.post(
            "/api/v1/auth/verify-email/", {"email": "otp.response@example.com", "otp": raw_otp}, content_type="application/json"
        )
        self.assertEqual(verification.status_code, 200)
        self.assertNotIn(raw_otp, json.dumps(verification.json()))


class EmailOtpConcurrencyTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_stale_concurrent_verification_cannot_reuse_one_otp(self):
        user, token = _pending_user("otp.concurrent@example.com")
        stale_token = EmailVerificationToken.objects.get(pk=token.pk)
        response = self.client.post(
            "/api/v1/auth/verify-email/", {"email": user.email, "otp": "482913"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(stale_token.consume_for_verification())
        user.refresh_from_db()
        token.refresh_from_db()
        self.assertTrue(user.email_verified)
        self.assertIsNotNone(token.used_at)
        self.assertIsNone(token.otp_hash)
