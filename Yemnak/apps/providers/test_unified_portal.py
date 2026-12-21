from django.test import TestCase
from django.urls import reverse
from apps.bookings.models import Booking
from apps.bookings.tests import BookingTestMixin
from apps.reviews.models import Review
from apps.services.test_provider_services import make_provider


class UnifiedProviderPortalTests(BookingTestMixin, TestCase):
    def setUp(self):
        self.client.force_login(self.provider_user)

    def test_provider_pages_use_shared_shell_without_admin_notification_routes(self):
        for name in ("dashboard", "profile", "profile_edit", "services", "bookings", "calendar", "analytics", "reviews"):
            with self.subTest(name=name):
                response = self.client.get(reverse("providers:" + name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'class="admin-body provider-body"')
                self.assertContains(response, 'id="public-notification"')
                self.assertNotContains(response, 'id="admin-notification-wrapper"')
                self.assertNotContains(response, reverse("dashboard:users_list"))

    def test_reviews_are_read_only_visible_and_owned(self):
        booking = self.submit()[0]
        Booking.objects.filter(pk=booking.pk).update(status=Booking.Status.COMPLETED)
        review = Review.objects.create(booking=booking, rating=5, comment="visible-provider-review")
        url = reverse("providers:reviews")
        self.assertContains(self.client.get(url), "visible-provider-review")
        detail_url = reverse("providers:booking_detail", args=[booking.pk])
        self.assertContains(self.client.get(detail_url), "visible-provider-review")
        other_user, _ = make_provider("another_portal_provider")
        self.client.force_login(other_user)
        self.assertNotContains(self.client.get(url), "visible-provider-review")
        self.client.force_login(self.provider_user)
        Review.objects.filter(pk=review.pk).update(is_visible=False)
        self.assertNotContains(self.client.get(url), "visible-provider-review")
        self.assertNotContains(self.client.get(detail_url), "visible-provider-review")
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_notification_page_layout_depends_on_role(self):
        url = reverse("notifications:list")
        self.assertContains(self.client.get(url), 'class="admin-body provider-body"')
        self.client.force_login(self.customer)
        self.assertNotContains(self.client.get(url), 'class="admin-body provider-body"')

    def test_coordinated_service_waits_for_matching_venue(self):
        booking = self.submit()[0]
        type(self.event).objects.filter(pk=self.event.pk).update(
            coordinated_booking=True, venue_choice="platform"
        )
        url = reverse("providers:booking_detail", args=[booking.pk])
        response = self.client.get(url)
        self.assertTrue(response.context["awaiting_venue"])
        self.assertNotContains(response, reverse("providers:booking_confirm", args=[booking.pk]))
        self.assertContains(response, reverse("providers:booking_reject", args=[booking.pk]))

    def test_analytics_counts_are_scoped(self):
        booking = self.submit()[0]
        url = reverse("providers:analytics")
        self.assertEqual(self.client.get(url).context["booking_count"], 1)
        other_user, _ = make_provider("analytics_other_provider")
        self.client.force_login(other_user)
        self.assertEqual(self.client.get(url).context["booking_count"], 0)
