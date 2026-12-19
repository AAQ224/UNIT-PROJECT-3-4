import os
import uuid
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import TestCase

from . import email_delivery
from .models import Notification, NotificationBroadcast
from .services import create_broadcast, create_notification, recipients_fingerprint


class EmailNotificationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.customer = User.objects.create_user(username="mail_customer", email="customer@example.com")
        cls.other = User.objects.create_user(username="mail_other", email="other@example.com")
        cls.admin = User.objects.create_superuser(username="mail_admin", email="admin@example.com", password="test")

    def setUp(self):
        env = patch.dict(os.environ, {
            "YEMNAK_EMAIL_ENABLED": "1",
            "EMAIL_HOST_USER": "sender@example.com",
            "EMAIL_HOST_PASSWORD": "fake password",
            "DEFAULT_FROM_EMAIL": "يمناك | YEMNAK <sender@example.com>",
            "YEMNAK_EMAIL_ALLOWED_RECIPIENTS": "customer@example.com,sender@example.com",
            "YEMNAK_PUBLIC_BASE_URL": "http://127.0.0.1:8000",
        })
        env.start()
        self.addCleanup(env.stop)

    def create(self, user=None, **kwargs):
        return create_notification(
            recipient=user or self.customer, title="حجز جديد", message="تفاصيل الطلب", **kwargs
        )

    @patch("apps.notifications.email_delivery._deliver")
    def test_commit_and_duplicate(self, deliver):
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            first = self.create(deduplication_key="test-key")
            second = self.create(deduplication_key="test-key")
            self.assertEqual(first.pk, second.pk)
            deliver.assert_not_called()
        self.assertEqual(len(callbacks), 1)
        deliver.assert_called_once()

    @patch("apps.notifications.email_delivery._deliver")
    def test_rollback(self, deliver):
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            with self.assertRaises(ValueError):
                with transaction.atomic():
                    self.create()
                    raise ValueError()
        self.assertEqual(len(callbacks), 0)
        deliver.assert_not_called()
        self.assertFalse(Notification.objects.exists())

    @patch("apps.notifications.email_delivery._deliver")
    def test_unlisted_recipient_and_disabled(self, deliver):
        with self.captureOnCommitCallbacks(execute=True):
            self.create(self.other)
        with patch.dict(os.environ, {"YEMNAK_EMAIL_ENABLED": "0"}):
            with self.captureOnCommitCallbacks(execute=True) as callbacks:
                self.create()
        self.assertEqual(len(callbacks), 0)
        self.assertEqual(Notification.objects.count(), 2)
        deliver.assert_not_called()

    @patch("apps.notifications.email_delivery._deliver")
    def test_failed_email_preserves_notification(self, deliver):
        deliver.side_effect = email_delivery.EmailDeliveryError("test")
        with self.captureOnCommitCallbacks(execute=True):
            notification = self.create()
        self.assertTrue(Notification.objects.filter(pk=notification.pk).exists())

    @patch("apps.notifications.email_delivery._deliver")
    def test_broadcast_allowlist_and_deduplication(self, deliver):
        params = dict(sender=self.admin,
            audience=NotificationBroadcast.Audience.INDIVIDUAL,
            title="إعلان", message="تجربة", notification_type=Notification.Type.GENERAL,
            confirmation_id=uuid.uuid4(), target_users=[self.customer, self.other],
            expected_fingerprint=recipients_fingerprint([self.customer.pk, self.other.pk]))
        with self.captureOnCommitCallbacks(execute=True):
            first = create_broadcast(**params)
            second = create_broadcast(**params)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Notification.objects.filter(broadcast=first).count(), 2)
        deliver.assert_called_once()
        self.assertEqual(deliver.call_args.kwargs["recipient"], self.customer.email)

    @patch("apps.notifications.email_delivery.smtplib.SMTP")
    def test_mime_and_sender(self, smtp):
        transport = smtp.return_value.__enter__.return_value
        transport.send_message.return_value = {}
        email_delivery._deliver(recipient=self.customer.email,
            title="حجز جديد", message="<script>alert(1)</script>", kind="الحجوزات",
            target_url="/bookings/1/")
        mail = transport.send_message.call_args.args[0]
        self.assertEqual(mail["From"].addresses[0].display_name, "يمناك | YEMNAK")
        self.assertEqual(mail["From"].addresses[0].addr_spec, "sender@example.com")
        transport.starttls.assert_called_once()
        transport.login.assert_called_once_with("sender@example.com", "fakepassword")
        html = mail.get_body(preferencelist=("html",)).get_content()
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("http://127.0.0.1:8000/bookings/1/", html)
        self.assertIsNotNone(mail.get_body(preferencelist=("plain",)))

    def test_unsafe_target_and_test_allowlist(self):
        self.assertEqual(email_delivery._absolute_url("//example.com"), "")
        self.assertEqual(email_delivery._absolute_url("/\\example.com"), "")
        with self.assertRaises(email_delivery.EmailDeliveryError):
            email_delivery.send_test_email(self.other.email)
