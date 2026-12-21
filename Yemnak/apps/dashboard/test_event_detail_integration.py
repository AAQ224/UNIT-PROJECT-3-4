from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.bookings.demo_payment import simulate_payment
from apps.bookings.services import confirm_booking
from apps.bookings.tests import BookingTestMixin
from apps.events.models import Event, EventService


class AdminEventDetailIntegrationTests(BookingTestMixin, TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            username="event_detail_admin", password="test123",
            is_staff=True, is_superuser=True,
        )
        self.client.force_login(self.admin)
        self.url = reverse("dashboard:event_detail", args=[self.event.pk])

    def other_event(self):
        return Event.objects.create(
            owner=self.other_customer, title="مناسبة منفصلة",
            event_type="graduation", date=self.event.date + timedelta(days=1),
            city="الرياض", venue_choice="private", location="موقع آخر",
            guests_count=25,
        )

    def test_selected_services_are_visible_before_booking(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["event_bookings"]), [])
        self.assertEqual(
            list(response.context["selected_services"].values_list("service_id", flat=True)),
            [self.service.pk],
        )
        self.assertContains(response, "لا توجد حجوزات لهذه المناسبة")
        self.assertContains(response, self.service.name)

    def test_booking_details_and_simulated_payment(self):
        booking = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        simulate_payment(actor=self.customer, booking_id=booking.pk)
        booking.refresh_from_db()
        response = self.client.get(self.url)
        self.assertEqual(list(response.context["event_bookings"]), [booking])
        self.assertContains(response, reverse("dashboard:booking_detail", args=[booking.pk]))
        self.assertContains(response, booking.get_status_display())
        self.assertContains(response, "تمت المحاكاة")
        self.assertNotContains(response, "بانتظار ربط نظام الحجوزات")

    def test_other_event_bookings_and_selections_are_excluded(self):
        other = self.other_event()
        EventService.objects.create(event=other, service=self.service, quantity=1)
        booking = self.submit(actor=self.other_customer, event=other)[0]
        response = self.client.get(self.url)
        self.assertEqual(list(response.context["event_bookings"]), [])
        self.assertEqual(list(response.context["selected_services"].values_list("event_id", flat=True)), [self.event.pk])
        self.assertNotContains(response, reverse("dashboard:booking_detail", args=[booking.pk]))

    def test_empty_event_and_permissions(self):
        empty = self.other_event()
        response = self.client.get(reverse("dashboard:event_detail", args=[empty.pk]))
        self.assertContains(response, "لا توجد خدمات مختارة حاليًا")
        self.assertContains(response, "لا توجد حجوزات لهذه المناسبة")
        for user in (self.customer, self.provider_user):
            self.client.force_login(user)
            self.assertEqual(self.client.get(self.url).status_code, 403)
