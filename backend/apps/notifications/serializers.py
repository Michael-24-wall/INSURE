from rest_framework import serializers

from .models import Message, Notification, NotificationDelivery, NotificationPreference


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ("id", "title", "message", "category", "link", "is_read", "created_at")
        read_only_fields = ("id", "title", "message", "category", "link", "created_at")


class NotificationPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationPreference
        fields = (
            "in_app",
            "email",
            "sms",
            "quiet_hours_start",
            "quiet_hours_end",
            "digest",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")


class NotificationDeliverySerializer(serializers.ModelSerializer):
    notification_title = serializers.CharField(source="notification.title", read_only=True, allow_null=True)

    class Meta:
        model = NotificationDelivery
        fields = (
            "id",
            "notification",
            "notification_title",
            "channel",
            "status",
            "provider_reference",
            "error",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class MessageSerializer(serializers.ModelSerializer):
    sender_name = serializers.CharField(source="sender.full_name", read_only=True)
    recipient_name = serializers.CharField(source="recipient.full_name", read_only=True)

    class Meta:
        model = Message
        fields = (
            "id", "sender", "sender_name", "recipient", "recipient_name", "subject",
            "body", "claim", "read_at", "created_at",
        )
        read_only_fields = ("id", "sender", "sender_name", "recipient_name", "read_at", "created_at")
