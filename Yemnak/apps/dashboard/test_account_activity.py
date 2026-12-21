from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.bookings.models import Booking
from apps.bookings.tests import BookingTestMixin
from apps.reviews.models import Review
from apps.providers.models import ProviderProfile


class AdminAccountActivityTests(BookingTestMixin, TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            username="activity_admin", is_staff=True, is_superuser=True,
        )
        self.booking = self.submit()[0]
        Booking.objects.filter(pk=self.booking.pk).update(status=Booking.Status.COMPLETED)
        self.review = Review.objects.create(booking=self.booking, rating=4, is_visible=False)
        self.client.force_login(self.admin)

    def test_provider_detail_shows_booking_and_hidden_review(self):
        response = self.client.get(reverse("dashboard:provider_detail", args=[self.provider.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["activity_booking_page"]), [self.booking])
        self.assertEqual(list(response.context["activity_review_page"]), [self.review])
        self.assertEqual(response.context["activity_review_statistics"]["hidden"], 1)
        self.assertIsNone(response.context["activity_review_statistics"]["average"])
        self.assertContains(response, reverse("dashboard:booking_detail", args=[self.booking.pk]))
        self.assertContains(response, reverse("dashboard:review_detail", args=[self.review.pk]))

    def test_user_activity_is_scoped_to_customer_or_provider_account(self):
        for account in (self.customer, self.provider_user):
            response = self.client.get(reverse("dashboard:user_detail", args=[account.pk]))
            self.assertEqual(list(response.context["activity_booking_page"]), [self.booking])
            self.assertEqual(list(response.context["activity_review_page"]), [self.review])
        response = self.client.get(reverse("dashboard:user_detail", args=[self.other_customer.pk]))
        self.assertEqual(list(response.context["activity_booking_page"]), [])
        self.assertEqual(list(response.context["activity_review_page"]), [])

    def test_unrelated_provider_has_no_activity(self):
        user = get_user_model().objects.create_user(username="activity_other_provider", role="provider")
        profile = ProviderProfile.objects.create(user=user, business_name="مزود آخر")
        response = self.client.get(reverse("dashboard:provider_detail", args=[profile.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["activity_booking_page"]), [])
        self.assertEqual(list(response.context["activity_review_page"]), [])

    def test_actions_links_and_protected_admin(self):
        response = self.client.get(reverse("dashboard:users_list"))
        self.assertContains(response, reverse("dashboard:user_detail", args=[self.customer.pk]))
        self.assertContains(response, reverse("dashboard:user_edit", args=[self.customer.pk]))
        self.assertContains(response, reverse("dashboard:user_detail", args=[self.customer.pk]) + "#account-status-panel")
        self.assertNotContains(response, reverse("dashboard:user_edit", args=[self.admin.pk]))

    def test_activity_requires_admin(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("dashboard:provider_detail", args=[self.provider.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard:user_detail", args=[self.customer.pk])).status_code, 403)
