from django.test import TestCase
from django.urls import reverse

from apps.events.models import EventService

from .models import Booking
from .tests import BookingTestMixin


class CustomerBookingViewsTests(BookingTestMixin, TestCase):
    def login(self, user=None):
        self.client.login(
            username=(user or self.customer).username,
            password="Pass12345!",
        )

    def review_url(self):
        return reverse("events:journey_review", args=[self.event.pk])

    def submit_url(self):
        return reverse("bookings:submit", args=[self.event.pk])

    def messages_of(self, response):
        return [str(message) for message in response.context["messages"]]

    def post_review(self, review):
        return self.client.post(
            self.submit_url(),
            {
                "submission_id": review.context["submission_id"],
                "review_token": review.context["review_token"],
                "acknowledged_token": review.context["acknowledged_token"],
            },
        )

    def test_review_page_shows_service(self):
        self.login()
        response = self.client.get(self.review_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "تصوير احترافي")
        self.assertTrue(response.context["review_token"])

    def test_review_page_hidden_from_other_customer(self):
        self.login(self.other_customer)
        response = self.client.get(self.review_url())
        self.assertEqual(response.status_code, 404)

    def test_review_without_selections_redirects_to_services(self):
        EventService.objects.filter(event=self.event).delete()
        self.login()
        response = self.client.get(self.review_url())
        self.assertRedirects(
            response,
            reverse("events:journey_services", args=[self.event.pk]),
            fetch_redirect_response=False,
        )

    def test_submit_creates_booking_and_redirects_to_list(self):
        self.login()
        review = self.client.get(self.review_url())
        response = self.post_review(review)
        self.assertRedirects(response, reverse("bookings:list"))
        booking = Booking.objects.get(event=self.event)
        self.assertEqual(booking.status, Booking.Status.PENDING)
        self.assertEqual(booking.service_name, "تصوير احترافي")

    def test_submit_twice_does_not_duplicate(self):
        self.login()
        review = self.client.get(self.review_url())
        self.post_review(review)
        self.post_review(review)
        self.assertEqual(Booking.objects.filter(event=self.event).count(), 1)

    def test_submit_with_bad_token_is_rejected(self):
        self.login()
        review = self.client.get(self.review_url())
        response = self.client.post(
            self.submit_url(),
            {
                "submission_id": review.context["submission_id"],
                "review_token": "bad-token",
                "acknowledged_token": "",
            },
            follow=True,
        )
        self.assertFalse(Booking.objects.filter(event=self.event).exists())
        self.assertTrue(self.messages_of(response))

    def test_submit_with_bad_submission_id_is_rejected(self):
        self.login()
        review = self.client.get(self.review_url())
        self.client.post(
            self.submit_url(),
            {
                "submission_id": "not-a-uuid",
                "review_token": review.context["review_token"],
                "acknowledged_token": "",
            },
        )
        self.assertFalse(Booking.objects.filter(event=self.event).exists())

    def test_submit_requires_post(self):
        self.login()
        response = self.client.get(self.submit_url())
        self.assertEqual(response.status_code, 405)

    def test_submit_by_other_customer_is_404(self):
        self.login(self.other_customer)
        response = self.client.post(self.submit_url(), {})
        self.assertEqual(response.status_code, 404)

    def test_list_shows_own_bookings(self):
        self.submit()
        self.login()
        response = self.client.get(reverse("bookings:list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "تصوير احترافي")

    def test_list_hides_bookings_of_other_customer(self):
        self.submit()
        self.login(self.other_customer)
        response = self.client.get(reverse("bookings:list"))
        self.assertNotContains(response, "تصوير احترافي")

    def test_list_filters_by_status(self):
        self.submit()
        self.login()
        response = self.client.get(reverse("bookings:list"), {"status": "cancelled"})
        self.assertEqual(len(response.context["bookings"]), 0)
        response = self.client.get(reverse("bookings:list"), {"status": "pending"})
        self.assertEqual(len(response.context["bookings"]), 1)

    def test_list_ignores_invalid_status(self):
        self.submit()
        self.login()
        response = self.client.get(reverse("bookings:list"), {"status": "hack"})
        self.assertEqual(len(response.context["bookings"]), 1)

    def test_list_requires_login(self):
        response = self.client.get(reverse("bookings:list"))
        self.assertEqual(response.status_code, 302)

    def test_detail_for_owner(self):
        booking = self.submit()[0]
        self.login()
        response = self.client.get(reverse("bookings:detail", args=[booking.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "تصوير احترافي")
        self.assertTrue(response.context["can_cancel"])

    def test_detail_hidden_from_other_customer(self):
        booking = self.submit()[0]
        self.login(self.other_customer)
        response = self.client.get(reverse("bookings:detail", args=[booking.pk]))
        self.assertEqual(response.status_code, 404)

    def test_cancel_pending_booking(self):
        booking = self.submit()[0]
        self.login()
        response = self.client.post(
            reverse("bookings:cancel", args=[booking.pk]),
            {"reason": "تغيرت الخطة"},
        )
        self.assertRedirects(response, reverse("bookings:detail", args=[booking.pk]))
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)
        self.assertEqual(booking.cancellation_reason, "تغيرت الخطة")

    def test_cancel_requires_reason(self):
        booking = self.submit()[0]
        self.login()
        self.client.post(reverse("bookings:cancel", args=[booking.pk]), {"reason": "  "})
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.PENDING)

    def test_cancel_by_other_customer_is_rejected(self):
        booking = self.submit()[0]
        self.login(self.other_customer)
        response = self.client.post(
            reverse("bookings:cancel", args=[booking.pk]),
            {"reason": "محاولة"},
        )
        self.assertIn(response.status_code, (403, 404))
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.PENDING)

    def test_cancel_requires_post(self):
        booking = self.submit()[0]
        self.login()
        response = self.client.get(reverse("bookings:cancel", args=[booking.pk]))
        self.assertEqual(response.status_code, 405)

    def test_cancelled_booking_has_no_cancel_form(self):
        booking = self.submit()[0]
        self.login()
        self.client.post(
            reverse("bookings:cancel", args=[booking.pk]),
            {"reason": "تغيرت الخطة"},
        )
        response = self.client.get(reverse("bookings:detail", args=[booking.pk]))
        self.assertFalse(response.context["can_cancel"])
        self.assertNotContains(response, 'name="reason"')