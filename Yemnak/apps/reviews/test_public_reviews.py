
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.bookings.models import Booking
from apps.bookings.services import (
    confirm_booking,
    complete_booking,
)
from apps.bookings.tests import BookingTestMixin

from .public_selectors import (
    get_visible_service_reviews,
    get_service_rating_summaries,
)

from .services import (
    create_review,
    hide_review,
)


class PublicReviewTests(BookingTestMixin, TestCase):

    def make_review(self):

        booking = self.submit()[0]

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

        return create_review(
            actor=self.customer,
            booking_id=booking.pk,
            rating=5,
            comment="Visible public review",
        )


    def make_admin(self):

        return User.objects.create_user(
            username="public_review_admin",
            password="TestPass123!",
            is_staff=True,
            is_superuser=True,
        )


    def detail_url(self):

        return reverse(
            "services:detail",
            args=[self.service.pk],
        )


    def test_service_without_reviews_has_empty_summary(self):

        response = self.client.get(
            self.detail_url()
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        summary = response.context["rating_summary"]

        self.assertIsNone(summary.average)

        self.assertEqual(summary.count, 0)

        self.assertContains(
            response,
            "لا توجد تقييمات بعد",
        )


    def test_visible_review_appears_in_service_detail(self):

        self.make_review()

        response = self.client.get(
            self.detail_url()
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertContains(
            response,
            "Visible public review",
        )

        summary = response.context["rating_summary"]

        self.assertEqual(summary.average, 5.0)

        self.assertEqual(summary.count, 1)


    def test_hidden_review_is_excluded_from_service_detail(self):

        review = self.make_review()

        hide_review(
            actor=self.make_admin(),
            review_id=review.pk,
            reason="Private moderation reason",
        )

        response = self.client.get(
            self.detail_url()
        )

        self.assertNotContains(
            response,
            "Visible public review",
        )

        self.assertNotContains(
            response,
            "Private moderation reason",
        )

        summary = response.context["rating_summary"]

        self.assertEqual(summary.count, 0)

        self.assertIsNone(summary.average)

        self.assertEqual(
            response.context["review_page"].paginator.count,
            0,
        )


    def test_public_review_selector_excludes_hidden_reviews(self):

        review = self.make_review()

        self.assertEqual(
            list(
                get_visible_service_reviews(
                    service=self.service
                ).values_list("pk", flat=True)
            ),
            [review.pk],
        )

        hide_review(
            actor=self.make_admin(),
            review_id=review.pk,
            reason="Hidden",
        )

        self.assertFalse(
            get_visible_service_reviews(
                service=self.service
            ).exists()
        )


    def test_service_list_has_rating_summary(self):

        self.make_review()

        response = self.client.get(
            reverse("services:list")
        )

        self.assertEqual(response.status_code, 200)

        service = next(
            item
            for item in response.context["page_obj"]
            if item.pk == self.service.pk
        )

        self.assertEqual(
            service.rating_summary.average,
            5.0,
        )

        self.assertEqual(
            service.rating_summary.count,
            1,
        )


    def test_bulk_rating_summaries_use_one_query(self):

        self.make_review()

        service_ids = [
            self.service.pk,
            -1,
            -2,
        ]

        with self.assertNumQueries(1):

            summaries = get_service_rating_summaries(
                service_ids=service_ids,
            )

        self.assertEqual(
            summaries[self.service.pk].average,
            5.0,
        )

        self.assertEqual(
            summaries[self.service.pk].count,
            1,
        )

        self.assertEqual(
            summaries[-1].count,
            0,
        )


    def test_empty_bulk_summary_requires_no_queries(self):

        with self.assertNumQueries(0):

            result = get_service_rating_summaries(
                service_ids=[]
            )

        self.assertEqual(result, {})


    def test_bulk_summary_excludes_hidden_reviews(self):

        review = self.make_review()

        hide_review(
            actor=self.make_admin(),
            review_id=review.pk,
            reason="Hidden",
        )

        summaries = get_service_rating_summaries(
            service_ids=[self.service.pk],
        )

        summary = summaries[self.service.pk]

        self.assertEqual(summary.count, 0)

        self.assertIsNone(summary.average)
