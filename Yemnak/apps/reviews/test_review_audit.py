
from unittest import mock
from uuid import UUID

from django.contrib.admin.models import LogEntry
from django.contrib.contenttypes.models import ContentType
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.bookings.models import Booking
from apps.bookings.services import (
    confirm_booking,
    complete_booking,
)
from apps.bookings.tests import BookingTestMixin
from apps.notifications.models import Notification
from apps.notifications.domain_events import (
    notify_review_created,
    notify_review_moderated,
)

from .models import Review
from .services import (
    ReviewError,
    create_review,
    hide_review,
    restore_review,
)


class ReviewAuditTests(BookingTestMixin, TestCase):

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
            rating=5,
            comment="Excellent",
        )


    def make_admin(self):

        return User.objects.create_user(
            username="review_audit_admin",
            password="TestPassword123!",
            is_staff=True,
            is_superuser=True,
        )


    def audit_logs(self, review):

        return LogEntry.objects.filter(
            content_type=ContentType.objects.get_for_model(Review),
            object_id=str(review.pk),
        ).order_by("pk")


    def review_notifications(self, review=None):

        queryset = Notification.objects.filter(
            notification_type=Notification.Type.REVIEW,
        )

        if review is not None:

            queryset = queryset.filter(
                deduplication_key__startswith=f"review:{review.pk}:"
            )

        return queryset


    # ==========================================
    # CREATION NOTIFICATION
    # ==========================================

    def test_review_creation_notification_is_idempotent(self):

        review = self.make_review()

        notify_review_created(review)

        notify_review_created(review)

        notifications = self.review_notifications(review)

        self.assertEqual(
            notifications.count(),
            1,
        )

        notification = notifications.get()

        self.assertEqual(
            notification.recipient_id,
            self.provider_user.pk,
        )

        self.assertEqual(
            notification.sender_id,
            self.customer.pk,
        )

        self.assertEqual(
            notification.deduplication_key,
            f"review:{review.pk}:created",
        )


    # ==========================================
    # MODERATION AUDIT TRAIL
    # ==========================================

    def test_hide_and_restore_share_transition_ids_with_notifications(self):

        review = self.make_review()

        admin = self.make_admin()

        hide_review(
            actor=admin,
            review_id=review.pk,
            reason="Hide reason",
        )

        restore_review(
            actor=admin,
            review_id=review.pk,
            reason="Restore reason",
        )

        logs = list(
            self.audit_logs(review)
        )

        self.assertEqual(len(logs), 2)

        transition_ids = []

        for log, event in zip(
            logs,
            ("hidden", "restored"),
        ):

            transition_id = log.change_message.rsplit(
                "Transition ID: ",
                1,
            )[1].strip()

            UUID(transition_id)

            transition_ids.append(transition_id)

            self.assertEqual(
                log.user_id,
                admin.pk,
            )

            notification = self.review_notifications(
                review
            ).get(
                deduplication_key=(
                    f"review:{review.pk}:{event}:{transition_id}"
                )
            )

            self.assertEqual(
                notification.recipient_id,
                self.customer.pk,
            )

            self.assertEqual(
                notification.sender_id,
                admin.pk,
            )

        self.assertNotEqual(
            transition_ids[0],
            transition_ids[1],
        )

        self.assertEqual(
            self.review_notifications(review).count(),
            3,
        )

        review.refresh_from_db()

        self.assertTrue(review.is_visible)

        self.assertEqual(
            review.moderation_reason,
            "Restore reason",
        )


    # ==========================================
    # DUPLICATE MODERATION
    # ==========================================

    def test_duplicate_hide_creates_no_additional_logs_or_notifications(self):

        review = self.make_review()

        admin = self.make_admin()

        hide_review(
            actor=admin,
            review_id=review.pk,
            reason="Initial decision",
        )

        with self.assertRaises(ReviewError):

            hide_review(
                actor=admin,
                review_id=review.pk,
                reason="Duplicate decision",
            )

        self.assertEqual(
            self.audit_logs(review).count(),
            1,
        )

        self.assertEqual(
            self.review_notifications(review).count(),
            2,
        )

        review.refresh_from_db()

        self.assertFalse(review.is_visible)

        self.assertEqual(
            review.moderation_reason,
            "Initial decision",
        )


    # ==========================================
    # REVIEW CREATION ROLLBACK
    # ==========================================

    def test_notification_failure_rolls_back_review_creation(self):

        booking = self.make_completed_booking()

        before = self.review_notifications().count()

        def fail_after_notification(review):

            notify_review_created(review)

            raise RuntimeError(
                "Simulated notification failure"
            )

        with mock.patch(
            "apps.reviews.services.notify_review_created",
            side_effect=fail_after_notification,
        ):

            with self.assertRaises(RuntimeError):

                create_review(
                    actor=self.customer,
                    booking_id=booking.pk,
                    rating=5,
                    comment="Must roll back",
                )

        self.assertFalse(
            Review.objects.filter(
                booking=booking
            ).exists()
        )

        self.assertEqual(
            self.review_notifications().count(),
            before,
        )


    # ==========================================
    # MODERATION ROLLBACK
    # ==========================================

    def test_notification_failure_rolls_back_moderation_and_audit_log(self):

        review = self.make_review()

        admin = self.make_admin()

        before = self.review_notifications(
            review
        ).count()

        def fail_after_notification(review, transition_id):

            notify_review_moderated(
                review,
                transition_id,
            )

            raise RuntimeError(
                "Simulated moderation failure"
            )

        with mock.patch(
            "apps.reviews.services.notify_review_moderated",
            side_effect=fail_after_notification,
        ):

            with self.assertRaises(RuntimeError):

                hide_review(
                    actor=admin,
                    review_id=review.pk,
                    reason="Must roll back",
                )

        review.refresh_from_db()

        self.assertTrue(review.is_visible)

        self.assertIsNone(review.moderated_by)

        self.assertIsNone(review.moderated_at)

        self.assertEqual(
            review.moderation_reason,
            "",
        )

        self.assertEqual(
            self.audit_logs(review).count(),
            0,
        )

        self.assertEqual(
            self.review_notifications(review).count(),
            before,
        )
