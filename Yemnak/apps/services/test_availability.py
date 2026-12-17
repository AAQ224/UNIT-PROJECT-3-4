from datetime import date, datetime, timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase

from . import availability
from .models import Service, ServiceAvailability
from .test_provider_services import add_service, make_provider

State = ServiceAvailability.State
User = get_user_model()


class AvailabilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user, cls.profile = make_provider("av2_owner")
        cls.service = add_service(cls.profile, "خدمة التوفر")
        cls.other = add_service(cls.profile, "خدمة أخرى")
        cls.day = availability.today_in_riyadh() + timedelta(days=30)

    def mark(self, service, day, state=State.BLOCKED):
        return ServiceAvailability.objects.create(service=service, date=day, state=state)

    def check(self, service=None, day=None):
        return availability.is_service_available(service=service or self.service, date=day or self.day)

    def test_available_by_default(self):
        self.assertTrue(self.check())

    def test_blocked_day_is_unavailable(self):
        self.mark(self.service, self.day)
        self.assertFalse(self.check())

    def test_explicit_available_row_is_available(self):
        self.mark(self.service, self.day, State.AVAILABLE)
        self.assertTrue(self.check())

    def test_block_is_per_service_and_per_day(self):
        self.mark(self.service, self.day)
        self.assertTrue(self.check(self.other))
        self.assertTrue(self.check(day=self.day + timedelta(days=1)))

    def test_datetime_is_accepted_and_non_date_rejected(self):
        self.mark(self.service, self.day)
        noon = datetime.combine(self.day, datetime.min.time()).replace(hour=18)
        self.assertFalse(self.check(day=noon))
        with self.assertRaises(TypeError):
            self.check(day="2026-12-20")

    def test_arguments_must_be_keywords(self):
        with self.assertRaises(TypeError):
            availability.is_service_available(self.service, self.day)

    def test_occupied_day_is_unavailable(self):
        with mock.patch.object(availability, "_is_occupied", return_value=True) as occupied:
            self.assertFalse(
                availability.is_service_available(service=self.service, date=self.day, exclude_booking_id=7)
            )
        self.assertEqual(occupied.call_args.kwargs["exclude_booking_id"], 7)

    def test_validate_rejects_past_blocked_and_occupied(self):
        availability.validate_service_availability(service=self.service, date=self.day)
        yesterday = availability.today_in_riyadh() - timedelta(days=1)
        with self.assertRaises(ValidationError):
            availability.validate_service_availability(service=self.service, date=yesterday)
        self.mark(self.service, self.day)
        with self.assertRaises(ValidationError):
            availability.validate_service_availability(service=self.service, date=self.day)
        ServiceAvailability.objects.all().delete()
        with mock.patch.object(availability, "_is_occupied", return_value=True):
            with self.assertRaises(ValidationError):
                availability.validate_service_availability(service=self.service, date=self.day)

    def test_validate_accepts_today(self):
        availability.validate_service_availability(service=self.service, date=availability.today_in_riyadh())

    def test_get_available_services_excludes_blocked(self):
        self.mark(self.service, self.day)
        result = availability.get_available_services(
            queryset=Service.objects.filter(provider=self.profile), date=self.day
        )
        self.assertEqual(list(result), [self.other])
        self.assertEqual(
            set(availability.get_available_services(
                queryset=Service.objects.filter(provider=self.profile),
                date=self.day + timedelta(days=1),
            )),
            {self.service, self.other},
        )

    def test_blocked_dates_in_range(self):
        d = self.day
        self.mark(self.service, d)
        self.mark(self.service, d + timedelta(days=1), State.AVAILABLE)
        self.mark(self.service, d + timedelta(days=2))
        self.mark(self.service, d + timedelta(days=40))
        self.mark(self.other, d + timedelta(days=3))
        result = availability.blocked_dates(
            service=self.service, start=d - timedelta(days=1), end=d + timedelta(days=10)
        )
        self.assertEqual(result, {d, d + timedelta(days=2)})


class SetAvailabilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user, cls.profile = make_provider("set_owner")
        cls.stranger, _ = make_provider("set_stranger")
        cls.service = add_service(cls.profile, "خدمتي")
        cls.day = availability.today_in_riyadh() + timedelta(days=10)

    def set(self, actor=None, state=State.BLOCKED, day=None, service=None):
        return availability.set_service_availability(
            actor=actor or self.user, service=service or self.service,
            date=day or self.day, state=state,
        )

    def test_owner_can_block_and_reopen(self):
        row = self.set()
        self.assertEqual(row.state, State.BLOCKED)
        self.assertFalse(availability.is_service_available(service=self.service, date=self.day))
        self.set(state=State.AVAILABLE)
        self.assertEqual(ServiceAvailability.objects.filter(service=self.service).count(), 1)
        self.assertTrue(availability.is_service_available(service=self.service, date=self.day))

    def test_other_provider_cannot_change_availability(self):
        with self.assertRaises(PermissionDenied):
            self.set(actor=self.stranger)
        self.assertFalse(ServiceAvailability.objects.exists())

    def test_invalid_state_and_past_date(self):
        with self.assertRaises(ValidationError):
            self.set(state="booked")
        with self.assertRaises(ValidationError):
            self.set(day=availability.today_in_riyadh() - timedelta(days=1))
        self.assertFalse(ServiceAvailability.objects.exists())

    def test_cannot_block_an_occupied_day(self):
        with mock.patch.object(availability, "_is_occupied", return_value=True):
            with self.assertRaises(ValidationError):
                self.set()
            self.set(state=State.AVAILABLE)
        self.assertFalse(ServiceAvailability.objects.filter(state=State.BLOCKED).exists())
