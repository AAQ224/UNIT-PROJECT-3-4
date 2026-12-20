import os
from unittest.mock import patch

from django.test import Client, TestCase
from django.urls import reverse

from apps.notifications import email_delivery
from apps.notifications.models import Notification
from .demo_payment import checkout_path_for_notification
from .models import Booking, DemoPayment
from .services import confirm_booking
from .tests import BookingTestMixin


class DemoPaymentTests(BookingTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        env = patch.dict(os.environ, {
            "YEMNAK_EMAIL_ENABLED": "0",
            "YEMNAK_EMAIL_ACTIONS_ENABLED": "0",
            "YEMNAK_EMAIL_ALLOWED_RECIPIENTS": "customer@example.com",
            "YEMNAK_PUBLIC_BASE_URL": "http://127.0.0.1:8000",
        })
        env.start()
        self.addCleanup(env.stop)
        self.customer.email = "customer@example.com"
        self.customer.save(update_fields=["email"])
        self.booking = self.submit()[0]
        self.url = reverse("bookings:demo_payment", args=[self.booking.pk])
        self.client.force_login(self.customer)

    def confirm(self):
        confirm_booking(actor=self.provider_user, booking_id=self.booking.pk)
        self.booking.refresh_from_db()
        return Notification.objects.get(
            recipient=self.customer,
            deduplication_key=f"booking:{self.booking.pk}:confirmed",
        )

    def test_pending_cannot_pay(self):
        self.assertContains(self.client.get(self.url), "المحاكاة غير متاحة")
        self.assertEqual(self.client.post(self.url).status_code, 302)
        self.assertFalse(DemoPayment.objects.exists())

    def test_get_does_not_charge_and_post_is_idempotent(self):
        self.confirm()
        self.assertContains(self.client.get(self.url), "تأكيد محاكاة الدفع")
        self.assertFalse(DemoPayment.objects.exists())
        for _ in range(2):
            self.assertEqual(self.client.post(self.url, {"amount": "0.01"}).status_code, 302)
        receipt = DemoPayment.objects.get(booking=self.booking)
        self.assertEqual(receipt.amount, self.booking.total_price)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.CONFIRMED)
        self.assertEqual(Notification.objects.filter(
            deduplication_key__startswith=f"demo-payment:{receipt.pk}:",
        ).count(), 2)
        self.assertContains(self.client.get(self.url), str(receipt.reference))

    def test_other_customer_and_provider_cannot_pay(self):
        self.confirm()
        self.client.force_login(self.other_customer)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.post(self.url).status_code, 404)
        self.client.force_login(self.provider_user)
        self.assertIn(self.client.post(self.url).status_code, (302, 403, 404))
        self.assertFalse(DemoPayment.objects.exists())

    def test_anonymous_and_csrf(self):
        self.confirm()
        browser = Client(enforce_csrf_checks=True)
        self.assertEqual(browser.get(self.url).status_code, 302)
        browser.force_login(self.customer)
        self.assertEqual(browser.post(self.url).status_code, 403)
        self.assertFalse(DemoPayment.objects.exists())
        self.assertEqual(browser.get(self.url).status_code, 200)
        self.assertEqual(browser.post(self.url, {
            "csrfmiddlewaretoken": browser.cookies["csrftoken"].value,
        }).status_code, 302)
        self.assertTrue(DemoPayment.objects.exists())

    def test_cancelled_receipt_is_preserved(self):
        self.confirm()
        self.client.post(self.url)
        receipt = DemoPayment.objects.get()
        Booking.objects.filter(pk=self.booking.pk).update(
            status=Booking.Status.CANCELLED, cancellation_reason="اختبار الإلغاء",
        )
        self.client.post(self.url)
        self.assertEqual(DemoPayment.objects.get().pk, receipt.pk)
        self.assertContains(self.client.get(self.url), "الحجز ملغى")

    def test_email_link_only_for_confirmed_customer_without_receipt(self):
        notice = self.confirm()
        self.assertEqual(checkout_path_for_notification(notice), self.url)
        with patch.dict(os.environ, {"YEMNAK_EMAIL_ENABLED": "1"}):
            with patch.object(email_delivery, "_deliver") as delivery:
                email_delivery._send_notification(notice)
                self.assertEqual(delivery.call_args.kwargs["payment_url"],
                                 "http://127.0.0.1:8000" + self.url)
        notice.recipient = self.other_customer
        self.assertEqual(checkout_path_for_notification(notice), "")
        notice.recipient = self.customer
        self.client.post(self.url)
        self.assertEqual(checkout_path_for_notification(notice), "")

    def test_cancelled_booking_cannot_create_receipt(self):
        self.confirm()
        Booking.objects.filter(pk=self.booking.pk).update(
            status=Booking.Status.CANCELLED, cancellation_reason="اختبار الإلغاء",
        )
        self.client.post(self.url)
        self.assertFalse(DemoPayment.objects.exists())
