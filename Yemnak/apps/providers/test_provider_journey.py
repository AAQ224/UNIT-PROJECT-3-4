from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.tests import BookingTestMixin
from apps.reviews.models import Review
from apps.services.models import Service
from apps.services.provider_views import visibility_note
from apps.services.test_provider_services import make_provider

Status = Booking.Status


class ProviderJourneyTests(BookingTestMixin, TestCase):
    """One provider, from the first visit to a completed and reviewed booking."""

    def setUp(self):
        self.client.force_login(self.provider_user)

    def cell(self, day):
        month = f"{day.year}-{day.month:02d}"
        response = self.client.get(
            reverse("providers:calendar"),
            {"service": self.service.pk, "month": month},
        )
        self.assertEqual(response.status_code, 200)
        for row in response.context["rows"]:
            for cell in row:
                if cell["date"] == day and cell["in_month"]:
                    return cell
        raise AssertionError(f"{day} not shown")

    def url(self, name, booking):
        return reverse(f"providers:{name}", args=[booking.pk])

    def test_full_provider_journey(self):
        day = self.event.date

        # 1. Every main page opens for a provider with no bookings yet.
        for name in ("dashboard", "services", "calendar", "bookings", "analytics"):
            with self.subTest(page=name):
                response = self.client.get(reverse(f"providers:{name}"))
                self.assertEqual(response.status_code, 200)
        self.assertEqual(self.cell(day)["state"], "available")

        # 2. A customer request arrives: dashboard, list and calendar all see it.
        booking = self.submit()[0]
        response = self.client.get(reverse("providers:dashboard"))
        self.assertEqual([b.pk for b in response.context["recent_requests"]], [booking.pk])
        self.assertContains(self.client.get(reverse("providers:bookings")), self.url("booking_detail", booking))
        cell = self.cell(day)
        self.assertEqual((cell["state"], cell["pending"]), ("available", 1))
        detail = self.client.get(self.url("booking_detail", booking))
        self.assertContains(detail, self.url("booking_confirm", booking))
        self.assertContains(detail, self.url("booking_reject", booking))

        # 3. The provider confirms: the day becomes booked with the customer name.
        self.client.post(self.url("booking_confirm", booking))
        booking.refresh_from_db()
        self.assertEqual(booking.status, Status.CONFIRMED)
        cell = self.cell(day)
        self.assertEqual(cell["state"], "booked")
        self.assertEqual(cell["who"], "customer_a")
        self.assertEqual(self.cell(day)["pending"], 0)

        # 4. Completing is only offered on the day of the event.
        detail = self.client.get(self.url("booking_detail", booking))
        self.assertNotContains(detail, self.url("booking_complete", booking))
        Booking.objects.filter(pk=booking.pk).update(event_date=timezone.localdate())
        detail = self.client.get(self.url("booking_detail", booking))
        self.assertContains(detail, self.url("booking_complete", booking))
        self.client.post(self.url("booking_complete", booking))
        booking.refresh_from_db()
        self.assertEqual(booking.status, Status.COMPLETED)

        # 5. A visible review shows up in the analytics rating column.
        Review.objects.create(booking=booking, rating=5)
        response = self.client.get(reverse("providers:analytics"))
        row = response.context["rows"][0]
        self.assertEqual(row["confirmed"], 1)
        self.assertEqual(row["rating_count"], 1)
        self.assertEqual(row["rating_average"], 5)

    def test_reject_needs_a_reason_and_frees_the_day(self):
        booking = self.submit()[0]
        self.client.post(self.url("booking_reject", booking), {"reason": ""})
        booking.refresh_from_db()
        self.assertEqual(booking.status, Status.PENDING)
        self.client.post(self.url("booking_reject", booking), {"reason": "busy that day"})
        booking.refresh_from_db()
        self.assertEqual(booking.status, Status.REJECTED)
        self.assertEqual(self.cell(self.event.date)["state"], "available")

    def test_another_provider_sees_and_changes_nothing(self):
        booking = self.submit()[0]
        other, _ = make_provider("journey_other")
        self.client.force_login(other)
        self.assertEqual(self.client.get(self.url("booking_detail", booking)).status_code, 404)
        self.client.post(self.url("booking_confirm", booking))
        booking.refresh_from_db()
        self.assertEqual(booking.status, Status.PENDING)
        response = self.client.get(
            reverse("providers:calendar"), {"service": self.service.pk}
        )
        self.assertNotEqual(response.context["service"], self.service)


class SuspendedServiceViewsTests(BookingTestMixin, TestCase):
    REASON = "policy-reason-xyz"

    def setUp(self):
        self.client.force_login(self.provider_user)

    def suspend(self):
        Service.objects.filter(pk=self.service.pk).update(
            moderation_status="suspended",
            moderation_reason=self.REASON,
            moderated_at=timezone.now(),
        )
        self.service.refresh_from_db()

    def test_active_service_has_no_suspension_badge(self):
        response = self.client.get(reverse("providers:services"))
        self.assertNotContains(response, "pv-badge-danger")

    def test_list_marks_suspended_service(self):
        self.suspend()
        response = self.client.get(reverse("providers:services"))
        self.assertContains(response, "pv-badge-danger")

    def test_preview_shows_the_reason_to_the_owner(self):
        self.suspend()
        response = self.client.get(
            reverse("providers:service_preview", args=[self.service.pk])
        )
        self.assertContains(response, self.REASON)

    def test_preview_of_active_service_has_no_reason_block(self):
        response = self.client.get(
            reverse("providers:service_preview", args=[self.service.pk])
        )
        self.assertNotContains(response, self.REASON)

    def test_calendar_banner_explains_the_suspension(self):
        self.suspend()
        response = self.client.get(
            reverse("providers:calendar"), {"service": self.service.pk}
        )
        self.assertContains(response, "cal-banner")
        self.assertEqual(
            response.context["ineligible_reason"], visibility_note(self.service)
        )
