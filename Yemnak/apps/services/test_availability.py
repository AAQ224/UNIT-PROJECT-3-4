from datetime import date, datetime
from unittest import mock

from django.test import TestCase

from . import availability
from .models import ServiceAvailability
from .test_provider_services import add_service, make_provider

DAY = date(2026, 12, 20)
State = ServiceAvailability.State


class AvailabilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        _, cls.profile = make_provider("av2_owner")
        cls.service = add_service(cls.profile, "خدمة التوفر")
        cls.other = add_service(cls.profile, "خدمة أخرى")

    def mark(self, service, day, state=State.BLOCKED):
        return ServiceAvailability.objects.create(service=service, date=day, state=state)

    def test_available_by_default(self):
        self.assertTrue(availability.is_service_available(self.service, DAY))

    def test_blocked_day_is_unavailable(self):
        self.mark(self.service, DAY)
        self.assertFalse(availability.is_service_available(self.service, DAY))

    def test_explicit_available_row_is_available(self):
        self.mark(self.service, DAY, State.AVAILABLE)
        self.assertTrue(availability.is_service_available(self.service, DAY))

    def test_block_is_per_service_and_per_day(self):
        self.mark(self.service, DAY)
        self.assertTrue(availability.is_service_available(self.other, DAY))
        self.assertTrue(availability.is_service_available(self.service, date(2026, 12, 21)))

    def test_datetime_is_accepted(self):
        self.mark(self.service, DAY)
        self.assertFalse(
            availability.is_service_available(self.service, datetime(2026, 12, 20, 18, 0))
        )

    def test_rejects_non_date(self):
        with self.assertRaises(TypeError):
            availability.is_service_available(self.service, "2026-12-20")

    def test_booking_checker_marks_day_unavailable(self):
        checker = mock.Mock(side_effect=lambda service, day: day == DAY)
        with mock.patch.object(availability, "_booking_checkers", []):
            availability.register_booking_checker(checker)
            self.assertFalse(availability.is_service_available(self.service, DAY))
            self.assertTrue(availability.is_service_available(self.service, date(2026, 12, 21)))
            checker.assert_any_call(self.service, DAY)

    def test_register_is_idempotent(self):
        def checker(service, day):
            return False

        with mock.patch.object(availability, "_booking_checkers", []):
            availability.register_booking_checker(checker)
            availability.register_booking_checker(checker)
            self.assertEqual(len(availability._booking_checkers), 1)

    def test_blocked_dates_in_range(self):
        self.mark(self.service, date(2026, 12, 20))
        self.mark(self.service, date(2026, 12, 21), State.AVAILABLE)
        self.mark(self.service, date(2026, 12, 22))
        self.mark(self.service, date(2027, 1, 5))
        self.mark(self.other, date(2026, 12, 23))
        result = availability.blocked_dates(
            self.service, date(2026, 12, 19), date(2026, 12, 31)
        )
        self.assertEqual(result, {date(2026, 12, 20), date(2026, 12, 22)})
