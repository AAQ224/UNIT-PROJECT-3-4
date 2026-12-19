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



class CustomerDashboardImprovementTests(BookingTestMixin, TestCase):

    def test_all_booking_statuses_preserve_exact_amounts(self):

        from decimal import Decimal
        from django.db import transaction
        from django.utils import timezone

        from apps.bookings.models import Booking
        from apps.bookings.services import (
            confirm_booking,
            reject_booking,
            cancel_booking,
            complete_booking,
        )

        booking = self.submit()[0]

        amount = Decimal("1000.75")

        Booking.objects.filter(
            pk=booking.pk
        ).update(
            unit_price=amount,
            total_price=amount,
        )

        for status in Booking.Status:

            with self.subTest(status=status):

                with transaction.atomic():

                    if status == Booking.Status.CONFIRMED:

                        confirm_booking(
                            actor=self.provider_user,
                            booking_id=booking.pk,
                        )

                    elif status == Booking.Status.COMPLETED:

                        confirm_booking(
                            actor=self.provider_user,
                            booking_id=booking.pk,
                        )

                        Booking.objects.filter(
                            pk=booking.pk
                        ).update(
                            event_date=timezone.localdate()
                        )

                        complete_booking(
                            actor=self.provider_user,
                            booking_id=booking.pk,
                        )

                    elif status == Booking.Status.REJECTED:

                        reject_booking(
                            actor=self.provider_user,
                            booking_id=booking.pk,
                            reason="Provider unavailable",
                        )

                    elif status == Booking.Status.CANCELLED:

                        cancel_booking(
                            actor=self.customer,
                            booking_id=booking.pk,
                            reason="Customer changed plans",
                        )

                    data = get_customer_dashboard(
                        self.customer
                    )

                    rows = {
                        row["value"]: row
                        for row in data["status_rows"]
                    }

                    self.assertEqual(
                        rows[status]["count"],
                        1,
                    )

                    self.assertEqual(
                        rows[status]["total"],
                        amount,
                    )

                    for other_status in Booking.Status:

                        if other_status != status:

                            self.assertEqual(
                                rows[other_status]["count"],
                                0,
                            )

                            self.assertEqual(
                                rows[other_status]["total"],
                                Decimal("0.00"),
                            )

                    # Restore the original pending booking
                    # before testing the next transition.

                    transaction.set_rollback(True)


    def test_past_event_is_not_counted_as_upcoming(self):

        from datetime import timedelta
        from django.utils import timezone
        from apps.events.models import Event

        Event.objects.filter(
            pk=self.event.pk
        ).update(
            date=timezone.localdate() - timedelta(days=1)
        )

        data = get_customer_dashboard(
            self.customer
        )

        self.assertEqual(
            data["past_count"],
            1,
        )

        self.assertEqual(
            data["upcoming_count"],
            0,
        )

        self.assertIsNone(
            data["next_event"]
        )

        self.assertIsNone(
            data["next_event_status"]
        )


    def test_provider_cannot_access_customer_dashboard(self):

        self.client.force_login(
            self.provider_user
        )

        response = self.client.get(
            reverse("events:dashboard")
        )

        self.assertEqual(
            response.status_code,
            403,
        )
