from django.test import TestCase, override_settings

from apps.accounts.models import User
from apps.common.tests_utils import auth_client, make_user
from apps.notifications.models import NotificationDelivery, NotificationPreference
from apps.notifications.services import notify

PREFERENCES = "/api/v1/notifications/preferences/"
DELIVERIES = "/api/v1/notifications/deliveries/"


class NotificationPreferenceTests(TestCase):
    def setUp(self):
        self.user = make_user("npref@example.com")
        self.other = make_user("nprefother@example.com")
        self.admin = make_user("nprefadmin@example.com", role=User.Role.ADMIN)
        self.client_auth = auth_client(self.user)

    def test_defaults_and_updates(self):
        response = self.client_auth.get(PREFERENCES)
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertTrue(body["in_app"])
        self.assertTrue(body["email"])
        self.assertFalse(body["sms"])
        self.assertFalse(body["digest"])
        self.assertIsNone(body["quiet_hours_start"])
        self.assertIsNone(body["quiet_hours_end"])
        self.assertEqual(NotificationPreference.objects.filter(user=self.user).count(), 1)

        response = self.client_auth.patch(
            PREFERENCES,
            {
                "sms": True,
                "digest": True,
                "quiet_hours_start": "22:00:00",
                "quiet_hours_end": "06:00:00",
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        preference = NotificationPreference.objects.get(user=self.user)
        self.assertTrue(preference.sms)
        self.assertTrue(preference.digest)
        self.assertEqual(str(preference.quiet_hours_start), "22:00:00")
        self.assertEqual(str(preference.quiet_hours_end), "06:00:00")

        other_preference, _ = NotificationPreference.objects.get_or_create(user=self.other)
        self.assertFalse(other_preference.sms)

    def test_sms_default_and_opt_in_do_not_imply_delivery(self):
        with override_settings(NOTIFICATION_CHANNELS=["in_app", "sms"]):
            notification = notify(self.user, "Title", "Message")
        sms = NotificationDelivery.objects.get(notification=notification, channel="sms")
        self.assertEqual(sms.status, NotificationDelivery.Status.SKIPPED)
        self.assertIn("disabled", sms.error)

        preference = NotificationPreference.objects.get(user=self.user)
        preference.sms = True
        preference.save(update_fields=["sms"])
        with override_settings(NOTIFICATION_CHANNELS=["in_app", "sms"]):
            notification = notify(self.user, "Title", "Message")
        sms = NotificationDelivery.objects.get(notification=notification, channel="sms")
        self.assertEqual(sms.status, NotificationDelivery.Status.SKIPPED)
        self.assertIn("not configured", sms.error)

    def test_deliveries_are_scoped_to_current_user(self):
        with override_settings(NOTIFICATION_CHANNELS=["in_app", "sms"]):
            notify(self.user, "Mine", "Message")
            notify(self.other, "Theirs", "Message")
        own = self.client_auth.get(DELIVERIES).json()["results"]
        other = auth_client(self.other).get(DELIVERIES).json()["results"]
        self.assertEqual(len(own), 2)
        self.assertEqual(len(other), 2)
        self.assertTrue(all(item["notification_title"] == "Mine" for item in own))
        self.assertTrue(all(item["notification_title"] == "Theirs" for item in other))

        foreign_id = NotificationDelivery.objects.filter(notification__user=self.other).first().id
        self.assertEqual(self.client_auth.get(f"{DELIVERIES}{foreign_id}/").status_code, 404)
        self.assertEqual(auth_client(self.admin).get(DELIVERIES).json()["count"], 4)

    def test_delivery_without_in_app_notification_is_scoped(self):
        with override_settings(NOTIFICATION_CHANNELS=["sms"]):
            notify(self.user, "SMS only", "Message")
        delivery = NotificationDelivery.objects.get()
        self.assertIsNone(delivery.notification)
        self.assertEqual(delivery.status, NotificationDelivery.Status.SKIPPED)
        self.assertEqual(len(self.client_auth.get(DELIVERIES).json()["results"]), 1)
        self.assertEqual(auth_client(self.other).get(DELIVERIES).json()["results"], [])
