
import uuid

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Event as ThreadEvent
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import (
    close_old_connections,
    connection,
    connections,
    transaction,
)
from django.http import Http404
from django.test import TransactionTestCase

from apps.events.event_services import (
    delete_event,
    save_event_update,
)
from apps.events.forms import EventForm
from apps.events.models import Event, EventService
from apps.notifications.models import Notification

from .exceptions import (
    DuplicateBookingError,
    InvalidBookingTransition,
    PriceChangedError,
)
from .models import Booking
from .review_token import make_review_token
from .services import (
    cancel_booking,
    confirm_booking,
    run_write_transaction,
    submit_event_bookings,
)
from .test_fixtures import ensure_booking_test_categories
from .tests import BookingTestMixin


# ==========================================
# CONCURRENCY TESTS
# ==========================================

class BookingConcurrencyTests(
    BookingTestMixin,
    TransactionTestCase,
):

    THREAD_TIMEOUT = 30

    def setUp(self):
        super().setUp()

        if connection.vendor != "sqlite":
            self.skipTest(
                "SQLite-specific concurrency tests."
            )

        ensure_booking_test_categories()
        type(self).setUpTestData()

        self.assertFalse(
            connection.in_atomic_block
        )

    # ======================================
    # THREAD HELPERS
    # ======================================

    def run_concurrently(self, *operations):
        """
        Run operations in separate threads.

        Each thread uses its own Django database
        connection. All threads start together.
        """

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

                    return (
                        "success",
                        result,
                    )

                except Exception as error:

                    return (
                        "error",
                        error,
                    )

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
                future.result(
                    timeout=self.THREAD_TIMEOUT
                )
                for future in futures
            ]

    def assert_expected_error(
        self,
        result,
        exception_type,
    ):

        status, error = result

        self.assertEqual(
            status,
            "error",
            result,
        )

        self.assertIsInstance(
            error,
            exception_type,
        )

    # ======================================
    # BOOKING HELPERS
    # ======================================

    def prepare_submission(
        self,
        *,
        actor=None,
        event=None,
        submission_id=None,
    ):

        actor = actor or self.customer
        event = event or self.event

        submission_id = (
            submission_id or uuid.uuid4()
        )

        token = make_review_token(
            actor=actor,
            event=event,
            submission_id=submission_id,
        )

        def operation():

            return submit_event_bookings(
                actor=actor,
                event=event,
                submission_id=submission_id,
                review_token=token,
            )

        return operation

    def make_competing_event(self):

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

        return event

    def count_booking_notifications(
        self,
        booking,
        event,
    ):

        return Notification.objects.filter(
            deduplication_key=(
                f"booking:{booking.pk}:{event}"
            )
        ).count()

    def make_date_update_form(self):

        event = Event.objects.get(
            pk=self.event.pk
        )

        new_date = (
            event.date + timedelta(days=10)
        )

        form = EventForm(
            {
                "title": event.title,
                "event_type": event.event_type,
                "date": new_date.isoformat(),
                "location": event.location,
                "guests_count": event.guests_count,
                "budget": (
                    str(event.budget)
                    if event.budget is not None
                    else ""
                ),
                "notes": event.notes,
            },
            instance=event,
        )

        self.assertTrue(
            form.is_valid(),
            form.errors,
        )

        return form, new_date

    # ======================================
    # SAME SUBMISSION ID
    # ======================================

    def test_simultaneous_identical_submissions_create_one_booking(self):

        submission_id = uuid.uuid4()

        first_operation = self.prepare_submission(
            submission_id=submission_id
        )

        second_operation = self.prepare_submission(
            submission_id=submission_id
        )

        results = self.run_concurrently(
            first_operation,
            second_operation,
        )

        for status, value in results:

            self.assertEqual(
                status,
                "success",
                value,
            )

        first_booking = results[0][1][0]
        second_booking = results[1][1][0]

        self.assertEqual(
            first_booking.pk,
            second_booking.pk,
        )

        self.assertEqual(
            Booking.objects.count(),
            1,
        )

        self.assertEqual(
            Booking.objects.filter(
                submission_id=submission_id
            ).count(),
            1,
        )

        self.assertEqual(
            self.count_booking_notifications(
                first_booking,
                "created",
            ),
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

    # ======================================
    # DIFFERENT SUBMISSION IDS
    # ======================================

    def test_simultaneous_different_submissions_cannot_duplicate_booking(self):

        first_operation = self.prepare_submission(
            submission_id=uuid.uuid4()
        )

        second_operation = self.prepare_submission(
            submission_id=uuid.uuid4()
        )

        results = self.run_concurrently(
            first_operation,
            second_operation,
        )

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

        self.assert_expected_error(
            failures[0],
            DuplicateBookingError,
        )

        self.assertEqual(
            Booking.objects.filter(
                event=self.event,
                service=self.service,
                status=Booking.Status.PENDING,
            ).count(),
            1,
        )

        self.assertEqual(
            Booking.objects.count(),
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

    # ======================================
    # COMPETING CONFIRMATIONS
    # ======================================

    def test_simultaneous_confirmations_allow_only_one_winner(self):

        first = self.submit()[0]

        other_event = self.make_competing_event()

        second = self.submit(
            actor=self.other_customer,
            event=other_event,
        )[0]

        results = self.run_concurrently(
            lambda: confirm_booking(
                actor=self.provider_user,
                booking_id=first.pk,
            ),
            lambda: confirm_booking(
                actor=self.provider_user,
                booking_id=second.pk,
            ),
        )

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

        self.assert_expected_error(
            failures[0],
            InvalidBookingTransition,
        )

        first.refresh_from_db()
        second.refresh_from_db()

        self.assertCountEqual(
            [first.status, second.status],
            [
                Booking.Status.CONFIRMED,
                Booking.Status.REJECTED,
            ],
        )

        confirmed = Booking.objects.get(
            service=self.service,
            event_date=self.event.date,
            status=Booking.Status.CONFIRMED,
        )

        rejected = Booking.objects.get(
            service=self.service,
            event_date=self.event.date,
            status=Booking.Status.REJECTED,
        )

        self.assertIsNotNone(
            confirmed.confirmed_at
        )

        self.assertIsNotNone(
            rejected.rejected_at
        )

        self.assertTrue(
            rejected.rejection_reason
        )

        self.assertEqual(
            self.count_booking_notifications(
                confirmed,
                "confirmed",
            ),
            1,
        )

        self.assertEqual(
            self.count_booking_notifications(
                rejected,
                "rejected",
            ),
            1,
        )

        self.assertEqual(
            self.count_booking_notifications(
                rejected,
                "confirmed",
            ),
            0,
        )

        self.assertEqual(
            self.count_booking_notifications(
                confirmed,
                "rejected",
            ),
            0,
        )

        rejected_notification = (
            Notification.objects.get(
                deduplication_key=(
                    f"booking:{rejected.pk}:rejected"
                )
            )
        )

        self.assertIsNone(
            rejected_notification.sender_id
        )

    # ======================================
    # CONFIRMATION VS CANCELLATION
    # ======================================

    def test_simultaneous_confirmation_and_cancellation_remain_consistent(self):

        booking = self.submit()[0]

        confirmation, cancellation = (
            self.run_concurrently(
                lambda: confirm_booking(
                    actor=self.provider_user,
                    booking_id=booking.pk,
                ),
                lambda: cancel_booking(
                    actor=self.customer,
                    booking_id=booking.pk,
                    reason="تغيرت خطة المناسبة",
                ),
            )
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

        self.assertIsNotNone(
            booking.cancelled_at
        )

        self.assertEqual(
            self.count_booking_notifications(
                booking,
                "cancelled",
            ),
            1,
        )

        if confirmation[0] == "success":

            # Confirmation happened first, followed
            # by a valid customer cancellation.

            self.assertIsNotNone(
                booking.confirmed_at
            )

            self.assertEqual(
                self.count_booking_notifications(
                    booking,
                    "confirmed",
                ),
                1,
            )

        else:

            # Cancellation happened first.

            self.assert_expected_error(
                confirmation,
                InvalidBookingTransition,
            )

            self.assertIsNone(
                booking.confirmed_at
            )

            self.assertEqual(
                self.count_booking_notifications(
                    booking,
                    "confirmed",
                ),
                0,
            )

    # ======================================
    # EVENT UPDATE VS BOOKING SUBMISSION
    # ======================================

    def test_simultaneous_event_update_and_submission_cannot_save_stale_booking(self):

        original_date = self.event.date

        form, new_date = (
            self.make_date_update_form()
        )

        submit_operation = (
            self.prepare_submission()
        )

        update_result, submit_result = (
            self.run_concurrently(
                lambda: save_event_update(
                    actor=self.customer,
                    form=form,
                ),
                submit_operation,
            )
        )

        self.event.refresh_from_db()

        if submit_result[0] == "success":

            # Booking submission happened first.
            # The protected event update must fail.

            self.assert_expected_error(
                update_result,
                ValidationError,
            )

            self.assertEqual(
                self.event.date,
                original_date,
            )

            booking = Booking.objects.get(
                event=self.event
            )

            self.assertEqual(
                booking.event_date,
                original_date,
            )

            self.assertEqual(
                booking.status,
                Booking.Status.PENDING,
            )

            self.assertEqual(
                self.count_booking_notifications(
                    booking,
                    "created",
                ),
                1,
            )

        else:

            # The event update happened first.
            # The previously signed token is stale.

            self.assertEqual(
                update_result[0],
                "success",
                update_result,
            )

            self.assert_expected_error(
                submit_result,
                PriceChangedError,
            )

            self.assertEqual(
                self.event.date,
                new_date,
            )

            self.assertFalse(
                Booking.objects.filter(
                    event=self.event
                ).exists()
            )

            self.assertEqual(
                Notification.objects.filter(
                    notification_type=(
                        Notification.Type.BOOKING
                    )
                ).count(),
                0,
            )

    # ======================================
    # EVENT DELETION VS BOOKING SUBMISSION
    # ======================================

    def test_simultaneous_event_deletion_and_submission_remain_consistent(self):

        event_id = self.event.pk

        submit_operation = (
            self.prepare_submission()
        )

        delete_result, submit_result = (
            self.run_concurrently(
                lambda: delete_event(
                    actor=self.customer,
                    event_id=event_id,
                ),
                submit_operation,
            )
        )

        if submit_result[0] == "success":

            self.assert_expected_error(
                delete_result,
                ValidationError,
            )

            self.assertTrue(
                Event.objects.filter(
                    pk=event_id
                ).exists()
            )

            booking = Booking.objects.get(
                event_id=event_id
            )

            self.assertEqual(
                self.count_booking_notifications(
                    booking,
                    "created",
                ),
                1,
            )

        else:

            self.assertEqual(
                delete_result[0],
                "success",
                delete_result,
            )

            self.assert_expected_error(
                submit_result,
                Http404,
            )

            self.assertFalse(
                Event.objects.filter(
                    pk=event_id
                ).exists()
            )

            self.assertFalse(
                Booking.objects.filter(
                    event_id=event_id
                ).exists()
            )

            self.assertEqual(
                Notification.objects.filter(
                    notification_type=(
                        Notification.Type.BOOKING
                    )
                ).count(),
                0,
            )

    # ======================================
    # REAL SQLITE WRITE LOCK
    # ======================================

    def test_real_sqlite_lock_is_retried_after_writer_commits(self):

        event_id = self.event.pk

        writer_ready = ThreadEvent()
        release_writer = ThreadEvent()
        writer_finished = ThreadEvent()

        retry_delays = []

        original_title = self.event.title

        def lock_holder():

            close_old_connections()

            try:
                with transaction.atomic():

                    Event.objects.filter(
                        pk=event_id
                    ).update(
                        title="تم الحفظ بواسطة الكاتب الأول"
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

        def operation():

            event = Event.objects.get(
                pk=event_id
            )

            self.assertEqual(
                event.title,
                "تم الحفظ بواسطة الكاتب الأول",
            )

            event.title = "تم الحفظ بعد إعادة المحاولة"

            event.save(
                update_fields=["title"]
            )

            return event.pk

        def contender():

            close_old_connections()

            try:

                db = connections["default"]

                with db.cursor() as cursor:

                    cursor.execute(
                        "PRAGMA busy_timeout = 0"
                    )

                return run_write_transaction(
                    operation
                )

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

                    result = contender_future.result(
                        timeout=self.THREAD_TIMEOUT
                    )

                self.assertEqual(
                    result,
                    event_id,
                )

            finally:

                release_writer.set()

                writer_future.result(
                    timeout=self.THREAD_TIMEOUT
                )

        self.event.refresh_from_db()

        self.assertNotEqual(
            self.event.title,
            original_title,
        )

        self.assertEqual(
            self.event.title,
            "تم الحفظ بعد إعادة المحاولة",
        )

        self.assertEqual(
            retry_delays,
            [0.05],
        )
