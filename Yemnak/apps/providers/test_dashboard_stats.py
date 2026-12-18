from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.services import confirm_booking
from apps.bookings.tests import BookingTestMixin

from .dashboard_stats import booking_totals, service_performance


class DashboardStatsTests(BookingTestMixin, TestCase):
    def setUp(self):
        self.client.force_login(self.provider_user)

    def test_empty_totals(self):
        totals = booking_totals(self.provider_user)
        self.assertEqual(totals["pending"], 0)
        self.assertEqual(totals["value"], Decimal("0"))

    def test_pending_counted_but_not_valued(self):
        self.submit()
        totals = booking_totals(self.provider_user)
        self.assertEqual(totals["pending"], 1)
        self.assertEqual(totals["confirmed"], 0)
        self.assertEqual(totals["value"], Decimal("0"))

    def test_confirmed_counted_and_valued(self):
        booking = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        totals = booking_totals(self.provider_user)
        self.assertEqual(totals["pending"], 0)
        self.assertEqual(totals["confirmed"], 1)
        self.assertEqual(totals["value"], Decimal("1000.00"))

    def test_customer_gets_no_stats(self):
        self.submit()
        totals = booking_totals(self.customer)
        self.assertEqual(totals["pending"], 0)

    def test_dashboard_renders_with_and_without_bookings(self):
        url = reverse("providers:dashboard")
        self.assertEqual(self.client.get(url).status_code, 200)
        booking = self.submit()[0]
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["recent_requests"]), [booking])
        self.assertEqual(list(response.context["upcoming"]), [])

    def test_upcoming_lists_confirmed_future_events(self):
        booking = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        response = self.client.get(reverse("providers:dashboard"))
        self.assertEqual([b.pk for b in response.context["upcoming"]], [booking.pk])
        Booking.objects.filter(pk=booking.pk).update(
            event_date=timezone.localdate() - timedelta(days=1)
        )
        response = self.client.get(reverse("providers:dashboard"))
        self.assertEqual(list(response.context["upcoming"]), [])

    def test_analytics_rows(self):
        url = reverse("providers:analytics")
        self.assertEqual(self.client.get(url).context["rows"], [])
        booking = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        rows = service_performance(self.provider_user)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["total"], 1)
        self.assertEqual(rows[0]["value"], Decimal("1000.00"))
        self.assertEqual(self.client.get(url).status_code, 200)
