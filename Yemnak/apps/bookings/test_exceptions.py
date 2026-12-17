
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from .exceptions import (
    BookingError,
    BookingConflictError,
    PriceChangedError,
    InvalidBookingTransition,
    DuplicateBookingError,
    BookingBusyError,
)


class BookingExceptionTests(SimpleTestCase):

    def test_conflict_is_booking_error(self):
        error = BookingConflictError()

        self.assertIsInstance(error, BookingError)

    def test_conflict_is_validation_error(self):
        error = BookingConflictError()

        self.assertIsInstance(error, ValidationError)

    def test_conflict_preserves_default_message(self):
        error = BookingConflictError()

        self.assertEqual(
            error.message,
            BookingConflictError.default_message,
        )

    def test_conflict_preserves_custom_message(self):
        message = "الخدمة محجوزة في هذا اليوم."

        error = BookingConflictError(message)

        self.assertEqual(error.message, message)

    def test_conflict_exposes_django_messages(self):
        message = "هذا الموعد غير متاح."

        error = BookingConflictError(message)

        self.assertEqual(error.messages, [message])

    def test_conflict_exposes_validation_code(self):
        error = BookingConflictError()

        self.assertEqual(
            error.code,
            "booking_conflict",
        )

    def test_conflict_preserves_plain_string(self):
        message = "الخدمة غير متاحة."

        error = BookingConflictError(message)

        self.assertEqual(str(error), message)

    def test_conflict_can_be_caught_as_booking_error(self):
        with self.assertRaises(BookingError):
            raise BookingConflictError()

    def test_conflict_can_be_caught_as_validation_error(self):
        with self.assertRaises(ValidationError):
            raise BookingConflictError()

    def test_conflict_supports_django_error_list(self):
        error = BookingConflictError()

        errors = error.update_error_dict({})

        self.assertIn("__all__", errors)

        self.assertEqual(
            errors["__all__"][0].message,
            error.message,
        )

    def test_other_booking_errors_keep_original_contract(self):
        exception_classes = (
            BookingError,
            PriceChangedError,
            InvalidBookingTransition,
            DuplicateBookingError,
            BookingBusyError,
        )

        for exception_class in exception_classes:
            with self.subTest(exception=exception_class):

                error = exception_class()

                self.assertIsInstance(
                    error,
                    BookingError,
                )

                self.assertNotIsInstance(
                    error,
                    ValidationError,
                )

                self.assertEqual(
                    error.message,
                    exception_class.default_message,
                )

                self.assertEqual(
                    str(error),
                    exception_class.default_message,
                )
