
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.test import TestCase
from django.urls import NoReverseMatch

from .models import Notification
from .domain_events import (
    notify_booking_created,
    notify_booking_confirmed,
    notify_booking_rejected,
    notify_booking_cancelled,
    notify_booking_completed,
    notify_review_created,
    notify_review_moderated,
)


class DomainEventsTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        User = get_user_model()

        cls.customer = User.objects.create_user(
            username="event_customer",
            email="event_customer@example.com",
            password="TestPassword123!",
            role="customer",
        )

        cls.provider = User.objects.create_user(
            username="event_provider",
            email="event_provider@example.com",
            password="TestPassword123!",
            role="provider",
        )

        cls.admin = User.objects.create_superuser(
            username="event_admin",
            email="event_admin@example.com",
            password="TestPassword123!",
        )

        cls.other_user = User.objects.create_user(
            username="event_other",
            email="event_other@example.com",
            password="TestPassword123!",
            role="customer",
        )

    # ======================================
    # TEST OBJECTS
    # ======================================

    def make_booking(
        self,
        status="pending",
        cancelled_by=None,
        pk=101,
    ):

        return SimpleNamespace(
            pk=pk,
            status=status,
            event=SimpleNamespace(
                owner=self.customer,
            ),
            service=SimpleNamespace(
                name="Test service",
                provider=SimpleNamespace(
                    user=self.provider,
                ),
            ),
            service_name="Test service snapshot",
            cancelled_by=cancelled_by,
        )

    def make_review(
        self,
        is_visible=True,
        moderator=None,
    ):

        return SimpleNamespace(
            pk=201,
            booking=self.make_booking(
                status="completed",
            ),
            is_visible=is_visible,
            moderated_by=moderator,
        )

    # ======================================
    # BOOKING CREATED
    # ======================================

    def test_booking_created_notifies_provider(self):

        booking = self.make_booking()

        result = notify_booking_created(booking)

        self.assertEqual(len(result), 1)

        notification = result[0]

        self.assertEqual(
            notification.recipient_id,
            self.provider.pk,
        )

        self.assertEqual(
            notification.sender_id,
            self.customer.pk,
        )

        self.assertEqual(
            notification.notification_type,
            Notification.Type.BOOKING,
        )

        self.assertEqual(
            notification.deduplication_key,
            "booking:101:created",
        )

        self.assertIn(
            "Test service snapshot",
            notification.message,
        )

        self.assertFalse(
            Notification.objects.filter(
                recipient=self.other_user,
            ).exists()
        )

    def test_booking_created_is_idempotent(self):

        booking = self.make_booking()

        first = notify_booking_created(booking)[0]

        second = notify_booking_created(booking)[0]

        self.assertEqual(
            first.pk,
            second.pk,
        )

        self.assertEqual(
            Notification.objects.filter(
                deduplication_key="booking:101:created",
            ).count(),
            1,
        )

    # ======================================
    # BOOKING CONFIRMED
    # ======================================

    def test_confirmed_notifies_customer(self):

        booking = self.make_booking(
            status="confirmed",
        )

        notification = notify_booking_confirmed(
            booking
        )[0]

        self.assertEqual(
            notification.recipient_id,
            self.customer.pk,
        )

        self.assertEqual(
            notification.sender_id,
            self.provider.pk,
        )

        self.assertEqual(
            notification.deduplication_key,
            "booking:101:confirmed",
        )

    # ======================================
    # BOOKING REJECTED
    # ======================================

    def test_rejected_notifies_customer(self):

        booking = self.make_booking(
            status="rejected",
        )

        notification = notify_booking_rejected(
            booking
        )[0]

        self.assertEqual(
            notification.recipient_id,
            self.customer.pk,
        )

        self.assertIsNone(
            notification.sender_id
        )

        self.assertEqual(
            notification.deduplication_key,
            "booking:101:rejected",
        )

    # ======================================
    # BOOKING COMPLETED
    # ======================================

    def test_completed_notifies_customer(self):

        booking = self.make_booking(
            status="completed",
        )

        notification = notify_booking_completed(
            booking
        )[0]

        self.assertEqual(
            notification.recipient_id,
            self.customer.pk,
        )

        self.assertEqual(
            notification.sender_id,
            self.provider.pk,
        )

        self.assertEqual(
            notification.deduplication_key,
            "booking:101:completed",
        )

    # ======================================
    # CUSTOMER CANCELLATION
    # ======================================

    def test_customer_cancellation_notifies_provider(self):

        booking = self.make_booking(
            status="cancelled",
            cancelled_by=self.customer,
        )

        result = notify_booking_cancelled(
            booking
        )

        self.assertEqual(len(result), 1)

        self.assertEqual(
            result[0].recipient_id,
            self.provider.pk,
        )

        self.assertEqual(
            result[0].sender_id,
            self.customer.pk,
        )

        self.assertEqual(
            result[0].deduplication_key,
            "booking:101:cancelled",
        )

    # ======================================
    # ADMIN CANCELLATION
    # ======================================

    def test_admin_cancellation_notifies_both(self):

        booking = self.make_booking(
            status="cancelled",
            cancelled_by=self.admin,
        )

        result = notify_booking_cancelled(
            booking
        )

        self.assertEqual(len(result), 2)

        recipients = {
            notification.recipient_id
            for notification in result
        }

        self.assertEqual(
            recipients,
            {
                self.customer.pk,
                self.provider.pk,
            },
        )

        for notification in result:

            self.assertEqual(
                notification.sender_id,
                self.admin.pk,
            )

    def test_admin_cancellation_is_idempotent(self):

        booking = self.make_booking(
            status="cancelled",
            cancelled_by=self.admin,
        )

        notify_booking_cancelled(booking)

        notify_booking_cancelled(booking)

        self.assertEqual(
            Notification.objects.filter(
                deduplication_key="booking:101:cancelled",
            ).count(),
            2,
        )

    def test_admin_cancellation_rolls_back_on_failure(self):

        booking = self.make_booking(
            status="cancelled",
            cancelled_by=self.admin,
        )

        from .domain_events import (
            create_booking_event_notification,
        )

        call_count = 0

        def fail_second_notification(**kwargs):

            nonlocal call_count

            call_count += 1

            if call_count == 2:
                raise RuntimeError(
                    "Simulated notification failure"
                )

            return create_booking_event_notification(
                **kwargs
            )

        with patch(
            "apps.notifications.domain_events."
            "create_booking_event_notification",
            side_effect=fail_second_notification,
        ):

            with self.assertRaises(RuntimeError):

                notify_booking_cancelled(
                    booking
                )

        self.assertFalse(
            Notification.objects.filter(
                deduplication_key="booking:101:cancelled",
            ).exists()
        )

    # ======================================
    # CANCELLATION PROTECTION
    # ======================================

    def test_provider_cancellation_is_rejected(self):

        booking = self.make_booking(
            status="cancelled",
            cancelled_by=self.provider,
        )

        with self.assertRaises(ValidationError):

            notify_booking_cancelled(
                booking
            )

    def test_unrelated_cancellation_actor_is_rejected(self):

        booking = self.make_booking(
            status="cancelled",
            cancelled_by=self.other_user,
        )

        with self.assertRaises(ValidationError):

            notify_booking_cancelled(
                booking
            )

    def test_missing_cancellation_actor_is_rejected(self):

        booking = self.make_booking(
            status="cancelled",
        )

        with self.assertRaises(ValidationError):

            notify_booking_cancelled(
                booking
            )

    # ======================================
    # STATUS PROTECTION
    # ======================================

    def test_invalid_booking_status_is_rejected(self):

        booking = self.make_booking(
            status="draft",
        )

        with self.assertRaises(ValidationError):

            notify_booking_created(
                booking
            )

        self.assertEqual(
            Notification.objects.count(),
            0,
        )

    def test_unsaved_booking_is_rejected(self):

        booking = self.make_booking(
            pk=None,
        )

        with self.assertRaises(ValidationError):

            notify_booking_created(
                booking
            )

    def test_same_customer_and_provider_is_rejected(self):

        booking = self.make_booking()

        booking.event.owner = self.provider

        with self.assertRaises(ValidationError):

            notify_booking_created(
                booking
            )

    # ======================================
    # DEDUPLICATION BETWEEN EVENTS
    # ======================================

    def test_different_events_create_separate_notifications(self):

        booking = self.make_booking()

        notify_booking_created(booking)

        booking.status = "confirmed"

        notify_booking_confirmed(booking)

        booking.status = "completed"

        notify_booking_completed(booking)

        self.assertEqual(
            Notification.objects.count(),
            3,
        )

    # ======================================
    # TRANSACTION ROLLBACK
    # ======================================

    def test_outer_transaction_rolls_back_notification(self):

        booking = self.make_booking()

        with self.assertRaises(RuntimeError):

            with transaction.atomic():

                notify_booking_created(booking)

                raise RuntimeError(
                    "Simulated booking failure"
                )

        self.assertFalse(
            Notification.objects.filter(
                deduplication_key="booking:101:created",
            ).exists()
        )

    # ======================================
    # OPTIONAL ROUTES
    # ======================================

    def test_missing_route_does_not_block_notification(self):

        booking = self.make_booking()

        with patch(
            "apps.notifications.domain_events.reverse",
            side_effect=NoReverseMatch,
        ):

            notification = notify_booking_created(
                booking
            )[0]

        self.assertEqual(
            notification.target_url,
            "",
        )

        self.assertEqual(
            notification.recipient_id,
            self.provider.pk,
        )

    # ======================================
    # REVIEW CREATED
    # ======================================

    def test_review_created_notifies_provider(self):

        review = self.make_review()

        notification = notify_review_created(
            review
        )[0]

        self.assertEqual(
            notification.recipient_id,
            self.provider.pk,
        )

        self.assertEqual(
            notification.sender_id,
            self.customer.pk,
        )

        self.assertEqual(
            notification.notification_type,
            Notification.Type.REVIEW,
        )

        self.assertEqual(
            notification.deduplication_key,
            "review:201:created",
        )

    def test_review_created_is_idempotent(self):

        review = self.make_review()

        first = notify_review_created(review)[0]

        second = notify_review_created(review)[0]

        self.assertEqual(first.pk, second.pk)

    def test_review_requires_completed_booking(self):

        review = self.make_review()

        review.booking.status = "pending"

        with self.assertRaises(ValidationError):

            notify_review_created(
                review
            )

    # ======================================
    # REVIEW HIDDEN
    # ======================================

    def test_hidden_review_notifies_customer(self):

        review = self.make_review(
            is_visible=False,
            moderator=self.admin,
        )

        transition_id = uuid4()

        notification = notify_review_moderated(
            review,
            transition_id,
        )[0]

        self.assertEqual(
            notification.recipient_id,
            self.customer.pk,
        )

        self.assertEqual(
            notification.sender_id,
            self.admin.pk,
        )

        self.assertEqual(
            notification.deduplication_key,
            f"review:201:hidden:{transition_id}",
        )

    # ======================================
    # REVIEW RESTORED
    # ======================================

    def test_restored_review_notifies_customer(self):

        review = self.make_review(
            is_visible=True,
            moderator=self.admin,
        )

        transition_id = uuid4()

        notification = notify_review_moderated(
            review,
            transition_id,
        )[0]

        self.assertEqual(
            notification.recipient_id,
            self.customer.pk,
        )

        self.assertEqual(
            notification.deduplication_key,
            f"review:201:restored:{transition_id}",
        )

    def test_review_moderation_is_idempotent(self):

        review = self.make_review(
            is_visible=False,
            moderator=self.admin,
        )

        transition_id = uuid4()

        first = notify_review_moderated(
            review,
            transition_id,
        )[0]

        second = notify_review_moderated(
            review,
            transition_id,
        )[0]

        self.assertEqual(
            first.pk,
            second.pk,
        )

    def test_separate_review_transitions_create_notifications(self):

        review = self.make_review(
            is_visible=False,
            moderator=self.admin,
        )

        notify_review_moderated(
            review,
            uuid4(),
        )

        review.is_visible = True

        notify_review_moderated(
            review,
            uuid4(),
        )

        review.is_visible = False

        notify_review_moderated(
            review,
            uuid4(),
        )

        self.assertEqual(
            Notification.objects.count(),
            3,
        )

    # ======================================
    # REVIEW MODERATION PROTECTION
    # ======================================

    def test_invalid_review_moderator_is_rejected(self):

        review = self.make_review(
            is_visible=False,
            moderator=self.other_user,
        )

        with self.assertRaises(ValidationError):

            notify_review_moderated(
                review,
                uuid4(),
            )

    def test_invalid_transition_id_is_rejected(self):

        review = self.make_review(
            is_visible=False,
            moderator=self.admin,
        )

        with self.assertRaises(ValidationError):

            notify_review_moderated(
                review,
                "invalid-id",
            )
