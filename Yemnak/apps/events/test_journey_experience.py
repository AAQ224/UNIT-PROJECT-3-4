from django.test import TestCase
from django.urls import reverse
from unittest.mock import patch

from apps.bookings.models import Booking, DemoPayment
from apps.bookings.services import confirm_booking
from apps.bookings.tests import BookingTestMixin


class JourneyExperienceTests(BookingTestMixin, TestCase):
    def setUp(self):
        self.client.force_login(self.customer)
        self.location_url = reverse("events:journey_location", args=[self.event.pk])
        self.review_url = reverse("events:journey_review", args=[self.event.pk])
        self.hub_url = reverse("events:event_detail", args=[self.event.pk])

    def test_card_enters_manual_or_prefilled_ai(self):
        response = self.client.get(reverse("events:start", args=["graduation"]))
        self.assertContains(response, reverse("main:ai_planner") + "?occasion=graduation")
        self.assertEqual(response.context["form"].initial["city"], "الرياض")
        with patch("apps.main.gemini_client.choose_services") as choose:
            response = self.client.get(reverse("main:ai_planner"), {"occasion": "graduation"})
            self.assertEqual(response.context["form"].initial["event_type"], "graduation")
            choose.assert_not_called()

    def test_location_displays_conditional_controls_and_keeps_server_validation(self):
        response = self.client.get(self.location_url)
        self.assertContains(response, "data-venue-private")
        self.assertContains(response, "data-venue-form")
        response = self.client.post(self.location_url, {"venue_choice": "private"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        response = self.client.post(self.location_url, {"venue_choice": "later"})
        self.assertRedirects(response, reverse("events:journey_needs", args=[self.event.pk]))
        self.event.refresh_from_db()
        self.assertEqual(self.event.venue_choice, "later")
        self.assertEqual(self.event.location, "")
        self.assertEqual(self.event.location_maps_url, "")

    def test_quote_print_is_read_only_and_scoped(self):
        response = self.client.get(self.review_url, {"print": "1"})
        self.assertTemplateUsed(response, "events/documents/quote.html")
        self.assertContains(response, "عرض سعر تقديري")
        self.assertContains(response, self.service.name)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertFalse(Booking.objects.exists())
        self.client.force_login(self.other_customer)
        self.assertEqual(self.client.get(self.review_url, {"print": "1"}).status_code, 404)

    def test_hub_shows_only_owned_bookings(self):
        booking = self.submit()[0]
        response = self.client.get(self.hub_url)
        self.assertContains(response, booking.service_name)
        self.assertEqual(response.context["active_count"], 1)
        self.assertEqual(response.context["accepted_count"], 0)
        self.assertEqual(response.context["booking_total"], booking.total_price)
        self.client.force_login(self.other_customer)
        self.assertEqual(self.client.get(self.hub_url).status_code, 404)

    def test_receipt_requires_record_and_owner(self):
        booking = self.submit()[0]
        url = reverse("bookings:demo_payment", args=[booking.pk])
        self.assertEqual(self.client.get(url, {"print": "1"}).status_code, 404)
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        self.client.post(url)
        receipt = DemoPayment.objects.get(booking=booking)
        response = self.client.get(url, {"print": "1"})
        self.assertTemplateUsed(response, "bookings/demo_receipt_print.html")
        self.assertContains(response, str(receipt.reference))
        self.assertEqual(DemoPayment.objects.count(), 1)
        self.client.force_login(self.other_customer)
        self.assertEqual(self.client.get(url, {"print": "1"}).status_code, 404)
