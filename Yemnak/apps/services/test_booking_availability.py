
from datetime import timedelta
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase

from apps.accounts.models import User
from apps.bookings.exceptions import BookingConflictError
from apps.bookings.models import Booking
from apps.bookings.services import (
    cancel_booking,
    complete_booking,
    confirm_booking,
    reject_booking,
)
from apps.bookings.tests import BookingTestMixin

from .availability import (
    blocked_dates,
    get_available_services,
    is_service_available,
    set_service_availability,
    today_in_riyadh,
    validate_service_availability,
)
from .models import Service, ServiceAvailability


class BookingAvailabilityTests(BookingTestMixin, TestCase):

    def available(self, day=None, exclude_booking_id=None):
        return is_service_available(
            service=self.service,
            date=day or self.event.date,
            exclude_booking_id=exclude_booking_id,
        )

    def set_state(self, state, actor=None, day=None):
        return set_service_availability(
            actor=actor or self.provider_user,
            service=self.service,
            date=day or self.event.date,
            state=state,
        )

    def listed_as_available(self, day=None):
        return get_available_services(
            queryset=Service.objects.public(),
            date=day or self.event.date,
        ).filter(pk=self.service.pk).exists()

    def make_confirmed(self):
        booking = self.submit()[0]

        return confirm_booking(
            actor=self.provider_user,
            booking_id=booking.pk,
        )

    # ======================================
    # DEFAULT AVAILABILITY
    # ======================================

    def test_missing_availability_record_means_available(self):
        self.assertTrue(self.available())
        self.assertTrue(self.listed_as_available())

    def test_past_day_is_not_available(self):
        yesterday = today_in_riyadh() - timedelta(days=1)

        self.assertFalse(self.available(yesterday))
        self.assertFalse(self.listed_as_available(yesterday))

        with self.assertRaises(ValidationError):
            validate_service_availability(
                service=self.service,
                date=yesterday,
            )

    # ======================================
    # PENDING BOOKINGS
    # ======================================

    def test_pending_booking_does_not_occupy_day(self):
        self.submit()

        self.assertTrue(self.available())
        self.assertTrue(self.listed_as_available())

    def test_pending_booking_day_can_be_blocked(self):
        booking = self.submit()[0]

        self.set_state(ServiceAvailability.State.BLOCKED)

        self.assertFalse(self.available())

        with self.assertRaises(ValidationError):
            confirm_booking(
                actor=self.provider_user,
                booking_id=booking.pk,
            )

        booking.refresh_from_db()

        self.assertEqual(
            booking.status,
            Booking.Status.PENDING,
        )

    # ======================================
    # CONFIRMED BOOKINGS
    # ======================================

    def test_confirmed_booking_occupies_day(self):
        self.make_confirmed()

        self.assertFalse(self.available())

    def test_confirmed_service_is_excluded_from_available_queryset(self):
        self.make_confirmed()

        self.assertFalse(self.listed_as_available())

    def test_confirmed_booking_raises_booking_conflict(self):
        self.make_confirmed()

        with self.assertRaises(BookingConflictError):
            validate_service_availability(
                service=self.service,
                date=self.event.date,
            )

    def test_confirmed_booking_cannot_be_manually_blocked(self):
        self.make_confirmed()

        with self.assertRaises(ValidationError):
            self.set_state(ServiceAvailability.State.BLOCKED)

        self.assertFalse(
            ServiceAvailability.objects.filter(
                service=self.service,
                date=self.event.date,
            ).exists()
        )

    def test_available_override_does_not_remove_booking_occupancy(self):
        booking = self.make_confirmed()

        self.set_state(ServiceAvailability.State.AVAILABLE)

        self.assertFalse(self.available())
        self.assertFalse(self.listed_as_available())

        booking.refresh_from_db()

        self.assertEqual(
            booking.status,
            Booking.Status.CONFIRMED,
        )

    def test_excluding_same_booking_removes_its_conflict(self):
        booking = self.make_confirmed()

        self.assertTrue(
            self.available(exclude_booking_id=booking.pk)
        )

        validate_service_availability(
            service=self.service,
            date=self.event.date,
            exclude_booking_id=booking.pk,
        )

    def test_booking_does_not_occupy_other_dates(self):
        self.make_confirmed()

        other_day = self.event.date + timedelta(days=1)

        self.assertTrue(self.available(other_day))
        self.assertTrue(self.listed_as_available(other_day))

    # ======================================
    # COMPLETED BOOKINGS
    # ======================================

    def test_completed_booking_still_occupies_day(self):
        booking = self.make_confirmed()

        today = today_in_riyadh()

        Booking.objects.filter(pk=booking.pk).update(
            event_date=today,
        )

        complete_booking(
            actor=self.provider_user,
            booking_id=booking.pk,
        )

        self.assertFalse(self.available(today))
        self.assertFalse(self.listed_as_available(today))

    def test_completed_booking_day_cannot_be_blocked(self):
        booking = self.make_confirmed()

        today = today_in_riyadh()

        Booking.objects.filter(pk=booking.pk).update(
            event_date=today,
        )

        complete_booking(
            actor=self.provider_user,
            booking_id=booking.pk,
        )

        with self.assertRaises(ValidationError):
            self.set_state(
                ServiceAvailability.State.BLOCKED,
                day=today,
            )

    # ======================================
    # CANCELLED AND REJECTED BOOKINGS
    # ======================================

    def test_cancelled_booking_releases_occupied_day(self):
        booking = self.make_confirmed()

        cancel_booking(
            actor=self.customer,
            booking_id=booking.pk,
            reason="تغيرت خطة المناسبة",
        )

        self.assertTrue(self.available())
        self.assertTrue(self.listed_as_available())

    def test_rejected_booking_does_not_occupy_day(self):
        booking = self.submit()[0]

        reject_booking(
            actor=self.provider_user,
            booking_id=booking.pk,
            reason="عدم التوفر",
        )

        self.assertTrue(self.available())
        self.assertTrue(self.listed_as_available())

    # ======================================
    # MANUAL AVAILABILITY
    # ======================================

    def test_manual_block_excludes_service(self):
        self.set_state(ServiceAvailability.State.BLOCKED)

        self.assertFalse(self.available())
        self.assertFalse(self.listed_as_available())

    def test_manual_available_releases_blocked_day(self):
        self.set_state(ServiceAvailability.State.BLOCKED)

        self.set_state(ServiceAvailability.State.AVAILABLE)

        self.assertTrue(self.available())
        self.assertTrue(self.listed_as_available())

        self.assertEqual(
            ServiceAvailability.objects.filter(
                service=self.service,
                date=self.event.date,
            ).count(),
            1,
        )

    def test_blocked_dates_returns_only_manual_blocks(self):
        blocked_day = self.event.date + timedelta(days=1)

        self.make_confirmed()

        self.set_state(
            ServiceAvailability.State.BLOCKED,
            day=blocked_day,
        )

        result = blocked_dates(
            service=self.service,
            start=self.event.date,
            end=blocked_day,
        )

        self.assertEqual(result, {blocked_day})

    def test_invalid_state_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.set_state("invalid")

    def test_cannot_change_availability_for_past_day(self):
        yesterday = today_in_riyadh() - timedelta(days=1)

        with self.assertRaises(ValidationError):
            self.set_state(
                ServiceAvailability.State.BLOCKED,
                day=yesterday,
            )

    # ======================================
    # AUTHORIZATION
    # ======================================

    def test_customer_cannot_change_availability(self):
        with self.assertRaises(PermissionDenied):
            self.set_state(
                ServiceAvailability.State.BLOCKED,
                actor=self.customer,
            )

    def test_other_provider_cannot_change_availability(self):
        other_provider = User.objects.create_user(
            username="availability_other_provider",
            password="TestPassword123!",
            role=User.Role.PROVIDER,
        )

        with self.assertRaises(PermissionDenied):
            self.set_state(
                ServiceAvailability.State.BLOCKED,
                actor=other_provider,
            )

    def test_stale_inactive_provider_cannot_change_availability(self):
        User.objects.filter(pk=self.provider_user.pk).update(
            is_active=False,
        )

        with self.assertRaises(PermissionDenied):
            self.set_state(ServiceAvailability.State.BLOCKED)

        self.assertFalse(
            ServiceAvailability.objects.filter(
                service=self.service,
            ).exists()
        )

    def test_stale_provider_role_cannot_change_availability(self):
        User.objects.filter(pk=self.provider_user.pk).update(
            role=User.Role.CUSTOMER,
        )

        with self.assertRaises(PermissionDenied):
            self.set_state(ServiceAvailability.State.BLOCKED)

    # ======================================
    # SHARED WRITE TRANSACTION
    # ======================================

    def test_availability_uses_booking_write_transaction(self):
        from apps.bookings.services import run_write_transaction

        with patch(
            "apps.bookings.services.run_write_transaction",
            wraps=run_write_transaction,
        ) as mocked_transaction:

            self.set_state(ServiceAvailability.State.BLOCKED)

        mocked_transaction.assert_called_once()

    # ======================================
    # PUBLIC VISIBILITY
    # ======================================

    def test_available_queryset_preserves_public_visibility(self):
        Service.objects.filter(pk=self.service.pk).update(
            status=Service.Status.DRAFT,
        )

        self.assertFalse(self.listed_as_available())

    # ======================================
    # QUERY EFFICIENCY
    # ======================================

    def test_available_services_filter_uses_single_query(self):
        queryset = Service.objects.public()

        with self.assertNumQueries(1):
            services = list(
                get_available_services(
                    queryset=queryset,
                    date=self.event.date,
                )
            )

        self.assertIn(self.service, services)
