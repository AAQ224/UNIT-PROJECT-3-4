"""Regression tests for live bells and context-sensitive email navigation."""
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.template.loader import render_to_string
from django.test import TestCase
from django.urls import reverse

from apps.bookings.models import Booking
from apps.bookings.tests import BookingTestMixin

from .domain_events import notify_booking_completed, notify_provider_submitted
from .email_navigation import navigation_for_notification
from .models import Notification


class NotificationSnapshotTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.customer = User.objects.create_user(username="live_customer")
        cls.provider = User.objects.create_user(username="live_provider", role="provider")
        cls.admin = User.objects.create_superuser(username="live_admin", password="test")
        cls.other = User.objects.create_user(username="live_other")

    def test_requires_authentication_and_get(self):
        url = reverse("notifications:snapshot")
        self.assertEqual(self.client.get(url).status_code, 401)
        self.client.force_login(self.customer)
        self.assertEqual(self.client.post(url).status_code, 405)
        self.assertEqual(self.client.get(url, {"variant": "bad"}).status_code, 400)
        self.assertEqual(self.client.get(url, {"variant": "admin"}).status_code, 403)

    def test_each_role_sees_only_own_notifications(self):
        Notification.objects.create(recipient=self.other, title="other-secret", message="private")
        for user, variant in [(self.customer, "public"), (self.provider, "public"), (self.admin, "admin")]:
            with self.subTest(variant=variant, user=user.username):
                n = Notification.objects.create(recipient=user, title="own-" + user.username, message="hello")
                self.client.force_login(user)
                url = reverse("notifications:snapshot")
                response = self.client.get(url, {"variant": variant})
                self.assertEqual(response.status_code, 200)
                self.assertIn("no-store", response["Cache-Control"])
                data = response.json()
                self.assertEqual(data["unread_count"], 1)
                self.assertIn(n.title, data["html"])
                self.assertIn("csrfmiddlewaretoken", data["html"])
                self.assertNotIn("other-secret", data["html"])
                n.refresh_from_db()
                self.assertFalse(n.is_read)
                unchanged = self.client.get(url, {"variant": variant, "signature": data["signature"]}).json()
                self.assertNotIn("html", unchanged)
                n.is_read = True
                n.save(update_fields=["is_read"])
                changed = self.client.get(url, {"variant": variant, "signature": data["signature"]}).json()
                self.assertEqual(changed["unread_count"], 0)
                self.assertIn("html", changed)

    def test_new_notification_appears_without_navigation(self):
        self.client.force_login(self.customer)
        url = reverse("notifications:snapshot")
        before = self.client.get(url).json()
        self.assertEqual(before["unread_count"], 0)
        Notification.objects.create(recipient=self.customer, title="New notification", message="hello")
        after = self.client.get(url, {"signature": before["signature"]}).json()
        self.assertEqual(after["unread_count"], 1)
        self.assertIn("New notification", after["html"])


class EmailNavigationTests(BookingTestMixin, TestCase):
    def test_rating_only_after_completion(self):
        booking = self.submit()[0]
        key = f"booking:{booking.pk}:completed"
        notification = Notification(recipient=self.customer, notification_type=Notification.Type.BOOKING,
                                    deduplication_key=key, target_url=reverse("bookings:detail", args=[booking.pk]))
        self.assertEqual(navigation_for_notification(notification)[0], reverse("notifications:list"))
        Booking.objects.filter(pk=booking.pk).update(status=Booking.Status.COMPLETED)
        booking.refresh_from_db()
        notification = notify_booking_completed(booking)[0]
        url = reverse("reviews:create", kwargs={"booking_pk": booking.pk})
        self.assertEqual(notification.target_url, url)
        self.assertEqual(navigation_for_notification(notification), (url, "قيّم تجربتك"))
        # The same completion notification must not expose another customer's rating link.
        notification.recipient = self.other_customer
        self.assertEqual(navigation_for_notification(notification)[0], reverse("notifications:list"))

    def test_admin_approval_navigation(self):
        User = get_user_model()
        admin = User.objects.create_superuser(username="approval_email_admin", password="test")
        notification = next(n for n in notify_provider_submitted(self.provider, uuid4()) if n.recipient_id == admin.pk)
        url = reverse("dashboard:provider_approval_detail", kwargs={"pk": self.provider.pk})
        self.assertEqual(notification.target_url, url)
        self.assertEqual(navigation_for_notification(notification), (url, "مراجعة طلب الاعتماد"))

    def test_receipt_label_and_safe_fallback(self):
        n = Notification(recipient=self.customer, target_url=reverse("bookings:event_payment_receipt", args=[1]))
        self.assertEqual(navigation_for_notification(n)[1], "عرض الإيصال الموحد")
        n.target_url = "//untrusted.example/"
        self.assertEqual(navigation_for_notification(n)[0], reverse("notifications:list"))


class EmailTemplateRegressionTests(TestCase):
    def test_coordination_buttons_and_distinct_cta(self):
        html = render_to_string("notifications/email/notification.html", {
            "title": "طلب حجز", "message": "رسالة", "target_url": "https://example.com/reviews/create/1/",
            "target_label": "قيّم تجربتك",
            "coordination": {
                "title": "طلبات المناسبة", "rows": [], "venue_failed": True,
                "services_url": "https://example.com/services/",
                "location_url": "https://example.com/location/",
                "review_url": "https://example.com/review/",
                "event_url": "https://example.com/event/",
            },
            "payment_url": "https://example.com/payment/",
            "actions": [{"action": "confirm", "url": "https://example.com/confirm/", "label": "قبول الطلب"},
                        {"action": "reject", "url": "https://example.com/reject/", "label": "رفض الطلب"}],
        })
        for label in ("اختيار قاعة بديلة", "استخدام موقع خاص", "مراجعة الطلبات المتبقية",
                      "متابعة المناسبة", "الدفع التجريبي للمناسبة", "قيّم تجربتك", "قبول الطلب", "رفض الطلب"):
            self.assertIn(label, html)

    def test_simple_email_renders_without_coordination(self):
        html = render_to_string("notifications/email/notification.html", {
            "title": "طلب اعتماد", "message": "رسالة", "target_url": "https://example.com/approval/",
            "target_label": "مراجعة طلب الاعتماد",
        })
        self.assertIn("مراجعة طلب الاعتماد", html)
        self.assertNotIn("اختيار قاعة بديلة", html)
