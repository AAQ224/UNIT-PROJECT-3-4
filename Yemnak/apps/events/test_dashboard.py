from django.test import TestCase
from django.urls import reverse

from apps.bookings.tests import BookingTestMixin
from apps.events.dashboard_services import get_customer_dashboard


class CustomerDashboardServiceTests(BookingTestMixin, TestCase):
    def rows(self, data):
        return {row["value"]: row for row in data["status_rows"]}

    def test_empty_dashboard_has_all_statuses_with_zero(self):
        data = get_customer_dashboard(self.other_customer)

        self.assertEqual(data["total_count"], 0)
        self.assertEqual(data["latest_bookings"], [])
        self.assertEqual(len(data["status_rows"]), 5)
        for row in data["status_rows"]:
            self.assertEqual(row["count"], 0)
            self.assertEqual(row["total"], 0)

    def test_pending_booking_is_counted_with_total(self):
        self.submit()

        data = get_customer_dashboard(self.customer)
        rows = self.rows(data)

        self.assertEqual(rows["pending"]["count"], 1)
        self.assertEqual(rows["pending"]["total"], 1000)
        self.assertEqual(rows["confirmed"]["count"], 0)
        self.assertEqual(len(data["latest_bookings"]), 1)

    def test_other_customer_does_not_see_bookings(self):
        self.submit()

        data = get_customer_dashboard(self.other_customer)

        self.assertEqual(self.rows(data)["pending"]["count"], 0)
        self.assertEqual(data["latest_bookings"], [])

    def test_total_events_counts_own_events_only(self):
        self.assertEqual(get_customer_dashboard(self.customer)["total_count"], 1)
        self.assertEqual(get_customer_dashboard(self.other_customer)["total_count"], 0)


class CustomerDashboardViewTests(BookingTestMixin, TestCase):
    def test_dashboard_page_shows_for_customer(self):
        self.submit()
        self.client.force_login(self.customer)

        response = self.client.get(reverse("events:dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "حجوزاتي حسب الحالة")
        self.assertContains(response, "تصوير احترافي")

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse("events:dashboard"))

        self.assertEqual(response.status_code, 302)
