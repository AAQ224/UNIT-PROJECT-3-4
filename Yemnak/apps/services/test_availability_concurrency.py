
import uuid

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event as ThreadEvent
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import (
    close_old_connections,
    connection,
    connections,
    transaction,
)
from django.test import TransactionTestCase

from apps.bookings.models import Booking
from apps.bookings.review_token import make_review_token
from apps.bookings.services import (
    cancel_booking,
    confirm_booking,
    submit_event_bookings,
)
from apps.bookings.test_fixtures import ensure_booking_test_categories
from apps.bookings.tests import BookingTestMixin
from apps.events.models import Event
from apps.notifications.models import Notification

from .availability import (
    get_available_services,
    is_service_available,
    set_service_availability,
)
from .models import Service, ServiceAvailability


State = ServiceAvailability.State


# ==========================================
# AVAILABILITY CONCURRENCY TESTS
# ==========================================

class AvailabilityConcurrencyTests(
    BookingTestMixin,
    TransactionTestCase,
):
    THREAD_TIMEOUT = 30

    def setUp(self):
        super().setUp()

        if connection.vendor != "sqlite":
            self.skipTest("SQLite-specific concurrency tests.")

        ensure_booking_test_categories()
        type(self).setUpTestData()

        self.assertFalse(connection.in_atomic_block)

    # ======================================
    # THREAD EXECUTION
    # ======================================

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
                    return "success", operation()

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

    def assert_expected_error(self, result, exception_type):
        status, error = result

        self.assertEqual(status, "error", result)

        self.assertIsInstance(error, exception_type)

    # ======================================
    # AVAILABILITY HELPERS
    # ======================================

    def set_state(self, state):
        return set_service_availability(
            actor=self.provider_user,
            service=self.service,
            date=self.event.date,
            state=state,
        )

    def block_day(self):
        return self.set_state(State.BLOCKED)

    def reopen_day(self):
        return self.set_state(State.AVAILABLE)

    def get_availability_rows(self):
        return ServiceAvailability.objects.filter(
            service=self.service,
            date=self.event.date,
        )

    def is_available(self):
        return is_service_available(
            service=self.service,
            date=self.event.date,
        )

    def is_listed_as_available(self):
        return get_available_services(
            queryset=Service.objects.public(),
            date=self.event.date,
        ).filter(pk=self.service.pk).exists()

    def count_notifications(self, booking, action):
        return Notification.objects.filter(
            deduplication_key=(
                f"booking:{booking.pk}:{action}"
            )
        ).count()

    def prepare_submission(self):
        submission_id = uuid.uuid4()

        token = make_review_token(
            actor=self.customer,
            event=self.event,
            submission_id=submission_id,
        )

        def operation():
            return submit_event_bookings(
                actor=self.customer,
                event=self.event,
                submission_id=submission_id,
                review_token=token,
            )

        return operation

    # ======================================
    # CONFIRMATION VS MANUAL BLOCK
    # ======================================

    def test_simultaneous_confirmation_and_block_cannot_both_succeed(self):
        booking = self.submit()[0]

        confirmation, blocking = self.run_concurrently(
            lambda: confirm_booking(
                actor=self.provider_user,
                booking_id=booking.pk,
            ),
            self.block_day,
        )

        successes = [
            result
            for result in (confirmation, blocking)
            if result[0] == "success"
        ]

        self.assertEqual(
            len(successes),
            1,
            (confirmation, blocking),
        )

        booking.refresh_from_db()

        if confirmation[0] == "success":

            # Confirmation acquired the write lock first.

            self.assert_expected_error(
                blocking,
                ValidationError,
            )

            self.assertEqual(
                booking.status,
                Booking.Status.CONFIRMED,
            )

            self.assertFalse(
                self.get_availability_rows().filter(
                    state=State.BLOCKED,
                ).exists()
            )

            self.assertEqual(
                self.count_notifications(
                    booking,
                    "confirmed",
                ),
                1,
            )

        else:

            # Manual blocking acquired the write lock first.

            self.assertEqual(
                blocking[0],
                "success",
                blocking,
            )

            self.assert_expected_error(
                confirmation,
                ValidationError,
            )

            self.assertEqual(
                booking.status,
                Booking.Status.PENDING,
            )

            self.assertEqual(
                self.get_availability_rows().get().state,
                State.BLOCKED,
            )

            self.assertEqual(
                self.count_notifications(
                    booking,
                    "confirmed",
                ),
                0,
            )

        self.assertFalse(self.is_available())

        self.assertFalse(self.is_listed_as_available())

        self.assertEqual(Booking.objects.count(), 1)

    # ======================================
    # BOOKING SUBMISSION VS MANUAL BLOCK
    # ======================================

    def test_simultaneous_submission_and_block_remain_consistent(self):
        submit_operation = self.prepare_submission()

        submission, blocking = self.run_concurrently(
            submit_operation,
            self.block_day,
        )

        self.assertEqual(
            blocking[0],
            "success",
            blocking,
        )

        self.assertEqual(
            self.get_availability_rows().count(),
            1,
        )

        self.assertEqual(
            self.get_availability_rows().get().state,
            State.BLOCKED,
        )

        if submission[0] == "success":

            # Submission happened before manual blocking.
            # Pending bookings do not occupy the day.

            booking = Booking.objects.get(
                event=self.event,
                service=self.service,
            )

            self.assertEqual(
                booking.status,
                Booking.Status.PENDING,
            )

            self.assertEqual(
                self.count_notifications(
                    booking,
                    "created",
                ),
                1,
            )

            self.assertEqual(
                Booking.objects.count(),
                1,
            )

        else:

            # Blocking happened before submission.

            self.assert_expected_error(
                submission,
                ValidationError,
            )

            self.assertFalse(
                Booking.objects.filter(
                    event=self.event,
                    service=self.service,
                ).exists()
            )

            self.assertFalse(
                Notification.objects.filter(
                    notification_type=(
                        Notification.Type.BOOKING
                    ),
                ).exists()
            )

        self.assertFalse(self.is_available())

        self.assertFalse(self.is_listed_as_available())

    # ======================================
    # CANCELLATION VS MANUAL BLOCK
    # ======================================

    def test_simultaneous_cancellation_and_block_remain_consistent(self):
        booking = self.submit()[0]

        confirm_booking(
            actor=self.provider_user,
            booking_id=booking.pk,
        )

        cancellation, blocking = self.run_concurrently(
            lambda: cancel_booking(
                actor=self.customer,
                booking_id=booking.pk,
                reason="تغيرت خطة المناسبة",
            ),
            self.block_day,
        )

        self.assertEqual(
            cancellation[0],
            "success",
            cancellation,
        )

        booking.refresh_from_db()

        self.assertEqual(
            booking.status,
            Booking.Status.CANCELLED,
        )

        self.assertEqual(
            booking.cancelled_by_id,
            self.customer.pk,
        )

        self.assertEqual(
            self.count_notifications(
                booking,
                "cancelled",
            ),
            1,
        )

        if blocking[0] == "success":

            # The booking was cancelled before blocking.

            self.assertEqual(
                self.get_availability_rows().get().state,
                State.BLOCKED,
            )

            self.assertFalse(self.is_available())

            self.assertFalse(
                self.is_listed_as_available()
            )

        else:

            # Blocking was attempted while the booking
            # was still confirmed.

            self.assert_expected_error(
                blocking,
                ValidationError,
            )

            self.assertFalse(
                self.get_availability_rows().exists()
            )

            self.assertTrue(self.is_available())

            self.assertTrue(
                self.is_listed_as_available()
            )

    # ======================================
    # MANUAL BLOCK VS REOPEN
    # ======================================

    def test_simultaneous_block_and_reopen_keep_one_availability_row(self):
        blocking, reopening = self.run_concurrently(
            self.block_day,
            self.reopen_day,
        )

        self.assertEqual(
            blocking[0],
            "success",
            blocking,
        )

        self.assertEqual(
            reopening[0],
            "success",
            reopening,
        )

        rows = self.get_availability_rows()

        self.assertEqual(rows.count(), 1)

        row = rows.get()

        self.assertIn(
            row.state,
            [State.AVAILABLE, State.BLOCKED],
        )

        expected_availability = (
            row.state == State.AVAILABLE
        )

        self.assertEqual(
            self.is_available(),
            expected_availability,
        )

        self.assertEqual(
            self.is_listed_as_available(),
            expected_availability,
        )

        self.assertFalse(Booking.objects.exists())

    # ======================================
    # DUPLICATE MANUAL BLOCK
    # ======================================

    def test_simultaneous_identical_blocks_keep_one_availability_row(self):
        first, second = self.run_concurrently(
            self.block_day,
            self.block_day,
        )

        self.assertEqual(
            first[0],
            "success",
            first,
        )

        self.assertEqual(
            second[0],
            "success",
            second,
        )

        self.assertEqual(
            first[1].pk,
            second[1].pk,
        )

        self.assertEqual(
            self.get_availability_rows().count(),
            1,
        )

        self.assertEqual(
            self.get_availability_rows().get().state,
            State.BLOCKED,
        )

        self.assertFalse(self.is_available())

        self.assertFalse(self.is_listed_as_available())

    # ======================================
    # REAL SQLITE WRITE LOCK
    # ======================================

    def test_availability_write_retries_after_real_sqlite_lock(self):
        event_id = self.event.pk

        writer_ready = ThreadEvent()
        release_writer = ThreadEvent()
        writer_finished = ThreadEvent()

        retry_delays = []

        updated_title = "تم الحفظ بواسطة الكاتب الأول"

        def lock_holder():
            close_old_connections()

            try:
                with transaction.atomic():

                    Event.objects.filter(
                        pk=event_id,
                    ).update(
                        title=updated_title,
                    )

                    writer_ready.set()

                    if not release_writer.wait(
                        self.THREAD_TIMEOUT
                    ):
                        raise TimeoutError(
                            "Writer release timed out."
                        )

            finally:
                writer_finished.set()

                connections.close_all()

        def release_on_retry(delay):
            retry_delays.append(delay)

            release_writer.set()

            if not writer_finished.wait(
                self.THREAD_TIMEOUT
            ):
                raise TimeoutError(
                    "Writer commit timed out."
                )

        def contender():
            close_old_connections()

            try:
                db = connections["default"]

                with db.cursor() as cursor:
                    cursor.execute(
                        "PRAGMA busy_timeout = 0"
                    )

                return self.block_day()

            finally:
                connections.close_all()

        with ThreadPoolExecutor(
            max_workers=2
        ) as executor:

            writer_future = executor.submit(
                lock_holder
            )

            try:
                self.assertTrue(
                    writer_ready.wait(
                        self.THREAD_TIMEOUT
                    )
                )

                with patch(
                    "apps.bookings.services.time.sleep",
                    side_effect=release_on_retry,
                ):

                    contender_future = executor.submit(
                        contender
                    )

                    row = contender_future.result(
                        timeout=self.THREAD_TIMEOUT
                    )

                    self.assertEqual(
                        row.state,
                        State.BLOCKED,
                    )

            finally:
                release_writer.set()

                writer_future.result(
                    timeout=self.THREAD_TIMEOUT
                )

        self.event.refresh_from_db()

        self.assertEqual(
            self.event.title,
            updated_title,
        )

        self.assertEqual(
            retry_delays,
            [0.05],
        )

        self.assertEqual(
            self.get_availability_rows().count(),
            1,
        )

        self.assertEqual(
            self.get_availability_rows().get().state,
            State.BLOCKED,
        )

        self.assertFalse(self.is_available())

        self.assertFalse(self.is_listed_as_available())
