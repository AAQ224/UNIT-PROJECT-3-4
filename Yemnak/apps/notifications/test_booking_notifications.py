
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.services import (
    cancel_booking,
    complete_booking,
    confirm_booking,
    reject_booking,
    reject_conflicting_pending_bookings,
)
from apps.bookings.tests import BookingTestMixin

from apps.events.models import Event, EventService

from .domain_events import (
    notify_booking_rejected,
    notify_booking_cancelled,
)
from .models import Notification


User = get_user_model()


class BookingNotificationIntegrationTests(
    BookingTestMixin,
    TestCase,
):

    # ==========================================
    # HELPERS
    # ==========================================

    def get_notification(self, booking, event):
        return Notification.objects.get(
            deduplication_key=(
                f"booking:{booking.pk}:{event}"
            )
        )

    def make_competing_booking(self):
        event = Event.objects.create(
            owner=self.other_customer,
            title="مناسبة منافسة",
            event_type="graduation",
            date=self.event.date,
            city="الرياض",
            venue_choice="private",
            location="حي الملقا",
            guests_count=30,
        )

        EventService.objects.create(
            event=event,
            service=self.service,
            quantity=1,
        )

        return self.submit(
            actor=self.other_customer,
            event=event,
        )[0]

    def make_admin(self):
        return User.objects.create_superuser(
            username="booking_notification_admin",
            password="TestPassword123!",
        )

    # ==========================================
    # BOOKING CREATED
    # ==========================================

    def test_booking_creation_notifies_provider(self):
        booking = self.submit()[0]

        notification = self.get_notification(
            booking,
            "created",
        )

        self.assertEqual(
            notification.sender_id,
            self.customer.pk,
        )

        self.assertEqual(
            notification.recipient_id,
            self.provider_user.pk,
        )

        self.assertEqual(
            notification.notification_type,
            Notification.Type.BOOKING,
        )

        self.assertIn(
            booking.service_name,
            notification.message,
        )

    # ==========================================
    # MANUAL REJECTION
    # ==========================================

    def test_manual_rejection_has_provider_sender(self):
        booking = self.submit()[0]

        rejected = reject_booking(
            actor=self.provider_user,
            booking_id=booking.pk,
            reason="عدم توفر فريق التصوير",
        )

        notification = self.get_notification(
            rejected,
            "rejected",
        )

        self.assertEqual(
            rejected.status,
            Booking.Status.REJECTED,
        )

        self.assertEqual(
            notification.sender_id,
            self.provider_user.pk,
        )

        self.assertEqual(
            notification.recipient_id,
            self.customer.pk,
        )

        self.assertEqual(
            notification.title,
            "رفض المزود طلب الحجز",
        )

        self.assertIn(
            rejected.rejection_reason,
            notification.message,
        )

    def test_manual_rejection_is_idempotent(self):
        booking = self.submit()[0]

        rejected = reject_booking(
            actor=self.provider_user,
            booking_id=booking.pk,
            reason="غير متفرغ",
        )

        first = self.get_notification(
            rejected,
            "rejected",
        )

        second = notify_booking_rejected(
            rejected,
            automatic=False,
        )[0]

        self.assertEqual(first.pk, second.pk)

        self.assertEqual(
            Notification.objects.filter(
                recipient=self.customer,
                deduplication_key=(
                    f"booking:{booking.pk}:rejected"
                ),
            ).count(),
            1,
        )

    # ==========================================
    # AUTOMATIC REJECTION
    # ==========================================

    def test_automatic_rejection_has_system_sender(self):
        first = self.submit()[0]

        second = self.make_competing_booking()

        confirm_booking(
            actor=self.provider_user,
            booking_id=first.pk,
        )

        first.refresh_from_db()
        second.refresh_from_db()

        self.assertEqual(
            first.status,
            Booking.Status.CONFIRMED,
        )

        self.assertEqual(
            second.status,
            Booking.Status.REJECTED,
        )

        notification = self.get_notification(
            second,
            "rejected",
        )

        self.assertIsNone(notification.sender_id)

        self.assertEqual(
            notification.recipient_id,
            self.other_customer.pk,
        )

        self.assertEqual(
            notification.title,
            "تعذر حجز الخدمة في الموعد المحدد",
        )

        self.assertIn(
            second.rejection_reason,
            notification.message,
        )

        self.assertIn(
            "تلقائيًا",
            notification.message,
        )

    def test_automatic_rejection_retry_is_idempotent(self):
        first = self.submit()[0]

        second = self.make_competing_booking()

        confirm_booking(
            actor=self.provider_user,
            booking_id=first.pk,
        )

        second.refresh_from_db()

        original = self.get_notification(
            second,
            "rejected",
        )

        rejected = reject_conflicting_pending_bookings(
            actor=self.provider_user,
            service=self.service,
            date=self.event.date,
            exclude_booking_id=first.pk,
            reason="تم حجز الخدمة",
        )

        repeated = notify_booking_rejected(
            second,
            automatic=True,
        )[0]

        self.assertEqual(rejected, [])

        self.assertEqual(
            original.pk,
            repeated.pk,
        )

        self.assertEqual(
            Notification.objects.filter(
                deduplication_key=(
                    f"booking:{second.pk}:rejected"
                )
            ).count(),
            1,
        )

    def test_manual_and_automatic_share_deduplication_key(self):
        booking = self.submit()[0]

        rejected = reject_booking(
            actor=self.provider_user,
            booking_id=booking.pk,
            reason="عدم التوفر",
        )

        manual = self.get_notification(
            rejected,
            "rejected",
        )

        repeated = notify_booking_rejected(
            rejected,
            automatic=True,
        )[0]

        self.assertEqual(
            manual.pk,
            repeated.pk,
        )

        repeated.refresh_from_db()

        self.assertEqual(
            repeated.sender_id,
            self.provider_user.pk,
        )

        self.assertEqual(
            repeated.title,
            "رفض المزود طلب الحجز",
        )

    def test_auto_rejection_without_confirmed_booking_fails(self):
        first = self.submit()[0]

        second = self.make_competing_booking()

        with self.assertRaises(ValidationError):
            reject_conflicting_pending_bookings(
                actor=self.provider_user,
                service=self.service,
                date=self.event.date,
                exclude_booking_id=first.pk,
                reason="رفض غير مصرح به",
            )

        first.refresh_from_db()
        second.refresh_from_db()

        self.assertEqual(
            first.status,
            Booking.Status.PENDING,
        )

        self.assertEqual(
            second.status,
            Booking.Status.PENDING,
        )

        self.assertFalse(
            Notification.objects.filter(
                deduplication_key=(
                    f"booking:{second.pk}:rejected"
                )
            ).exists()
        )

    # ==========================================
    # CONFIRMATION
    # ==========================================

    def test_confirmation_notifies_correct_customer(self):
        booking = self.submit()[0]

        confirm_booking(
            actor=self.provider_user,
            booking_id=booking.pk,
        )

        notification = self.get_notification(
            booking,
            "confirmed",
        )

        self.assertEqual(
            notification.sender_id,
            self.provider_user.pk,
        )

        self.assertEqual(
            notification.recipient_id,
            self.customer.pk,
        )

        self.assertFalse(
            Notification.objects.filter(
                recipient=self.other_customer,
                deduplication_key=(
                    f"booking:{booking.pk}:confirmed"
                ),
            ).exists()
        )

    # ==========================================
    # CUSTOMER CANCELLATION
    # ==========================================

    def test_customer_cancellation_includes_reason(self):
        booking = self.submit()[0]

        reason = "تغير موعد المناسبة"

        cancel_booking(
            actor=self.customer,
            booking_id=booking.pk,
            reason=reason,
        )

        notification = self.get_notification(
            booking,
            "cancelled",
        )

        self.assertEqual(
            notification.recipient_id,
            self.provider_user.pk,
        )

        self.assertEqual(
            notification.sender_id,
            self.customer.pk,
        )

        self.assertIn(
            reason,
            notification.message,
        )

    # ==========================================
    # ADMIN CANCELLATION
    # ==========================================

    def test_admin_cancellation_notifies_both_parties(self):
        admin = self.make_admin()

        booking = self.submit()[0]

        reason = "إلغاء إداري تجريبي"

        cancelled = cancel_booking(
            actor=admin,
            booking_id=booking.pk,
            reason=reason,
        )

        notifications = Notification.objects.filter(
            deduplication_key=(
                f"booking:{booking.pk}:cancelled"
            )
        )

        self.assertEqual(
            notifications.count(),
            2,
        )

        self.assertEqual(
            set(
                notifications.values_list(
                    "recipient_id",
                    flat=True,
                )
            ),
            {
                self.customer.pk,
                self.provider_user.pk,
            },
        )

        for notification in notifications:
            self.assertEqual(
                notification.sender_id,
                admin.pk,
            )

            self.assertIn(
                reason,
                notification.message,
            )

        notify_booking_cancelled(cancelled)

        self.assertEqual(
            notifications.count(),
            2,
        )

    # ==========================================
    # BOOKING COMPLETED
    # ==========================================

    def test_completion_notifies_customer(self):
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

        completed = complete_booking(
            actor=self.provider_user,
            booking_id=booking.pk,
        )

        notification = self.get_notification(
            completed,
            "completed",
        )

        self.assertEqual(
            completed.status,
            Booking.Status.COMPLETED,
        )

        self.assertEqual(
            notification.sender_id,
            self.provider_user.pk,
        )

        self.assertEqual(
            notification.recipient_id,
            self.customer.pk,
        )

        self.assertIn(
            "تقييم",
            notification.message,
        )

    # ==========================================
    # NOTIFICATION VALIDATION
    # ==========================================

    def test_invalid_rejection_mode_is_rejected(self):
        booking = self.submit()[0]

        rejected = reject_booking(
            actor=self.provider_user,
            booking_id=booking.pk,
            reason="سبب تجريبي",
        )

        with self.assertRaises(ValidationError):
            notify_booking_rejected(
                rejected,
                automatic="yes",
            )

    def test_rejection_notification_requires_rejected_status(self):
        booking = self.submit()[0]

        with self.assertRaises(ValidationError):
            notify_booking_rejected(
                booking,
                automatic=False,
            )

    # ==========================================
    # TRANSACTION ROLLBACK
    # ==========================================

    def test_manual_rejection_rolls_back_on_notification_failure(self):
        booking = self.submit()[0]

        notification_count = Notification.objects.count()

        with patch(
            "apps.bookings.services.notify_booking_rejected",
            side_effect=RuntimeError(
                "Notification failure"
            ),
        ):
            with self.assertRaises(RuntimeError):
                reject_booking(
                    actor=self.provider_user,
                    booking_id=booking.pk,
                    reason="رفض تجريبي",
                )

        booking.refresh_from_db()

        self.assertEqual(
            booking.status,
            Booking.Status.PENDING,
        )

        self.assertEqual(
            booking.rejection_reason,
            "",
        )

        self.assertEqual(
            Notification.objects.count(),
            notification_count,
        )

    def test_automatic_rejection_failure_rolls_back_confirmation(self):
        first = self.submit()[0]

        second = self.make_competing_booking()

        notification_count = Notification.objects.count()

        with patch(
            "apps.bookings.services.notify_booking_rejected",
            side_effect=RuntimeError(
                "Automatic notification failure"
            ),
        ):
            with self.assertRaises(RuntimeError):
                confirm_booking(
                    actor=self.provider_user,
                    booking_id=first.pk,
                )

        first.refresh_from_db()
        second.refresh_from_db()

        self.assertEqual(
            first.status,
            Booking.Status.PENDING,
        )

        self.assertEqual(
            second.status,
            Booking.Status.PENDING,
        )

        self.assertIsNone(first.confirmed_at)
        self.assertIsNone(second.rejected_at)

        self.assertEqual(
            Notification.objects.count(),
            notification_count,
        )

        self.assertFalse(
            Notification.objects.filter(
                deduplication_key=(
                    f"booking:{first.pk}:confirmed"
                )
            ).exists()
        )

    def test_cancellation_rolls_back_on_notification_failure(self):
        booking = self.submit()[0]

        notification_count = Notification.objects.count()

        with patch(
            "apps.bookings.services.notify_booking_cancelled",
            side_effect=RuntimeError(
                "Cancellation notification failure"
            ),
        ):
            with self.assertRaises(RuntimeError):
                cancel_booking(
                    actor=self.customer,
                    booking_id=booking.pk,
                    reason="إلغاء تجريبي",
                )

        booking.refresh_from_db()

        self.assertEqual(
            booking.status,
            Booking.Status.PENDING,
        )

        self.assertIsNone(booking.cancelled_by_id)
        self.assertIsNone(booking.cancelled_at)

        self.assertEqual(
            Notification.objects.count(),
            notification_count,
        )
