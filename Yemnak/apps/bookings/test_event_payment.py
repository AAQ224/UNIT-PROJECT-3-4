from decimal import Decimal
from unittest.mock import patch

from django.test import Client, TestCase
from django.urls import reverse

from apps.events.models import EventService
from apps.notifications.models import Notification
from apps.services.models import Service
from .demo_payment import checkout_path_for_notification
from .event_payment import checkout_state, simulate_event_payment
from .models import DemoPayment, EventDemoPayment
from .services import confirm_booking, reject_booking
from .tests import BookingTestMixin


class EventPaymentTests(BookingTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.event.coordinated_booking = True
        self.event.save(update_fields=["coordinated_booking"])
        self.client.force_login(self.customer)
        self.url = reverse("bookings:event_payment", args=[self.event.pk])
        self.hub = reverse("events:event_detail", args=[self.event.pk])
        self.second = self.add_service("خدمة إضافية")
        self.bookings = self.submit()

    def add_service(self, name):
        service = Service.objects.create(
            provider=self.provider, category=self.service.category,
            name=name, description="خدمة", base_price=Decimal("250.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT, status=Service.Status.PUBLISHED,
        )
        EventService.objects.create(event=self.event, service=service, quantity=1)
        return service

    def confirm_all(self):
        for booking in self.bookings:
            confirm_booking(actor=self.provider_user, booking_id=booking.pk)

    def token(self):
        return self.client.get(self.url).context["token"]

    def test_pending_and_draft_block_all_payment(self):
        confirm_booking(actor=self.provider_user, booking_id=self.bookings[0].pk)
        self.assertNotContains(self.client.get(self.hub), 'href="' + self.url + '"')
        self.assertFalse(checkout_state(self.event)["can_pay"])
        self.client.post(self.url, {"token": "bad"})
        self.assertFalse(DemoPayment.objects.exists())
        self.confirm_remaining()
        self.add_service("غير مرسلة")
        self.assertFalse(checkout_state(self.event)["can_pay"])

    def confirm_remaining(self):
        confirm_booking(actor=self.provider_user, booking_id=self.bookings[1].pk)

    def test_full_payment_and_replay_and_receipt(self):
        self.confirm_all()
        self.assertContains(self.client.get(self.hub), self.url)
        token = self.token()
        self.assertTrue(token)
        self.assertFalse(DemoPayment.objects.exists())
        for _ in range(2):
            response = self.client.post(self.url, {"token": token, "amount": "0.01"})
            self.assertEqual(response.status_code, 302)
        receipt = EventDemoPayment.objects.get()
        self.assertEqual(receipt.amount, Decimal("1250.00"))
        self.assertEqual(receipt.lines.count(), 2)
        self.assertEqual(sum(line.amount for line in receipt.lines.all()), receipt.amount)
        self.assertEqual(Notification.objects.filter(deduplication_key=f"event-demo-payment:{receipt.pk}:customer").count(), 1)
        self.assertFalse(checkout_state(self.event)["can_pay"])
        self.assertContains(self.client.get(reverse("bookings:event_payment_receipt", args=[receipt.pk])), "فاتورة مناسبة تجريبية")
        self.assertContains(self.client.get(self.hub), "طباعة فاتورتي التجريبية")

    def test_stale_checkout_after_plan_changes(self):
        self.confirm_all()
        token = self.token()
        self.add_service("جديدة")
        new = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=new.pk)
        self.assertTrue(checkout_state(self.event)["can_pay"])
        self.client.post(self.url, {"token": token})
        self.assertFalse(EventDemoPayment.objects.exists())

    def test_rejected_service_blocks_payment(self):
        confirm_booking(actor=self.provider_user, booking_id=self.bookings[0].pk)
        reject_booking(actor=self.provider_user, booking_id=self.bookings[1].pk, reason="غير متاح")
        self.assertFalse(checkout_state(self.event)["can_pay"])

    def test_email_link_only_after_all_accept(self):
        first = self.bookings[0]
        confirm_booking(actor=self.provider_user, booking_id=first.pk)
        notice = Notification.objects.get(recipient=self.customer, deduplication_key=f"booking:{first.pk}:confirmed")
        self.assertEqual(checkout_path_for_notification(notice), "")
        self.confirm_remaining()
        self.assertEqual(checkout_path_for_notification(notice), self.url)
        notice.recipient = self.other_customer
        self.assertEqual(checkout_path_for_notification(notice), "")

    def test_extra_service_does_not_repay_existing(self):
        self.confirm_all()
        self.client.post(self.url, {"token": self.token()})
        extra = self.add_service("إضافية بعد الدفع")
        new = self.submit()[0]
        self.assertEqual(new.service_id, extra.pk)
        confirm_booking(actor=self.provider_user, booking_id=new.pk)
        self.assertEqual(checkout_state(self.event)["amount"], Decimal("250.00"))
        self.client.post(self.url, {"token": self.token()})
        self.assertEqual(EventDemoPayment.objects.count(), 2)
        self.assertEqual(DemoPayment.objects.count(), 3)

    def test_atomic_rollback_if_notification_fails(self):
        self.confirm_all()
        token = self.token()
        with patch("apps.notifications.services.create_notification", side_effect=RuntimeError("test rollback")):
            with self.assertRaises(RuntimeError):
                simulate_event_payment(actor=self.customer, event_id=self.event.pk, token=token)
        self.assertFalse(EventDemoPayment.objects.exists())
        self.assertFalse(DemoPayment.objects.exists())

    def test_other_customer_and_csrf(self):
        self.confirm_all()
        token = self.token()
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.customer)
        self.assertEqual(browser.post(self.url, {"token": token}).status_code, 403)
        self.client.force_login(self.other_customer)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.post(self.url, {"token": token}).status_code, 404)
        self.assertFalse(EventDemoPayment.objects.exists())
        self.client.force_login(self.customer)
        self.client.post(self.url, {"token": token})
        receipt = EventDemoPayment.objects.get()
        self.client.force_login(self.other_customer)
        self.assertEqual(self.client.get(reverse("bookings:event_payment_receipt", args=[receipt.pk])).status_code, 404)
