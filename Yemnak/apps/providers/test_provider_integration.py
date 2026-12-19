import uuid
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.tests import BookingTestMixin
from apps.reviews.models import Review
from apps.services.models import Service
from apps.services.provider_views import visibility_note
from apps.services.test_provider_services import add_service, make_provider

from .booking_views import venue_context
from .dashboard_stats import service_performance

Status = Booking.Status


class ProviderIntegrationMixin(BookingTestMixin):
    def make_venue_booking(self, status=Status.PENDING):
        owner, profile = make_provider(f"hall_{uuid.uuid4().hex[:8]}")
        hall = add_service(
            profile, "Hall X", category="wedding-halls",
            status=Service.Status.PUBLISHED,
        )
        extra = {}
        if status == Status.REJECTED:
            extra["rejection_reason"] = "busy"
        if status == Status.CANCELLED:
            extra["cancellation_reason"] = "changed"
        booking = Booking.objects.create(
            event=self.event, service=hall, submission_id=uuid.uuid4(),
            status=status, unit_price=Decimal("5000.00"),
            pricing_unit=hall.pricing_unit, quantity=1,
            total_price=Decimal("5000.00"), event_date=self.event.date,
            event_city=self.event.city, guests_count=self.event.guests_count,
            venue_choice="private", service_name=hall.name,
            provider_name=profile.business_name, **extra,
        )
        return owner, booking

    def detail(self, booking):
        return self.client.get(reverse("providers:booking_detail", args=[booking.pk]))


class VenueContextTests(ProviderIntegrationMixin, TestCase):
    def setUp(self):
        self.client.force_login(self.provider_user)
        self.booking = self.submit()[0]

    def test_private_venue_has_no_context(self):
        info = venue_context(self.booking)
        self.assertIsNone(info["venue_booking"])
        self.assertEqual(info["linked_count"], 0)
        self.assertNotContains(self.detail(self.booking), "bk-context")

    def test_other_service_sees_pending_venue_status(self):
        _, venue = self.make_venue_booking(Status.PENDING)
        response = self.detail(self.booking)
        self.assertEqual(response.context["venue_info"]["venue_booking"].pk, venue.pk)
        self.assertContains(response, "Hall X")
        self.assertContains(response, "bk-context")
        self.assertNotContains(response, "bk-note-warn")

    def test_rejected_venue_shows_warning(self):
        self.make_venue_booking(Status.REJECTED)
        self.assertContains(self.detail(self.booking), "bk-note-warn")

    def test_cancelled_venue_shows_warning(self):
        self.make_venue_booking(Status.CANCELLED)
        self.assertContains(self.detail(self.booking), "bk-note-warn")

    def test_active_venue_booking_wins_over_old_rejected_one(self):
        self.make_venue_booking(Status.REJECTED)
        _, active = self.make_venue_booking(Status.CONFIRMED)
        info = venue_context(self.booking)
        self.assertEqual(info["venue_booking"].pk, active.pk)

    def test_venue_provider_sees_only_a_count_of_linked_requests(self):
        owner, venue = self.make_venue_booking(Status.PENDING)
        self.client.force_login(owner)
        response = self.detail(venue)
        info = response.context["venue_info"]
        self.assertTrue(info["is_venue"])
        self.assertEqual(info["linked_count"], 1)
        self.assertIsNone(info["venue_booking"])
        # No name or detail of the other provider's service is exposed.
        self.assertNotContains(response, self.service.name)
        self.assertNotContains(response, self.provider.business_name)

    def test_closed_linked_bookings_are_not_counted(self):
        owner, venue = self.make_venue_booking(Status.PENDING)
        Booking.objects.filter(pk=self.booking.pk).update(
            status=Status.REJECTED, rejection_reason="no"
        )
        self.assertEqual(venue_context(venue)["linked_count"], 0)

    def test_venue_of_another_event_is_ignored(self):
        _, venue = self.make_venue_booking(Status.PENDING)
        other_event = type(self.event).objects.create(
            owner=self.other_customer, title="x", event_type="graduation",
            date=self.event.date, city="x", venue_choice="private",
            location="y", guests_count=10,
        )
        Booking.objects.filter(pk=venue.pk).update(event=other_event)
        self.assertIsNone(venue_context(self.booking)["venue_booking"])


class RatingInAnalyticsTests(ProviderIntegrationMixin, TestCase):
    def setUp(self):
        self.client.force_login(self.provider_user)
        self.booking = self.submit()[0]
        Booking.objects.filter(pk=self.booking.pk).update(
            status=Status.COMPLETED, completed_at=timezone.now()
        )
        self.booking.refresh_from_db()

    def test_no_reviews_gives_zero_count(self):
        row = service_performance(self.provider_user)[0]
        self.assertEqual(row["rating_count"], 0)
        self.assertIsNone(row["rating_average"])
        self.assertEqual(self.client.get(reverse("providers:analytics")).status_code, 200)

    def test_visible_review_counts(self):
        Review.objects.create(booking=self.booking, rating=4)
        row = service_performance(self.provider_user)[0]
        self.assertEqual(row["rating_count"], 1)
        self.assertEqual(row["rating_average"], 4)
        self.assertContains(self.client.get(reverse("providers:analytics")), "4.0")

    def test_hidden_review_is_not_counted(self):
        Review.objects.create(booking=self.booking, rating=1, is_visible=False)
        row = service_performance(self.provider_user)[0]
        self.assertEqual(row["rating_count"], 0)

    def test_other_providers_reviews_are_not_mixed_in(self):
        owner, venue = self.make_venue_booking(Status.COMPLETED)
        Review.objects.create(booking=venue, rating=5)
        row = service_performance(self.provider_user)[0]
        self.assertEqual(row["rating_count"], 0)
        hall_row = service_performance(owner)[0]
        self.assertEqual(hall_row["rating_count"], 1)


class CalendarReasonTests(ProviderIntegrationMixin, TestCase):
    def setUp(self):
        self.client.force_login(self.provider_user)
        self.url = reverse("providers:calendar")

    def get(self):
        return self.client.get(f"{self.url}?service={self.service.pk}")

    def test_no_reason_when_eligible(self):
        response = self.get()
        self.assertNotContains(response, "cal-banner")
        self.assertEqual(response.context["ineligible_reason"], "")

    def test_draft_reason_is_shown(self):
        Service.objects.filter(pk=self.service.pk).update(status=Service.Status.DRAFT)
        self.service.refresh_from_db()
        reason = visibility_note(self.service)
        self.assertTrue(reason)
        response = self.get()
        self.assertContains(response, "cal-banner")
        self.assertEqual(response.context["ineligible_reason"], reason)
        self.assertContains(response, reason)

    def test_unapproved_provider_reason_is_shown(self):
        type(self.provider).objects.filter(pk=self.provider.pk).update(
            verification_status=type(self.provider).Verification.PENDING
        )
        self.service.refresh_from_db()
        response = self.get()
        self.assertContains(response, "cal-banner")
        self.assertTrue(response.context["ineligible_reason"])
