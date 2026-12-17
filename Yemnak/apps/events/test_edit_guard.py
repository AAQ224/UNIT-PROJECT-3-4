from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.services import (
    cancel_booking,
    complete_booking,
    confirm_booking,
)
from apps.bookings.tests import BookingTestMixin

from .forms import EventForm
from .journey_forms import JourneyDetailsForm, JourneyLocationForm


class EventEditGuardTests(BookingTestMixin, TestCase):
    def event_data(self, **overrides):
        data = {
            "title": "حفل تخرج",
            "event_type": "graduation",
            "date": self.event.date.isoformat(),
            "location": "حي النرجس",
            "guests_count": 50,
            "budget": "",
            "notes": "",
        }
        data.update(overrides)
        return data

    def details_data(self, **overrides):
        data = {
            "event_type": "graduation",
            "title": "حفل تخرج",
            "date": self.event.date.isoformat(),
            "city": "الرياض",
            "guests_count": 50,
            "budget": "",
        }
        data.update(overrides)
        return data

    def later_date(self):
        return (timezone.localdate() + timedelta(days=40)).isoformat()

    def test_no_bookings_allows_changes(self):
        form = EventForm(
            self.event_data(date=self.later_date(), guests_count=80),
            instance=self.event,
        )
        self.assertTrue(form.is_valid(), form.errors)

    def test_open_booking_blocks_date_change(self):
        self.submit()
        form = EventForm(
            self.event_data(date=self.later_date()), instance=self.event
        )
        self.assertFalse(form.is_valid())
        self.assertTrue(form.non_field_errors())

    def test_open_booking_blocks_guests_change(self):
        self.submit()
        form = EventForm(self.event_data(guests_count=80), instance=self.event)
        self.assertFalse(form.is_valid())

    def test_open_booking_blocks_location_change(self):
        self.submit()
        form = EventForm(self.event_data(location="حي ثاني"), instance=self.event)
        self.assertFalse(form.is_valid())

    def test_open_booking_allows_title_change(self):
        self.submit()
        form = EventForm(self.event_data(title="عنوان جديد"), instance=self.event)
        self.assertTrue(form.is_valid(), form.errors)

    def test_journey_details_blocks_city_change(self):
        self.submit()
        form = JourneyDetailsForm(
            self.details_data(city="جدة"), instance=self.event
        )
        self.assertFalse(form.is_valid())

    def test_journey_details_allows_budget_change(self):
        self.submit()
        form = JourneyDetailsForm(
            self.details_data(budget="9000"), instance=self.event
        )
        self.assertTrue(form.is_valid(), form.errors)

    def test_journey_location_blocks_venue_change(self):
        self.submit()
        form = JourneyLocationForm(
            {"venue_choice": "later", "location": ""}, instance=self.event
        )
        self.assertFalse(form.is_valid())

    def test_confirmed_booking_also_blocks(self):
        booking = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        form = EventForm(
            self.event_data(date=self.later_date()), instance=self.event
        )
        self.assertFalse(form.is_valid())

    def test_cancelled_booking_allows_changes(self):
        booking = self.submit()[0]
        cancel_booking(actor=self.customer, booking_id=booking.pk, reason="سبب")
        form = EventForm(
            self.event_data(date=self.later_date()), instance=self.event
        )
        self.assertTrue(form.is_valid(), form.errors)

    def test_completed_booking_allows_changes(self):
        booking = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        Booking.objects.filter(pk=booking.pk).update(
            event_date=timezone.localdate()
        )
        complete_booking(actor=self.provider_user, booking_id=booking.pk)
        form = EventForm(
            self.event_data(date=self.later_date()), instance=self.event
        )
        self.assertTrue(form.is_valid(), form.errors)





from django.urls import reverse

from .models import Event


class EventDeleteGuardTests(BookingTestMixin, TestCase):
    def test_delete_blocked_when_event_has_booking(self):
        self.submit()
        self.client.force_login(self.customer)
        response = self.client.post(
            reverse("events:event_delete", args=[self.event.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Event.objects.filter(pk=self.event.pk).exists())

    def test_delete_allowed_without_bookings(self):
        self.client.force_login(self.customer)
        response = self.client.post(
            reverse("events:event_delete", args=[self.event.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Event.objects.filter(pk=self.event.pk).exists())