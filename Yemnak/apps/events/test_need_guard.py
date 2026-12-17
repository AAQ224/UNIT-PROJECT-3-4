from django.test import TestCase
from django.urls import reverse

from apps.bookings.tests import BookingTestMixin

from .models import EventNeed, EventService
from .needs import ensure_event_needs


class NeedGuardTests(BookingTestMixin, TestCase):
    def setUp(self):
        ensure_event_needs(self.event)
        self.need = EventNeed.objects.get(event=self.event, category="photography")
        self.url = reverse("events:journey_needs", args=[self.event.pk])
        self.client.login(username=self.customer.username, password="Pass12345!")

    def post(self, status, confirm=False, need=None):
        need = need or self.need
        data = {f"need_{need.pk}": status}
        if confirm:
            data["confirm_removal"] = "on"
        return self.client.post(self.url, data)

    def selection_exists(self):
        return EventService.objects.filter(
            event=self.event, service=self.service
        ).exists()

    def test_release_with_selection_asks_for_confirmation(self):
        response = self.post("skipped")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "confirm_removal")
        self.need.refresh_from_db()
        self.assertNotEqual(self.need.status, "skipped")
        self.assertTrue(self.selection_exists())

    def test_release_with_confirmation_removes_selection(self):
        response = self.post("skipped", confirm=True)
        self.assertRedirects(
            response,
            reverse("events:journey_services", args=[self.event.pk]),
        )
        self.need.refresh_from_db()
        self.assertEqual(self.need.status, "skipped")
        self.assertFalse(self.selection_exists())

    def test_prepared_also_requires_confirmation(self):
        response = self.post("prepared")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(self.selection_exists())

    def test_release_is_blocked_when_booking_is_active(self):
        self.submit()
        response = self.client.post(
            self.url,
            {f"need_{self.need.pk}": "skipped", "confirm_removal": "on"},
            follow=True,
        )
        self.need.refresh_from_db()
        self.assertNotEqual(self.need.status, "skipped")
        self.assertTrue(self.selection_exists())
        messages = [str(message) for message in response.context["messages"]]
        self.assertTrue(any("حجزاً قائماً" in message for message in messages))

    def test_needed_status_keeps_selection(self):
        response = self.post("needed")
        self.assertRedirects(
            response,
            reverse("events:journey_services", args=[self.event.pk]),
        )
        self.need.refresh_from_db()
        self.assertEqual(self.need.status, "needed")
        self.assertTrue(self.selection_exists())

    def test_release_without_selection_is_saved_directly(self):
        EventService.objects.filter(event=self.event).delete()
        response = self.post("skipped")
        self.assertRedirects(
            response,
            reverse("events:journey_services", args=[self.event.pk]),
        )
        self.need.refresh_from_db()
        self.assertEqual(self.need.status, "skipped")

    def test_invalid_status_is_ignored(self):
        original = self.need.status
        self.post("hack")
        self.need.refresh_from_db()
        self.assertEqual(self.need.status, original)

    def test_other_customer_gets_404(self):
        self.client.logout()
        self.client.login(
            username=self.other_customer.username,
            password="Pass12345!",
        )
        response = self.post("skipped", confirm=True)
        self.assertEqual(response.status_code, 404)
        self.assertTrue(self.selection_exists())