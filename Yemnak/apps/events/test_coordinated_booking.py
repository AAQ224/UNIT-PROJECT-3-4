from decimal import Decimal
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.bookings.models import Booking, DemoPayment
from apps.bookings.demo_payment import DemoPaymentError, simulate_payment, checkout_path_for_notification
from apps.bookings.services import confirm_booking, reject_booking, cancel_booking
from apps.bookings.tests import BookingTestMixin
from apps.notifications.models import Notification
from apps.services.models import Service, Category
from .coordination import event_progress, coordination_email
from .models import EventService
from .needs import ensure_event_needs
from .selection_services import replace_rejected_venue, get_event_cost_summary


class CoordinatedBookingTests(BookingTestMixin, TestCase):
    def setUp(self):
        self.event.coordinated_booking = True
        self.event.venue_choice = "platform"
        self.event.location = ""
        self.event.save(update_fields=["coordinated_booking", "venue_choice", "location"])
        ensure_event_needs(self.event)
        self.event.needs.filter(category="photography").update(status="needed")
        self.hall = self.make_hall("القاعة الأولى")
        EventService.objects.create(event=self.event, service=self.hall, quantity=1)
        self.client.force_login(self.customer)
        self.review_url = reverse("events:journey_review", args=[self.event.pk])

    def make_hall(self, name):
        return Service.objects.create(
            provider=self.provider, category=Category.objects.get(slug="wedding-halls"),
            name=name, description="قاعة", base_price=Decimal("5000.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT, status=Service.Status.PUBLISHED,
            city="الرياض", address="حي النرجس", capacity=100,
        )

    def submit_review(self, expected):
        response = self.client.get(self.review_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["service_id"] for item in response.context["payload"]["items"]], expected)
        response = self.client.post(reverse("bookings:submit", args=[self.event.pk]), {
            "submission_id": str(response.context["submission_id"]),
            "review_token": response.context["review_token"],
        })
        self.assertRedirects(response, reverse("events:event_detail", args=[self.event.pk]))

    def stage_hall(self):
        self.submit_review([self.hall.pk])
        return Booking.objects.get(event=self.event, service=self.hall)

    def test_confirmed_venue_uses_booking_snapshot_in_summary(self):
        hall = self.stage_hall()
        confirm_booking(actor=self.provider_user, booking_id=hall.pk)
        Service.objects.filter(pk=self.hall.pk).update(base_price=Decimal("9000.00"))
        summary = get_event_cost_summary(actor=self.customer, event=self.event)
        self.assertEqual(summary.estimated_total, Decimal("6000.00"))
        self.assertEqual(next(item.total_price for item in summary.items if item.service.pk == self.hall.pk), hall.total_price)

    def test_venue_first_then_review_remaining(self):
        hall = self.stage_hall()
        self.assertFalse(Booking.objects.filter(event=self.event, service=self.service).exists())
        self.assertTrue(event_progress(self.event)["venue_pending"])
        self.assertEqual(self.client.get(self.review_url).status_code, 302)
        confirm_booking(actor=self.provider_user, booking_id=hall.pk)
        self.assertTrue(event_progress(self.event)["can_review"])
        self.assertFalse(Booking.objects.filter(event=self.event, service=self.service).exists())
        self.submit_review([self.service.pk])
        photo = Booking.objects.get(event=self.event, service=self.service)
        hall.refresh_from_db()
        self.assertEqual(photo.venue_location, hall.venue_location)
        self.assertEqual(photo.venue_maps_url, hall.venue_maps_url)
        self.assertEqual(Booking.objects.filter(event=self.event).count(), 2)
        self.assertFalse(event_progress(self.event)["all_accepted"])

    def test_rejected_venue_replaced_without_losing_plan(self):
        hall = self.stage_hall()
        reject_booking(actor=self.provider_user, booking_id=hall.pk, reason="غير متاح")
        alternative = self.make_hall("القاعة البديلة")
        self.assertTrue(event_progress(self.event)["venue_failed"])
        self.assertEqual(self.client.get(self.review_url).status_code, 302)
        with self.assertRaises(ValidationError):
            replace_rejected_venue(actor=self.customer, event=self.event, service=self.service)
        self.assertTrue(self.event.selected_services.filter(service=self.hall).exists())
        replace_rejected_venue(actor=self.customer, event=self.event, service=alternative)
        self.assertTrue(self.event.selected_services.filter(service=self.service).exists())
        self.assertFalse(self.event.selected_services.filter(service=self.hall).exists())
        self.submit_review([alternative.pk])
        hall.refresh_from_db()
        self.assertEqual(hall.status, Booking.Status.REJECTED)

    def test_rejected_venue_can_switch_to_private(self):
        hall = self.stage_hall()
        reject_booking(actor=self.provider_user, booking_id=hall.pk, reason="غير متاح")
        location = reverse("events:journey_location", args=[self.event.pk])
        response = self.client.post(location, {"venue_choice": "private", "location": "حي الياسمين"})
        self.assertRedirects(response, reverse("events:journey_needs", args=[self.event.pk]))
        self.event.refresh_from_db()
        self.assertFalse(self.event.selected_services.filter(service=self.hall).exists())
        self.assertTrue(event_progress(self.event)["venue_ready"])
        self.submit_review([self.service.pk])
        photo = Booking.objects.get(event=self.event, service=self.service)
        self.assertEqual(photo.venue_choice, "private")
        self.assertEqual(photo.venue_location, "حي الياسمين")

    def test_cannot_cancel_venue_while_dependent_active(self):
        hall = self.stage_hall()
        confirm_booking(actor=self.provider_user, booking_id=hall.pk)
        self.submit_review([self.service.pk])
        with self.assertRaises(ValidationError):
            cancel_booking(actor=self.customer, booking_id=hall.pk, reason="اختبار")
        hall.refresh_from_db()
        self.assertEqual(hall.status, Booking.Status.CONFIRMED)

    def test_individual_payment_is_blocked_for_coordinated_event(self):
        hall = self.stage_hall()
        confirm_booking(actor=self.provider_user, booking_id=hall.pk)
        with self.assertRaises(DemoPaymentError):
            simulate_payment(actor=self.customer, booking_id=hall.pk)
        self.assertFalse(DemoPayment.objects.exists())
        notification = Notification.objects.get(recipient=self.customer, deduplication_key=f"booking:{hall.pk}:confirmed")
        self.assertEqual(checkout_path_for_notification(notification), "")

    def test_email_summary_owned_only_and_contains_waiting_services(self):
        hall = self.stage_hall()
        notification = Notification.objects.get(recipient=self.customer, deduplication_key=f"booking:{hall.pk}:created")
        summary = coordination_email(notification)
        self.assertIn("waiting", [row["state"] for row in summary["rows"]])
        reject_booking(actor=self.provider_user, booking_id=hall.pk, reason="غير متاح")
        self.assertTrue(coordination_email(notification)["venue_failed"])
        notification.recipient = self.other_customer
        self.assertIsNone(coordination_email(notification))

    def test_no_get_side_effects_and_other_customer_cannot_replace(self):
        self.client.get(self.review_url)
        self.assertFalse(Booking.objects.exists())
        self.client.force_login(self.other_customer)
        url = reverse("events:journey_services", args=[self.event.pk])
        self.assertEqual(self.client.post(url, {"action": "replace_venue", "service_id": self.hall.pk}).status_code, 404)
