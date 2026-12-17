
import sqlite3
import uuid

from unittest.mock import Mock, call, patch

from django.core.exceptions import PermissionDenied
from django.db import (
    IntegrityError,
    OperationalError,
    connection,
    transaction,
)
from django.test import TransactionTestCase

from apps.accounts.models import User
from apps.events.models import Event
from apps.notifications.models import Notification

from .exceptions import (
    BookingBusyError,
    BookingConflictError,
    DuplicateBookingError,
)
from .models import Booking
from .services import (
    WRITE_RETRY_ATTEMPTS,
    WRITE_RETRY_DELAY,
    _acquire_write_lock,
    _booking_error_from_integrity,
    _is_busy_error,
    cancel_booking,
    confirm_booking,
    notify_booking_created,
    reject_booking,
    run_write_transaction,
)
from .tests import BookingTestMixin


# ==========================================
# SQLITE RETRY TESTS
# ==========================================

class WriteRetryTests(TransactionTestCase):

    def setUp(self):
        super().setUp()

        if connection.vendor != "sqlite":
            self.skipTest(
                "SQLite-specific transaction tests."
            )

    # ======================================
    # SUCCESS WITHOUT RETRY
    # ======================================

    def test_successful_operation_runs_once(self):

        operation = Mock(
            return_value="success"
        )

        with patch(
            "apps.bookings.services.time.sleep"
        ) as mocked_sleep:

            result = run_write_transaction(
                operation
            )

        self.assertEqual(result, "success")
        operation.assert_called_once()
        mocked_sleep.assert_not_called()

    def test_operation_runs_inside_atomic_transaction(self):

        self.assertFalse(
            connection.in_atomic_block
        )

        def operation():
            self.assertTrue(
                connection.in_atomic_block
            )
            return "success"

        result = run_write_transaction(
            operation
        )

        self.assertEqual(result, "success")

        self.assertFalse(
            connection.in_atomic_block
        )

    # ======================================
    # SUCCESS AFTER RETRY
    # ======================================

    def test_database_locked_retries_then_succeeds(self):

        operation = Mock(
            side_effect=[
                OperationalError(
                    "database is locked"
                ),
                "success",
            ]
        )

        with patch(
            "apps.bookings.services.time.sleep"
        ) as mocked_sleep:

            result = run_write_transaction(
                operation
            )

        self.assertEqual(result, "success")

        self.assertEqual(
            operation.call_count,
            2,
        )

        mocked_sleep.assert_called_once_with(
            WRITE_RETRY_DELAY
        )

    def test_database_table_locked_is_retried(self):

        operation = Mock(
            side_effect=[
                OperationalError(
                    "database table is locked"
                ),
                "success",
            ]
        )

        with patch(
            "apps.bookings.services.time.sleep"
        ) as mocked_sleep:

            result = run_write_transaction(
                operation
            )

        self.assertEqual(result, "success")

        self.assertEqual(
            operation.call_count,
            2,
        )

        mocked_sleep.assert_called_once_with(
            WRITE_RETRY_DELAY
        )

    def test_retry_delay_increases_exponentially(self):

        operation = Mock(
            side_effect=[
                OperationalError(
                    "database is locked"
                ),
                OperationalError(
                    "database is locked"
                ),
                OperationalError(
                    "database is locked"
                ),
                "success",
            ]
        )

        with patch(
            "apps.bookings.services.time.sleep"
        ) as mocked_sleep:

            result = run_write_transaction(
                operation
            )

        self.assertEqual(result, "success")

        self.assertEqual(
            operation.call_count,
            4,
        )

        self.assertEqual(
            mocked_sleep.call_args_list,
            [
                call(WRITE_RETRY_DELAY),
                call(WRITE_RETRY_DELAY * 2),
                call(WRITE_RETRY_DELAY * 4),
            ],
        )

    # ======================================
    # RETRY EXHAUSTION
    # ======================================

    def test_exhausted_retries_raise_booking_busy_error(self):

        operation = Mock(
            side_effect=OperationalError(
                "database is locked"
            )
        )

        with patch(
            "apps.bookings.services.time.sleep"
        ) as mocked_sleep:

            with self.assertRaises(
                BookingBusyError
            ) as context:

                run_write_transaction(
                    operation
                )

        self.assertEqual(
            operation.call_count,
            WRITE_RETRY_ATTEMPTS,
        )

        self.assertEqual(
            mocked_sleep.call_count,
            WRITE_RETRY_ATTEMPTS - 1,
        )

        self.assertIsInstance(
            context.exception.__cause__,
            OperationalError,
        )

        self.assertFalse(
            connection.in_atomic_block
        )

    # ======================================
    # WRITE LOCK ACQUISITION
    # ======================================

    def test_write_lock_failure_retries_entire_transaction(self):

        operation = Mock(
            return_value="success"
        )

        with patch(
            "apps.bookings.services._acquire_write_lock",
            side_effect=[
                OperationalError(
                    "database is locked"
                ),
                None,
            ],
        ) as mocked_lock:

            with patch(
                "apps.bookings.services.time.sleep"
            ) as mocked_sleep:

                result = run_write_transaction(
                    operation
                )

        self.assertEqual(result, "success")

        self.assertEqual(
            mocked_lock.call_count,
            2,
        )

        operation.assert_called_once()

        mocked_sleep.assert_called_once_with(
            WRITE_RETRY_DELAY
        )

    # ======================================
    # NON-RETRYABLE ERRORS
    # ======================================

    def test_unrelated_operational_error_is_not_retried(self):

        original_error = OperationalError(
            "no such table: missing_table"
        )

        operation = Mock(
            side_effect=original_error
        )

        with patch(
            "apps.bookings.services.time.sleep"
        ) as mocked_sleep:

            with self.assertRaises(
                OperationalError
            ) as context:

                run_write_transaction(
                    operation
                )

        self.assertIs(
            context.exception,
            original_error,
        )

        operation.assert_called_once()

        mocked_sleep.assert_not_called()

    def test_integrity_error_is_not_retried(self):

        original_error = IntegrityError(
            "CHECK constraint failed"
        )

        operation = Mock(
            side_effect=original_error
        )

        with patch(
            "apps.bookings.services.time.sleep"
        ) as mocked_sleep:

            with self.assertRaises(
                IntegrityError
            ) as context:

                run_write_transaction(
                    operation
                )

        self.assertIs(
            context.exception,
            original_error,
        )

        operation.assert_called_once()

        mocked_sleep.assert_not_called()

    def test_domain_error_is_not_retried(self):

        operation = Mock(
            side_effect=BookingConflictError()
        )

        with patch(
            "apps.bookings.services.time.sleep"
        ) as mocked_sleep:

            with self.assertRaises(
                BookingConflictError
            ):

                run_write_transaction(
                    operation
                )

        operation.assert_called_once()

        mocked_sleep.assert_not_called()

    # ======================================
    # NESTED TRANSACTIONS
    # ======================================

    def test_nested_transaction_does_not_retry(self):

        operation = Mock(
            side_effect=OperationalError(
                "database is locked"
            )
        )

        with transaction.atomic():

            with patch(
                "apps.bookings.services.time.sleep"
            ) as mocked_sleep:

                with self.assertRaises(
                    BookingBusyError
                ):

                    run_write_transaction(
                        operation
                    )

            self.assertTrue(
                connection.in_atomic_block
            )

            self.assertFalse(
                connection.needs_rollback
            )

        operation.assert_called_once()

        mocked_sleep.assert_not_called()

    # ======================================
    # SQLITE ERROR CLASSIFICATION
    # ======================================

    def test_sqlite_busy_error_is_recognized(self):

        self.assertTrue(
            _is_busy_error(
                OperationalError(
                    "database is busy"
                )
            )
        )

    def test_unrelated_locked_message_is_not_recognized(self):

        self.assertFalse(
            _is_busy_error(
                OperationalError(
                    "account is locked"
                )
            )
        )

    def test_sqlite_native_error_codes_are_recognized(self):

        for error_code in (
            sqlite3.SQLITE_BUSY,
            sqlite3.SQLITE_LOCKED,
            sqlite3.SQLITE_BUSY | (2 << 8),
        ):

            with self.subTest(
                error_code=error_code
            ):

                original_error = (
                    sqlite3.OperationalError(
                        "Native SQLite error"
                    )
                )

                original_error.sqlite_errorcode = (
                    error_code
                )

                wrapped_error = OperationalError(
                    "Wrapped database error"
                )

                wrapped_error.__cause__ = (
                    original_error
                )

                self.assertTrue(
                    _is_busy_error(
                        wrapped_error
                    )
                )

    def test_native_non_busy_error_is_not_retried(self):

        original_error = sqlite3.OperationalError(
            "Unrelated SQLite error"
        )

        original_error.sqlite_errorcode = (
            sqlite3.SQLITE_ERROR
        )

        wrapped_error = OperationalError(
            "database is locked"
        )

        wrapped_error.__cause__ = original_error

        self.assertFalse(
            _is_busy_error(wrapped_error)
        )

    # ======================================
    # INTEGRITY ERROR MAPPING
    # ======================================

    def test_service_date_constraint_maps_to_conflict(self):

        error = IntegrityError(
            "UNIQUE constraint failed: "
            "bookings_booking.service_id, "
            "bookings_booking.event_date"
        )

        mapped_error = (
            _booking_error_from_integrity(error)
        )

        self.assertIsInstance(
            mapped_error,
            BookingConflictError,
        )

    def test_active_event_service_constraint_maps_to_duplicate(self):

        error = IntegrityError(
            "UNIQUE constraint failed: "
            "bookings_booking.event_id, "
            "bookings_booking.service_id"
        )

        mapped_error = (
            _booking_error_from_integrity(error)
        )

        self.assertIsInstance(
            mapped_error,
            DuplicateBookingError,
        )

    def test_submission_constraint_maps_to_duplicate(self):

        error = IntegrityError(
            "UNIQUE constraint failed: "
            "bookings_booking.submission_id, "
            "bookings_booking.service_id"
        )

        mapped_error = (
            _booking_error_from_integrity(error)
        )

        self.assertIsInstance(
            mapped_error,
            DuplicateBookingError,
        )

    def test_unknown_integrity_error_is_preserved(self):

        errors = [
            IntegrityError(
                "CHECK constraint failed"
            ),
            IntegrityError(
                "FOREIGN KEY constraint failed"
            ),
            IntegrityError(
                "UNIQUE constraint failed: "
                "accounts_user.username"
            ),
        ]

        for error in errors:

            with self.subTest(error=str(error)):

                self.assertIs(
                    _booking_error_from_integrity(
                        error
                    ),
                    error,
                )


