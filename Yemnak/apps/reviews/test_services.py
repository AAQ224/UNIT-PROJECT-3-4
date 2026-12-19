from django.contrib.admin.models import LogEntry
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.bookings.models import Booking
from apps.bookings.services import (
    cancel_booking,
    complete_booking,
    confirm_booking,
)
from apps.bookings.tests import BookingTestMixin
from apps.notifications.models import Notification

from .models import Review
from .services import (
    ReviewError,
    can_review_booking,
    create_review,
    get_provider_rating_summary,
    get_service_rating_summary,
    hide_review,
    restore_review,
    update_review,
)


class ReviewServiceTests(BookingTestMixin, TestCase):
    def make_completed_booking(self):
        booking = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        Booking.objects.filter(pk=booking.pk).update(
            event_date=timezone.localdate()
        )
        return complete_booking(
            actor=self.provider_user, booking_id=booking.pk
        )

    def make_admin(self):
        return User.objects.create_user(
            username="admin_a",
            password="Pass12345!",
            is_superuser=True,
            is_staff=True,
        )

    def make_review(self, rating=4, comment="ممتاز"):
        booking = self.make_completed_booking()
        return create_review(
            actor=self.customer,
            booking_id=booking.pk,
            rating=rating,
            comment=comment,
        )

    def review_notifications(self):
        return Notification.objects.filter(
            notification_type=Notification.Type.REVIEW
        ).count()

    def test_owner_reviews_completed_booking(self):
        review = self.make_review()
        self.assertEqual(review.rating, 4)
        self.assertTrue(review.is_visible)
        self.assertEqual(review.booking.service, self.service)

    def test_pending_booking_cannot_be_reviewed(self):
        booking = self.submit()[0]
        with self.assertRaises(ReviewError):
            create_review(
                actor=self.customer, booking_id=booking.pk, rating=5
            )
        self.assertEqual(Review.objects.count(), 0)

    def test_confirmed_booking_cannot_be_reviewed(self):
        booking = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        with self.assertRaises(ReviewError):
            create_review(
                actor=self.customer, booking_id=booking.pk, rating=5
            )

    def test_cancelled_booking_cannot_be_reviewed(self):
        booking = self.submit()[0]
        cancel_booking(
            actor=self.customer, booking_id=booking.pk, reason="تغيرت الخطة"
        )
        with self.assertRaises(ReviewError):
            create_review(
                actor=self.customer, booking_id=booking.pk, rating=5
            )

    def test_other_customer_cannot_review(self):
        booking = self.make_completed_booking()
        with self.assertRaises(ReviewError):
            create_review(
                actor=self.other_customer, booking_id=booking.pk, rating=5
            )

    def test_provider_cannot_review(self):
        booking = self.make_completed_booking()
        with self.assertRaises(ReviewError):
            create_review(
                actor=self.provider_user, booking_id=booking.pk, rating=5
            )

    def test_only_one_review_per_booking(self):
        review = self.make_review()
        with self.assertRaises(ReviewError):
            create_review(
                actor=self.customer,
                booking_id=review.booking_id,
                rating=3,
            )
        self.assertEqual(Review.objects.count(), 1)
        self.assertEqual(self.review_notifications(), 1)

    def test_invalid_ratings_are_rejected(self):
        booking = self.make_completed_booking()
        for value in (0, 6, -1, "abc", None):
            with self.assertRaises(ReviewError):
                create_review(
                    actor=self.customer,
                    booking_id=booking.pk,
                    rating=value,
                )
        self.assertEqual(Review.objects.count(), 0)

    def test_boundary_ratings_are_accepted(self):
        review = self.make_review(rating=1)
        self.assertEqual(review.rating, 1)
        updated = update_review(
            actor=self.customer,
            review_id=review.pk,
            rating=5,
            comment="",
        )
        self.assertEqual(updated.rating, 5)

    def test_long_comment_is_rejected(self):
        booking = self.make_completed_booking()
        with self.assertRaises(ReviewError):
            create_review(
                actor=self.customer,
                booking_id=booking.pk,
                rating=5,
                comment="ا" * 1001,
            )

    def test_can_review_booking(self):
        booking = self.make_completed_booking()
        self.assertTrue(
            can_review_booking(actor=self.customer, booking=booking)
        )
        self.assertFalse(
            can_review_booking(actor=self.other_customer, booking=booking)
        )
        self.assertFalse(
            can_review_booking(actor=self.provider_user, booking=booking)
        )
        create_review(
            actor=self.customer, booking_id=booking.pk, rating=5
        )
        self.assertFalse(
            can_review_booking(actor=self.customer, booking=booking)
        )

    def test_creating_review_notifies_provider_once(self):
        self.make_review()
        self.assertEqual(self.review_notifications(), 1)

    def test_customer_edits_own_visible_review(self):
        review = self.make_review()
        updated = update_review(
            actor=self.customer,
            review_id=review.pk,
            rating=2,
            comment="تغير رأيي",
        )
        self.assertEqual(updated.rating, 2)
        self.assertEqual(updated.comment, "تغير رأيي")

    def test_other_users_cannot_edit_review(self):
        review = self.make_review()
        for actor in (self.other_customer, self.provider_user):
            with self.assertRaises(ReviewError):
                update_review(
                    actor=actor,
                    review_id=review.pk,
                    rating=1,
                    comment="",
                )
        review.refresh_from_db()
        self.assertEqual(review.rating, 4)

    def test_admin_hides_review_with_reason_and_log(self):
        review = self.make_review()
        admin = self.make_admin()
        hidden = hide_review(
            actor=admin, review_id=review.pk, reason="محتوى غير لائق"
        )
        self.assertFalse(hidden.is_visible)
        self.assertEqual(hidden.moderation_reason, "محتوى غير لائق")
        self.assertEqual(hidden.moderated_by, admin)
        self.assertIsNotNone(hidden.moderated_at)
        self.assertEqual(
            LogEntry.objects.filter(object_id=str(review.pk)).count(), 1
        )

    def test_hide_requires_reason(self):
        review = self.make_review()
        admin = self.make_admin()
        for reason in ("", "   ", None):
            with self.assertRaises(ReviewError):
                hide_review(
                    actor=admin, review_id=review.pk, reason=reason
                )
        review.refresh_from_db()
        self.assertTrue(review.is_visible)

    def test_non_admin_cannot_hide_or_restore(self):
        review = self.make_review()
        for actor in (
            self.customer,
            self.other_customer,
            self.provider_user,
        ):
            with self.assertRaises(ReviewError):
                hide_review(
                    actor=actor, review_id=review.pk, reason="سبب"
                )
        review.refresh_from_db()
        self.assertTrue(review.is_visible)

    def test_hidden_review_cannot_be_edited_by_customer(self):
        review = self.make_review()
        hide_review(
            actor=self.make_admin(), review_id=review.pk, reason="سبب"
        )
        with self.assertRaises(ReviewError):
            update_review(
                actor=self.customer,
                review_id=review.pk,
                rating=5,
                comment="",
            )
        review.refresh_from_db()
        self.assertFalse(review.is_visible)
        self.assertEqual(review.rating, 4)

    def test_restore_requires_reason_and_keeps_both_log_entries(self):
        review = self.make_review()
        admin = self.make_admin()
        hide_review(actor=admin, review_id=review.pk, reason="سبب الإخفاء")
        with self.assertRaises(ReviewError):
            restore_review(actor=admin, review_id=review.pk, reason="")
        restored = restore_review(
            actor=admin, review_id=review.pk, reason="سبب الاستعادة"
        )
        self.assertTrue(restored.is_visible)
        self.assertEqual(
            LogEntry.objects.filter(object_id=str(review.pk)).count(), 2
        )

    def test_hide_twice_is_refused(self):
        review = self.make_review()
        admin = self.make_admin()
        hide_review(actor=admin, review_id=review.pk, reason="سبب")
        with self.assertRaises(ReviewError):
            hide_review(actor=admin, review_id=review.pk, reason="سبب")

    def test_summary_is_empty_without_reviews(self):
        summary = get_service_rating_summary(self.service)
        self.assertIsNone(summary.average)
        self.assertEqual(summary.count, 0)
        provider_summary = get_provider_rating_summary(self.provider)
        self.assertIsNone(provider_summary.average)
        self.assertEqual(provider_summary.count, 0)

    def test_summary_counts_visible_reviews_only(self):
        review = self.make_review(rating=4)
        summary = get_service_rating_summary(self.service)
        self.assertEqual(summary.average, 4.0)
        self.assertEqual(summary.count, 1)
        self.assertEqual(
            get_provider_rating_summary(self.provider).count, 1
        )
        hide_review(
            actor=self.make_admin(), review_id=review.pk, reason="سبب"
        )
        summary = get_service_rating_summary(self.service)
        self.assertIsNone(summary.average)
        self.assertEqual(summary.count, 0)


    # ==========================================
    # STRICT RATING VALIDATION
    # ==========================================

    def test_fractional_and_boolean_ratings_are_rejected(self):

        booking = self.make_completed_booking()

        for rating in (True, False, 4.9, 3.5, "4.5"):

            with self.subTest(rating=rating):

                with self.assertRaises(ReviewError):

                    create_review(
                        actor=self.customer,
                        booking_id=booking.pk,
                        rating=rating,
                    )

        self.assertFalse(
            Review.objects.filter(booking=booking).exists()
        )


    def test_update_rejects_fractional_and_boolean_ratings(self):

        review = self.make_review(rating=4)

        for rating in (True, False, 2.9, "3.5"):

            with self.subTest(rating=rating):

                with self.assertRaises(ReviewError):

                    update_review(
                        actor=self.customer,
                        review_id=review.pk,
                        rating=rating,
                        comment="Invalid update",
                    )

        review.refresh_from_db()

        self.assertEqual(review.rating, 4)


    # ==========================================
    # FRESH CUSTOMER PERMISSIONS
    # ==========================================

    def test_inactive_stale_customer_cannot_create_review(self):

        booking = self.make_completed_booking()

        User.objects.filter(
            pk=self.customer.pk
        ).update(is_active=False)

        self.assertTrue(self.customer.is_active)

        with self.assertRaises(ReviewError):

            create_review(
                actor=self.customer,
                booking_id=booking.pk,
                rating=5,
            )

        self.assertFalse(
            Review.objects.filter(booking=booking).exists()
        )


    def test_changed_customer_role_cannot_create_review(self):

        booking = self.make_completed_booking()

        User.objects.filter(
            pk=self.customer.pk
        ).update(role=User.Role.PROVIDER)

        self.assertTrue(self.customer.is_customer)

        with self.assertRaises(ReviewError):

            create_review(
                actor=self.customer,
                booking_id=booking.pk,
                rating=5,
            )

        self.assertFalse(
            Review.objects.filter(booking=booking).exists()
        )


    def test_changed_customer_role_cannot_update_review(self):

        review = self.make_review(rating=4)

        User.objects.filter(
            pk=self.customer.pk
        ).update(role=User.Role.PROVIDER)

        with self.assertRaises(ReviewError):

            update_review(
                actor=self.customer,
                review_id=review.pk,
                rating=1,
                comment="Unauthorized update",
            )

        review.refresh_from_db()

        self.assertEqual(review.rating, 4)


    # ==========================================
    # FRESH ADMIN PERMISSIONS
    # ==========================================

    def test_inactive_stale_admin_cannot_hide_review(self):

        review = self.make_review()

        admin = self.make_admin()

        User.objects.filter(
            pk=admin.pk
        ).update(is_active=False)

        self.assertTrue(admin.is_platform_admin)

        with self.assertRaises(ReviewError):

            hide_review(
                actor=admin,
                review_id=review.pk,
                reason="Unauthorized moderation",
            )

        review.refresh_from_db()

        self.assertTrue(review.is_visible)

        self.assertIsNone(review.moderated_by)


    def test_demoted_stale_admin_cannot_restore_review(self):

        review = self.make_review()

        admin = self.make_admin()

        hide_review(
            actor=admin,
            review_id=review.pk,
            reason="Initial moderation",
        )

        User.objects.filter(
            pk=admin.pk
        ).update(
            is_superuser=False,
            is_staff=False,
        )

        self.assertTrue(admin.is_platform_admin)

        with self.assertRaises(ReviewError):

            restore_review(
                actor=admin,
                review_id=review.pk,
                reason="Unauthorized restoration",
            )

        review.refresh_from_db()

        self.assertFalse(review.is_visible)

        self.assertEqual(
            review.moderation_reason,
            "Initial moderation",
        )
