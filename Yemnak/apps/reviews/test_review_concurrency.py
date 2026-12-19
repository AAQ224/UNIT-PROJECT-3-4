
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.contrib.admin.models import LogEntry
from django.contrib.contenttypes.models import ContentType
from django.db import (
    close_old_connections,
    connection,
    connections,
)
from django.test import TransactionTestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.bookings.models import Booking
from apps.bookings.services import (
    confirm_booking,
    complete_booking,
)
from apps.bookings.test_fixtures import ensure_booking_test_categories
from apps.bookings.tests import BookingTestMixin
from apps.notifications.models import Notification

from .models import Review
from .services import (
    ReviewError,
    create_review,
    update_review,
    hide_review,
    restore_review,
)


class ReviewConcurrencyTests(
    BookingTestMixin,
    TransactionTestCase,
):

    THREAD_TIMEOUT = 30

    # ==========================================
    # TEST SETUP
    # ==========================================

    def setUp(self):

        super().setUp()

        if connection.vendor != "sqlite":
            self.skipTest(
                "SQLite-specific concurrency tests."
            )

        ensure_booking_test_categories()

        type(self).setUpTestData()

        self.admin = User.objects.create_user(
            username="review_concurrency_admin",
            password="TestPass123!",
            is_staff=True,
            is_superuser=True,
        )

        self.other_admin = User.objects.create_user(
            username="review_concurrency_admin_2",
            password="TestPass123!",
            is_staff=True,
            is_superuser=True,
        )

        self.assertFalse(
            connection.in_atomic_block
        )


    # ==========================================
    # THREAD EXECUTION
    # ==========================================

    def run_concurrently(self, *operations):

        barrier = Barrier(
            len(operations),
            timeout=self.THREAD_TIMEOUT,
        )

        def worker(operation):

            close_old_connections()

            try:

                connections["default"].ensure_connection()

                barrier.wait()

                try:

                    result = operation()

                    return "success", result.pk

                except Exception as error:

                    return "error", error

            finally:

                connections.close_all()

        with ThreadPoolExecutor(
            max_workers=len(operations)
        ) as executor:

            futures = [
                executor.submit(worker, operation)
                for operation in operations
            ]

            return [
                future.result(timeout=self.THREAD_TIMEOUT)
                for future in futures
            ]


    # ==========================================
    # HELPERS
    # ==========================================

    def assert_one_success(self, results):

        successes = [
            result
            for result in results
            if result[0] == "success"
        ]

        failures = [
            result
            for result in results
            if result[0] == "error"
        ]

        self.assertEqual(
            len(successes),
            1,
            results,
        )

        self.assertEqual(
            len(failures),
            1,
            results,
        )

        self.assertIsInstance(
            failures[0][1],
            ReviewError,
        )

        return successes[0][1]


    def make_completed_booking(self):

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

        return complete_booking(
            actor=self.provider_user,
            booking_id=booking.pk,
        )


    def make_review(self):

        booking = self.make_completed_booking()

        return create_review(
            actor=self.customer,
            booking_id=booking.pk,
            rating=4,
            comment="Original review",
        )


    def audit_logs(self, review):

        return LogEntry.objects.filter(
            content_type=ContentType.objects.get_for_model(Review),
            object_id=str(review.pk),
        )


    def review_notifications(self, review):

        return Notification.objects.filter(
            notification_type=Notification.Type.REVIEW,
            deduplication_key__startswith=f"review:{review.pk}:",
        )


    # ==========================================
    # CONCURRENT REVIEW CREATION
    # ==========================================

    def test_simultaneous_creation_creates_only_one_review(self):

        booking = self.make_completed_booking()

        results = self.run_concurrently(

            lambda: create_review(
                actor=self.customer,
                booking_id=booking.pk,
                rating=5,
                comment="First request",
            ),

            lambda: create_review(
                actor=self.customer,
                booking_id=booking.pk,
                rating=3,
                comment="Second request",
            ),
        )

        review_id = self.assert_one_success(
            results
        )

        self.assertEqual(
            Review.objects.filter(
                booking=booking
            ).count(),
            1,
        )

        review = Review.objects.get(
            pk=review_id
        )

        self.assertIn(
            (review.rating, review.comment),
            [
                (5, "First request"),
                (3, "Second request"),
            ],
        )

        self.assertEqual(
            self.review_notifications(review).count(),
            1,
        )

        self.assertEqual(
            self.audit_logs(review).count(),
            0,
        )


    # ==========================================
    # CONCURRENT UPDATE VS HIDE
    # ==========================================

    def test_simultaneous_update_and_hide_preserve_valid_state(self):

        review = self.make_review()

        updating, hiding = self.run_concurrently(

            lambda: update_review(
                actor=self.customer,
                review_id=review.pk,
                rating=2,
                comment="Updated review",
            ),

            lambda: hide_review(
                actor=self.admin,
                review_id=review.pk,
                reason="Administrative moderation",
            ),
        )

        self.assertEqual(
            hiding[0],
            "success",
            (updating, hiding),
        )

        review.refresh_from_db()

        self.assertFalse(
            review.is_visible
        )

        self.assertEqual(
            review.moderated_by_id,
            self.admin.pk,
        )

        if updating[0] == "success":

            # The customer updated before moderation.

            self.assertEqual(
                review.rating,
                2,
            )

            self.assertEqual(
                review.comment,
                "Updated review",
            )

        else:

            # Moderation acquired the write lock first.

            self.assertEqual(
                updating[0],
                "error",
            )

            self.assertIsInstance(
                updating[1],
                ReviewError,
            )

            self.assertEqual(
                review.rating,
                4,
            )

            self.assertEqual(
                review.comment,
                "Original review",
            )

        self.assertEqual(
            self.audit_logs(review).count(),
            1,
        )

        self.assertEqual(
            self.review_notifications(review).count(),
            2,
        )


    # ==========================================
    # CONCURRENT ADMINISTRATIVE HIDING
    # ==========================================

    def test_simultaneous_hide_creates_only_one_decision(self):

        review = self.make_review()

        results = self.run_concurrently(

            lambda: hide_review(
                actor=self.admin,
                review_id=review.pk,
                reason="First admin decision",
            ),

            lambda: hide_review(
                actor=self.other_admin,
                review_id=review.pk,
                reason="Second admin decision",
            ),
        )

        self.assert_one_success(
            results
        )

        review.refresh_from_db()

        self.assertFalse(
            review.is_visible
        )

        self.assertIn(
            (
                review.moderated_by_id,
                review.moderation_reason,
            ),
            [
                (
                    self.admin.pk,
                    "First admin decision",
                ),
                (
                    self.other_admin.pk,
                    "Second admin decision",
                ),
            ],
        )

        self.assertEqual(
            self.audit_logs(review).count(),
            1,
        )

        log = self.audit_logs(review).get()

        self.assertEqual(
            log.user_id,
            review.moderated_by_id,
        )

        self.assertEqual(
            self.review_notifications(review).count(),
            2,
        )

        self.assertEqual(
            self.review_notifications(review).filter(
                deduplication_key__startswith=(
                    f"review:{review.pk}:hidden:"
                )
            ).count(),
            1,
        )


    # ==========================================
    # CONCURRENT ADMINISTRATIVE RESTORATION
    # ==========================================

    def test_simultaneous_restore_creates_only_one_decision(self):

        review = self.make_review()

        hide_review(
            actor=self.admin,
            review_id=review.pk,
            reason="Initial hide decision",
        )

        results = self.run_concurrently(

            lambda: restore_review(
                actor=self.admin,
                review_id=review.pk,
                reason="First restore decision",
            ),

            lambda: restore_review(
                actor=self.other_admin,
                review_id=review.pk,
                reason="Second restore decision",
            ),
        )

        self.assert_one_success(
            results
        )

        review.refresh_from_db()

        self.assertTrue(
            review.is_visible
        )

        self.assertIn(
            (
                review.moderated_by_id,
                review.moderation_reason,
            ),
            [
                (
                    self.admin.pk,
                    "First restore decision",
                ),
                (
                    self.other_admin.pk,
                    "Second restore decision",
                ),
            ],
        )

        self.assertEqual(
            self.audit_logs(review).count(),
            2,
        )

        self.assertEqual(
            self.review_notifications(review).count(),
            3,
        )

        self.assertEqual(
            self.review_notifications(review).filter(
                deduplication_key__startswith=(
                    f"review:{review.pk}:restored:"
                )
            ).count(),
            1,
        )