# ==========================================
# BOOKING RETRY INTEGRATION TESTS
# ==========================================

class BookingWriteRetryIntegrationTests(
    BookingTestMixin,
    TransactionTestCase,
):

    # Restore migration-created data after flush,
    # including the initial service categories.

    serialized_rollback = True

    def setUp(self):

        super().setUp()

        if connection.vendor != "sqlite":
            self.skipTest(
                "SQLite-specific transaction tests."
            )

        # TransactionTestCase does not automatically
        # execute TestCase.setUpTestData().
        # Recreate the shared booking fixtures here.

        type(self).setUpTestData()

    # ======================================
    # TRANSACTION ROLLBACK
    # ======================================

    def test_partial_write_rolls_back_before_retry(self):

        original_title = self.event.title
        attempts = 0

        def operation():

            nonlocal attempts

            attempts += 1

            event = Event.objects.get(
                pk=self.event.pk
            )

            if attempts == 1:

                event.title = "تعديل مؤقت"

                event.save(
                    update_fields=["title"]
                )

                raise OperationalError(
                    "database is locked"
                )

            self.assertEqual(
                event.title,
                original_title,
            )

            event.title = "التعديل النهائي"

            event.save(
                update_fields=["title"]
            )

            return event

        with patch(
            "apps.bookings.services.time.sleep"
        ):

            result = run_write_transaction(
                operation
            )

        self.event.refresh_from_db()

        self.assertEqual(attempts, 2)

        self.assertEqual(
            result.title,
            "التعديل النهائي",
        )

        self.assertEqual(
            self.event.title,
            "التعديل النهائي",
        )

    def test_exhausted_retries_leave_no_partial_writes(self):

        original_title = self.event.title

        def operation():

            Event.objects.filter(
                pk=self.event.pk
            ).update(
                title="تعديل يجب التراجع عنه"
            )

            raise OperationalError(
                "database is locked"
            )

        with patch(
            "apps.bookings.services.time.sleep"
        ):

            with self.assertRaises(
                BookingBusyError
            ):

                run_write_transaction(
                    operation
                )

        self.event.refresh_from_db()

        self.assertEqual(
            self.event.title,
            original_title,
        )

        self.assertFalse(
            connection.in_atomic_block
        )

    # ======================================
    # BOOKING AND NOTIFICATION RETRY
    # ======================================

    def test_booking_retry_creates_only_one_booking_and_notification(self):

        submission_id = uuid.uuid4()

        notification_attempts = 0

        def create_notification_then_fail_once(
            booking
        ):

            nonlocal notification_attempts

            notification_attempts += 1

            notifications = (
                notify_booking_created(booking)
            )

            if notification_attempts == 1:

                raise OperationalError(
                    "database is locked"
                )

            return notifications

        with patch(
            "apps.bookings.services.notify_booking_created",
            side_effect=(
                create_notification_then_fail_once
            ),
        ):

            with patch(
                "apps.bookings.services.time.sleep"
            ) as mocked_sleep:

                bookings = self.submit(
                    submission_id=submission_id
                )

        self.assertEqual(
            notification_attempts,
            2,
        )

        self.assertEqual(len(bookings), 1)

        booking = bookings[0]

        self.assertEqual(
            Booking.objects.filter(
                submission_id=submission_id
            ).count(),
            1,
        )

        self.assertEqual(
            Booking.objects.count(),
            1,
        )

        self.assertEqual(
            Notification.objects.filter(
                recipient=self.provider_user,
                deduplication_key=(
                    f"booking:{booking.pk}:created"
                ),
            ).count(),
            1,
        )

        self.assertEqual(
            Notification.objects.filter(
                notification_type=(
                    Notification.Type.BOOKING
                )
            ).count(),
            1,
        )

        mocked_sleep.assert_called_once_with(
            WRITE_RETRY_DELAY
        )

    def test_exhausted_booking_retries_roll_back_notifications(self):

        submission_id = uuid.uuid4()

        def create_notification_then_fail(
            booking
        ):

            notify_booking_created(booking)

            raise OperationalError(
                "database is locked"
            )

        with patch(
            "apps.bookings.services.notify_booking_created",
            side_effect=(
                create_notification_then_fail
            ),
        ) as mocked_notification:

            with patch(
                "apps.bookings.services.time.sleep"
            ):

                with self.assertRaises(
                    BookingBusyError
                ):

                    self.submit(
                        submission_id=submission_id
                    )

        self.assertEqual(
            mocked_notification.call_count,
            WRITE_RETRY_ATTEMPTS,
        )

        self.assertFalse(
            Booking.objects.filter(
                submission_id=submission_id
            ).exists()
        )

        self.assertEqual(
            Booking.objects.count(),
            0,
        )

        self.assertEqual(
            Notification.objects.filter(
                notification_type=(
                    Notification.Type.BOOKING
                )
            ).count(),
            0,
        )

    def test_submission_remains_idempotent_after_retry(self):

        submission_id = uuid.uuid4()

        with patch(
            "apps.bookings.services._acquire_write_lock",
            side_effect=[
                OperationalError(
                    "database is locked"
                ),
                None,
            ],
        ):

            with patch(
                "apps.bookings.services.time.sleep"
            ):

                first = self.submit(
                    submission_id=submission_id
                )[0]

        second = self.submit(
            submission_id=submission_id
        )[0]

        self.assertEqual(
            first.pk,
            second.pk,
        )

        self.assertEqual(
            Booking.objects.count(),
            1,
        )

        self.assertEqual(
            Notification.objects.filter(
                deduplication_key=(
                    f"booking:{first.pk}:created"
                )
            ).count(),
            1,
        )

    # ======================================
    # PERMISSIONS AFTER RETRY
    # ======================================

    def test_customer_disabled_between_retries_cannot_submit(self):

        submission_id = uuid.uuid4()

        def disable_customer(delay):

            self.assertFalse(
                connection.in_atomic_block
            )

            User.objects.filter(
                pk=self.customer.pk
            ).update(
                is_active=False
            )

        with patch(
            "apps.bookings.services._acquire_write_lock",
            side_effect=[
                OperationalError(
                    "database is locked"
                ),
                None,
            ],
        ):

            with patch(
                "apps.bookings.services.time.sleep",
                side_effect=disable_customer,
            ):

                with self.assertRaises(
                    PermissionDenied
                ):

                    self.submit(
                        submission_id=submission_id
                    )

        self.assertEqual(
            Booking.objects.count(),
            0,
        )

        self.assertEqual(
            Notification.objects.filter(
                notification_type=(
                    Notification.Type.BOOKING
                )
            ).count(),
            0,
        )

    def test_provider_disabled_between_retries_cannot_confirm(self):

        booking = self.submit()[0]

        def disable_provider(delay):

            User.objects.filter(
                pk=self.provider_user.pk
            ).update(
                is_active=False
            )

        with patch(
            "apps.bookings.services._acquire_write_lock",
            side_effect=[
                OperationalError(
                    "database is locked"
                ),
                None,
            ],
        ):

            with patch(
                "apps.bookings.services.time.sleep",
                side_effect=disable_provider,
            ):

                with self.assertRaises(
                    PermissionDenied
                ):

                    confirm_booking(
                        actor=self.provider_user,
                        booking_id=booking.pk,
                    )

        booking.refresh_from_db()

        self.assertEqual(
            booking.status,
            Booking.Status.PENDING,
        )

        self.assertFalse(
            Notification.objects.filter(
                deduplication_key=(
                    f"booking:{booking.pk}:confirmed"
                )
            ).exists()
        )

    # ======================================
    # STALE ACTOR PERMISSIONS
    # ======================================

    def test_stale_provider_role_cannot_reject_booking(self):

        booking = self.submit()[0]

        User.objects.filter(
            pk=self.provider_user.pk
        ).update(
            role=User.Role.CUSTOMER
        )

        # The actor remains stale in Python memory.

        with self.assertRaises(
            PermissionDenied
        ):

            reject_booking(
                actor=self.provider_user,
                booking_id=booking.pk,
                reason="رفض غير مصرح به",
            )

        booking.refresh_from_db()

        self.assertEqual(
            booking.status,
            Booking.Status.PENDING,
        )

        self.assertFalse(
            Notification.objects.filter(
                deduplication_key=(
                    f"booking:{booking.pk}:rejected"
                )
            ).exists()
        )

    def test_stale_customer_role_cannot_cancel_booking(self):

        booking = self.submit()[0]

        User.objects.filter(
            pk=self.customer.pk
        ).update(
            role=User.Role.PROVIDER
        )

        with self.assertRaises(
            PermissionDenied
        ):

            cancel_booking(
                actor=self.customer,
                booking_id=booking.pk,
                reason="إلغاء غير مصرح به",
            )

        booking.refresh_from_db()

        self.assertEqual(
            booking.status,
            Booking.Status.PENDING,
        )

    def test_stale_admin_permissions_cannot_cancel_booking(self):

        booking = self.submit()[0]

        admin = User.objects.create_superuser(
            username="retry_admin",
            password="TestPassword123!",
        )

        User.objects.filter(
            pk=admin.pk
        ).update(
            is_superuser=False,
            is_staff=True,
        )

        with self.assertRaises(
            PermissionDenied
        ):

            cancel_booking(
                actor=admin,
                booking_id=booking.pk,
                reason="إلغاء إداري غير مصرح به",
            )

        booking.refresh_from_db()

        self.assertEqual(
            booking.status,
            Booking.Status.PENDING,
        )
