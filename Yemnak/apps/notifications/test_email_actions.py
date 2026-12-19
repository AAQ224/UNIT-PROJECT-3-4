import os
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.contrib.admin.models import LogEntry
from django.test import Client, TestCase
from django.urls import reverse

from apps.bookings.models import Booking
from apps.bookings.tests import BookingTestMixin
from . import email_actions, email_delivery
from .models import Notification


class BookingEmailActionTests(BookingTestMixin, TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {
            "YEMNAK_EMAIL_ENABLED": "0",
            "YEMNAK_EMAIL_ACTIONS_ENABLED": "1",
            "YEMNAK_EMAIL_ACTION_SECRET": "a" * 64,
            "YEMNAK_EMAIL_ALLOWED_RECIPIENTS": "provider@example.com",
            "YEMNAK_PUBLIC_BASE_URL": "http://127.0.0.1:8000",
        })
        env.start()
        self.addCleanup(env.stop)
        super().setUp()
        self.provider_user.email = "provider@example.com"
        self.provider_user.save(update_fields=["email"])
        self.booking = self.submit()[0]
        self.notification = Notification.objects.get(
            recipient=self.provider_user,
            deduplication_key=f"booking:{self.booking.pk}:created",
        )
        self.browser = Client()

    def token(self, action):
        snapshot, links = email_actions.links_for_notification(self.notification)
        self.assertEqual(snapshot["number"], self.booking.pk)
        link = next(link["url"] for link in links if link["action"] == action)
        parts = urlsplit(link)
        self.assertFalse(parts.query)
        return parts.path, parse_qs(parts.fragment)["token"][0]

    def assert_status(self, status):
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, status)

    def test_anonymous_confirm_and_replay(self):
        url, token = self.token("confirm")
        reject_url, reject_token = self.token("reject")
        response = self.browser.get(url)
        self.assertContains(response, "تأكيد")
        self.assertEqual(response["Referrer-Policy"], "no-referrer")
        self.assertIn("no-store", response["Cache-Control"])
        self.assert_status(Booking.Status.PENDING)
        response = self.browser.post(url, {"token": token})
        self.assertContains(response, "تم قبول الحجز بنجاح")
        self.assert_status(Booking.Status.CONFIRMED)
        self.assertTrue(Notification.objects.filter(
            deduplication_key=f"booking:{self.booking.pk}:confirmed", recipient=self.customer
        ).exists())
        self.assertTrue(LogEntry.objects.filter(user=self.provider_user, object_id=str(self.booking.pk)).exists())
        self.assertEqual(self.browser.post(url, {"token": token}).status_code, 403)
        self.assertEqual(self.browser.post(reject_url, {"token": reject_token, "reason": "رفض"}).status_code, 403)
        self.assert_status(Booking.Status.CONFIRMED)

    def test_rejection_requires_reason_and_notifies_customer(self):
        url, token = self.token("reject")
        for reason in ("", " ", "x" * 501):
            self.assertEqual(self.browser.post(url, {"token": token, "reason": reason}).status_code, 400)
            self.assert_status(Booking.Status.PENDING)
        self.assertContains(self.browser.post(url, {"token": token, "reason": "غير متاح"}), "تم رفض الحجز بنجاح")
        self.assert_status(Booking.Status.REJECTED)
        self.assertEqual(self.booking.rejection_reason, "غير متاح")
        self.assertTrue(Notification.objects.filter(
            recipient=self.customer, deduplication_key__startswith=f"booking:{self.booking.pk}:rejected"
        ).exists())

    def test_tokens_are_action_and_booking_specific(self):
        url, token = self.token("confirm")
        wrong = reverse("notifications:email_booking_action", args=[self.booking.pk, "reject"])
        wrong_booking = reverse("notifications:email_booking_action", args=[self.booking.pk+1, "confirm"])
        for path, value in [(url, token+"x"), (url, ""), (wrong, token), (wrong_booking, token)]:
            self.assertEqual(self.browser.post(path, {"token": value, "reason": "test"}).status_code, 403)
        self.assert_status(Booking.Status.PENDING)

    def test_expired_or_disabled(self):
        url, token = self.token("confirm")
        with patch.object(email_actions, "MAX_AGE", -1):
            self.assertEqual(self.browser.post(url, {"token": token}).status_code, 403)
        with patch.dict(os.environ, {"YEMNAK_EMAIL_ACTIONS_ENABLED": "0"}):
            self.assertEqual(self.browser.post(url, {"token": token}).status_code, 404)
        self.assert_status(Booking.Status.PENDING)

    def test_csrf_enforced(self):
        url, token = self.token("confirm")
        browser = Client(enforce_csrf_checks=True)
        self.assertEqual(browser.post(url, {"token": token}).status_code, 403)
        self.assert_status(Booking.Status.PENDING)
        browser.get(url)
        csrf = browser.cookies["csrftoken"].value
        self.assertEqual(browser.post(url, {"token": token, "csrfmiddlewaretoken": csrf}).status_code, 200)
        self.assert_status(Booking.Status.CONFIRMED)

    def test_email_change_revokes_capability(self):
        url, token = self.token("confirm")
        self.provider_user.email = "changed@example.com"
        self.provider_user.save(update_fields=["email"])
        with patch.dict(os.environ, {"YEMNAK_EMAIL_ALLOWED_RECIPIENTS": "changed@example.com"}):
            self.assertEqual(self.browser.post(url, {"token": token}).status_code, 403)
        self.assert_status(Booking.Status.PENDING)

    def test_other_logged_in_account_cannot_use_link(self):
        url, token = self.token("confirm")
        self.browser.force_login(self.customer)
        self.assertEqual(self.browser.post(url, {"token": token}).status_code, 403)
        self.assert_status(Booking.Status.PENDING)

    def test_unrelated_notification_has_no_actions(self):
        self.notification.notification_type = Notification.Type.GENERAL
        self.assertEqual(email_actions.links_for_notification(self.notification), (None, []))

    @patch("apps.notifications.email_delivery._deliver")
    def test_only_pending_provider_email_gets_actions(self, deliver):
        with patch.dict(os.environ, {"YEMNAK_EMAIL_ENABLED": "1"}):
            email_delivery._send_notification(self.notification)
        kwargs = deliver.call_args.kwargs
        self.assertEqual(kwargs["booking"]["number"], self.booking.pk)
        self.assertEqual(len(kwargs["actions"]), 2)
        for link in kwargs["actions"]:
            self.assertTrue(link["url"].startswith("http://127.0.0.1:8000/notifications/"))
            self.assertIn("#token=", link["url"])
        Booking.objects.filter(pk=self.booking.pk).update(status=Booking.Status.CONFIRMED)
        self.assertEqual(email_actions.links_for_notification(self.notification), (None, []))
