from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.bookings.models import Booking
from apps.bookings.services import complete_booking, confirm_booking
from apps.bookings.tests import BookingTestMixin

from .models import Review
from .services import create_review, hide_review


class ReviewViewTests(BookingTestMixin, TestCase):
    def make_completed_booking(self):
        booking = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        Booking.objects.filter(pk=booking.pk).update(
            event_date=timezone.localdate()
        )
        return complete_booking(
            actor=self.provider_user, booking_id=booking.pk
        )

    def make_review(self, booking=None):
        booking = booking or self.make_completed_booking()
        return create_review(
            actor=self.customer,
            booking_id=booking.pk,
            rating=4,
            comment="ممتاز",
        )

    def make_admin(self):
        return User.objects.create_user(
            username="admin_a",
            password="Pass12345!",
            is_superuser=True,
            is_staff=True,
        )

    def create_url(self, booking):
        return reverse("reviews:create", args=[booking.pk])

    def update_url(self, review):
        return reverse("reviews:update", args=[review.pk])

    def detail_url(self, booking):
        return reverse("bookings:detail", args=[booking.pk])

    def test_anonymous_user_is_redirected(self):
        booking = self.make_completed_booking()
        response = self.client.get(self.create_url(booking))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Review.objects.count(), 0)

    def test_create_page_opens_for_owner(self):
        booking = self.make_completed_booking()
        self.client.force_login(self.customer)
        response = self.client.get(self.create_url(booking))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Review.objects.count(), 0)

    def test_owner_creates_review(self):
        booking = self.make_completed_booking()
        self.client.force_login(self.customer)
        response = self.client.post(
            self.create_url(booking),
            {"rating": "5", "comment": "رائع"},
        )
        self.assertRedirects(response, self.detail_url(booking))
        review = Review.objects.get()
        self.assertEqual(review.rating, 5)
        self.assertEqual(review.comment, "رائع")

    def test_invalid_rating_shows_form_again(self):
        booking = self.make_completed_booking()
        self.client.force_login(self.customer)
        for value in ("0", "6", "", "abc"):
            response = self.client.post(
                self.create_url(booking),
                {"rating": value, "comment": ""},
            )
            self.assertEqual(response.status_code, 200)
        self.assertEqual(Review.objects.count(), 0)

    def test_pending_booking_redirects_to_detail(self):
        booking = self.submit()[0]
        self.client.force_login(self.customer)
        response = self.client.post(
            self.create_url(booking),
            {"rating": "5", "comment": ""},
        )
        self.assertRedirects(response, self.detail_url(booking))
        self.assertEqual(Review.objects.count(), 0)

    def test_other_customer_gets_404(self):
        booking = self.make_completed_booking()
        self.client.force_login(self.other_customer)
        response = self.client.post(
            self.create_url(booking),
            {"rating": "5", "comment": ""},
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(Review.objects.count(), 0)

    def test_provider_cannot_create_review(self):
        booking = self.make_completed_booking()
        self.client.force_login(self.provider_user)
        response = self.client.post(
            self.create_url(booking),
            {"rating": "5", "comment": ""},
        )
        self.assertNotEqual(response.status_code, 200)
        self.assertEqual(Review.objects.count(), 0)

    def test_second_review_is_refused(self):
        review = self.make_review()
        self.client.force_login(self.customer)
        response = self.client.post(
            self.create_url(review.booking),
            {"rating": "1", "comment": ""},
        )
        self.assertRedirects(response, self.detail_url(review.booking))
        self.assertEqual(Review.objects.count(), 1)
        review.refresh_from_db()
        self.assertEqual(review.rating, 4)

    def test_update_page_shows_current_values(self):
        review = self.make_review()
        self.client.force_login(self.customer)
        response = self.client.get(self.update_url(review))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ممتاز")

    def test_owner_updates_review(self):
        review = self.make_review()
        self.client.force_login(self.customer)
        response = self.client.post(
            self.update_url(review),
            {"rating": "2", "comment": "تغير رأيي"},
        )
        self.assertRedirects(response, self.detail_url(review.booking))
        review.refresh_from_db()
        self.assertEqual(review.rating, 2)
        self.assertEqual(review.comment, "تغير رأيي")

    def test_other_customer_cannot_update(self):
        review = self.make_review()
        self.client.force_login(self.other_customer)
        response = self.client.post(
            self.update_url(review),
            {"rating": "1", "comment": ""},
        )
        self.assertEqual(response.status_code, 404)
        review.refresh_from_db()
        self.assertEqual(review.rating, 4)

    def test_hidden_review_cannot_be_updated(self):
        review = self.make_review()
        hide_review(
            actor=self.make_admin(),
            review_id=review.pk,
            reason="محتوى غير لائق",
        )
        self.client.force_login(self.customer)
        response = self.client.post(
            self.update_url(review),
            {"rating": "5", "comment": "نشر مرة ثانية"},
        )
        self.assertRedirects(response, self.detail_url(review.booking))
        review.refresh_from_db()
        self.assertFalse(review.is_visible)
        self.assertEqual(review.rating, 4)

    def test_detail_shows_review_button_for_completed_booking(self):
        booking = self.make_completed_booking()
        self.client.force_login(self.customer)
        response = self.client.get(self.detail_url(booking))
        self.assertContains(response, self.create_url(booking))

    def test_detail_hides_review_button_for_pending_booking(self):
        booking = self.submit()[0]
        self.client.force_login(self.customer)
        response = self.client.get(self.detail_url(booking))
        self.assertNotContains(response, self.create_url(booking))

    def test_detail_shows_review_and_edit_link(self):
        review = self.make_review()
        self.client.force_login(self.customer)
        response = self.client.get(self.detail_url(review.booking))
        self.assertContains(response, "ممتاز")
        self.assertContains(response, self.update_url(review))
        self.assertNotContains(response, self.create_url(review.booking))

    def test_detail_hides_moderation_reason_from_owner(self):
        review = self.make_review()
        hide_review(
            actor=self.make_admin(),
            review_id=review.pk,
            reason="محتوى غير لائق",
        )
        self.client.force_login(self.customer)
        response = self.client.get(self.detail_url(review.booking))
        self.assertContains(response, "مخفي")
        self.assertNotContains(response, "محتوى غير لائق")
        self.assertNotContains(response, self.update_url(review))