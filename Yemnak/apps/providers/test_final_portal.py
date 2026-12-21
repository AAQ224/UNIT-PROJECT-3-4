from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.bookings.models import Booking
from apps.bookings.tests import BookingTestMixin
from apps.reviews.models import Review
from apps.services.models import Service


class FinalProviderPortalTests(BookingTestMixin, TestCase):
    def setUp(self):
        self.client.force_login(self.provider_user)

    def dashboard(self):
        return self.client.get(reverse("providers:dashboard"))

    def test_latest_booking_activity_is_real(self):
        self.assertEqual(list(self.dashboard().context["recent_activity"]), [])
        booking = self.submit()[0]
        response = self.dashboard()
        self.assertEqual(list(response.context["recent_activity"]), [booking])
        self.assertContains(response, reverse("providers:booking_detail", args=[booking.pk]))

    def test_visible_rating_on_dashboard_and_public_profile(self):
        booking = self.submit()[0]
        Booking.objects.filter(pk=booking.pk).update(status=Booking.Status.COMPLETED)
        review = Review.objects.create(booking=booking, rating=4)
        stat = self.dashboard().context["stats"][-1]
        self.assertEqual(stat["value"], 4)
        self.assertEqual(stat["rating_count"], 1)
        public_url = reverse("providers:public_profile", args=[self.provider.pk])
        self.assertEqual(self.client.get(public_url).context["rating"], 4)
        Review.objects.filter(pk=review.pk).update(is_visible=False)
        self.assertIsNone(self.dashboard().context["stats"][-1]["value"])
        self.assertIsNone(self.client.get(public_url).context["rating"])

    def test_public_rating_excludes_unpublished_service(self):
        booking = self.submit()[0]
        Booking.objects.filter(pk=booking.pk).update(status=Booking.Status.COMPLETED)
        Review.objects.create(booking=booking, rating=5)
        Service.objects.filter(pk=self.service.pk).update(status=Service.Status.DRAFT)
        public_url = reverse("providers:public_profile", args=[self.provider.pk])
        self.assertIsNone(self.client.get(public_url).context["rating"])
        self.assertEqual(self.dashboard().context["stats"][0]["value"], 0)

    def test_private_map_link_only_on_owner_profile(self):
        type(self.provider).objects.filter(pk=self.provider.pk).update(
            latitude=Decimal("24.123456"), longitude=Decimal("46.123456"),
            address="private-address-test",
        )
        response = self.client.get(reverse("providers:profile"))
        self.assertIn("24.123456,46.123456", response.context["maps_url"])
        public = self.client.get(reverse("providers:public_profile", args=[self.provider.pk]))
        self.assertNotContains(public, "24.123456")
        self.assertNotContains(public, "private-address-test")

    def test_public_service_links_to_details(self):
        response = self.client.get(reverse("providers:public_profile", args=[self.provider.pk]))
        self.assertContains(response, reverse("services:detail", args=[self.service.pk]))
