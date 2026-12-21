from datetime import timedelta
from django.test import TestCase
from django.urls import reverse
from apps.bookings.tests import BookingTestMixin
from apps.bookings.models import Booking
from apps.events.models import Event, EventService


class ProviderBookingTableTests(BookingTestMixin, TestCase):
    def test_provider_table_paginates_and_keeps_status(self):
        for i in range(11):
            event = Event.objects.create(owner=self.customer, title=f"Table event {i}", event_type="graduation", date=self.event.date + timedelta(days=i), city=self.event.city, venue_choice="private", location="test", guests_count=20)
            EventService.objects.create(event=event, service=self.service, quantity=1)
            self.submit(event=event)
        self.client.force_login(self.provider_user)
        url = reverse("providers:bookings")
        response = self.client.get(url, {"status": Booking.Status.PENDING})
        self.assertContains(response, 'class="sv-table pv-bookings-table"')
        self.assertEqual(len(response.context["page"].object_list), 10)
        self.assertContains(response, 'status=pending&amp;page=2')
        response = self.client.get(url, {"status": Booking.Status.PENDING, "page": 2})
        self.assertEqual(len(response.context["page"].object_list), 1)
