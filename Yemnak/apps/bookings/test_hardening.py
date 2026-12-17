import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.events.models import Event, EventService
from apps.notifications.models import Notification
from apps.providers.models import ProviderProfile
from apps.services.availability import set_service_availability
from apps.services.models import Service, ServiceAvailability

from .exceptions import (
    BookingConflictError,
    DuplicateBookingError,
    InvalidBookingTransition,
    PriceChangedError,
)
from .models import Booking
from .review_token import make_review_token
from .selectors import get_admin_bookings
from .services import (
    cancel_booking,
    complete_booking,
    confirm_booking,
    reject_booking,
    submit_event_bookings,
)
from .tests import BookingTestMixin


class HardeningBase(BookingTestMixin, TestCase):
    def make_event2(self):
        event = Event.objects.create(
            owner=self.other_customer,
            title="مناسبة ثانية",
            event_type="graduation",
            date=self.event.date,
            city="الرياض",
            venue_choice="private",
            location="حي الملقا",
            guests_count=30,
        )
        EventService.objects.create(event=event, service=self.service, quantity=1)
        return event

    def move_to_today(self, booking):
        Booking.objects.filter(pk=booking.pk).update(event_date=timezone.localdate())


class PermissionTests(HardeningBase):
    def test_staff_without_superuser_is_not_admin(self):
        staff = User.objects.create_user(
            username="staff_x", password="Pass12345!", is_staff=True
        )
        booking = self.submit()[0]
        self.assertEqual(get_admin_bookings(staff).count(), 0)
        with self.assertRaises(PermissionDenied):
            cancel_booking(actor=staff, booking_id=booking.pk, reason="سبب")

    def test_inactive_customer_cannot_submit(self):
        User.objects.filter(pk=self.customer.pk).update(is_active=False)
        self.customer.refresh_from_db()
        with self.assertRaises(PermissionDenied):
            self.submit()

    def test_inactive_provider_cannot_decide(self):
        booking = self.submit()[0]
        User.objects.filter(pk=self.provider_user.pk).update(is_active=False)
        self.provider_user.refresh_from_db()
        with self.assertRaises(PermissionDenied):
            confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        with self.assertRaises(PermissionDenied):
            reject_booking(
                actor=self.provider_user, booking_id=booking.pk, reason="سبب"
            )

    def test_customer_role_cannot_decide(self):
        booking = self.submit()[0]
        with self.assertRaises(PermissionDenied):
            confirm_booking(actor=self.customer, booking_id=booking.pk)


class AvailabilityAndProviderStateTests(HardeningBase):
    def test_cannot_confirm_on_blocked_day(self):
        booking = self.submit()[0]
        set_service_availability(
            actor=self.provider_user,
            service=self.service,
            date=self.event.date,
            state=ServiceAvailability.State.BLOCKED,
        )
        with self.assertRaises(ValidationError):
            confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.PENDING)

    def suspend_provider(self):
        non_active = [
            value
            for value, _label in ProviderProfile.Status.choices
            if value != ProviderProfile.Status.ACTIVE
        ][0]
        ProviderProfile.objects.filter(pk=self.provider.pk).update(status=non_active)

    def test_suspended_provider_cannot_confirm(self):
        booking = self.submit()[0]
        self.suspend_provider()
        with self.assertRaises(ValidationError):
            confirm_booking(actor=self.provider_user, booking_id=booking.pk)

    def test_suspended_provider_can_still_reject_pending(self):
        booking = self.submit()[0]
        self.suspend_provider()
        rejected = reject_booking(
            actor=self.provider_user, booking_id=booking.pk, reason="سبب"
        )
        self.assertEqual(rejected.status, Booking.Status.REJECTED)

    def test_suspended_provider_can_still_complete_confirmed(self):
        booking = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        self.move_to_today(booking)
        self.suspend_provider()
        completed = complete_booking(actor=self.provider_user, booking_id=booking.pk)
        self.assertEqual(completed.status, Booking.Status.COMPLETED)


class RaceSimulationTests(HardeningBase):
    def test_second_competing_confirm_fails(self):
        first = self.submit()[0]
        event2 = self.make_event2()
        second = self.submit(actor=self.other_customer, event=event2)[0]
        confirm_booking(actor=self.provider_user, booking_id=first.pk)
        second.refresh_from_db()
        self.assertEqual(second.status, Booking.Status.REJECTED)
        with self.assertRaises(InvalidBookingTransition):
            confirm_booking(actor=self.provider_user, booking_id=second.pk)

    def test_confirm_after_cancel_is_invalid(self):
        booking = self.submit()[0]
        cancel_booking(actor=self.customer, booking_id=booking.pk, reason="سبب")
        with self.assertRaises(InvalidBookingTransition):
            confirm_booking(actor=self.provider_user, booking_id=booking.pk)

    def test_cancel_after_confirm_keeps_rules(self):
        booking = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        self.move_to_today(booking)
        with self.assertRaises(ValidationError):
            cancel_booking(actor=self.customer, booking_id=booking.pk, reason="سبب")
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)

    def test_same_batch_twice_creates_one_booking_and_one_notification_set(self):
        submission_id = uuid.uuid4()
        self.submit(submission_id=submission_id)
        notifications_after_first = Notification.objects.count()
        self.submit(submission_id=submission_id)
        self.assertEqual(Booking.objects.count(), 1)
        self.assertEqual(Notification.objects.count(), notifications_after_first)

    def test_competing_submissions_second_fails_after_confirm(self):
        first = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=first.pk)
        event2 = self.make_event2()
        with self.assertRaises(BookingConflictError):
            self.submit(actor=self.other_customer, event=event2)

    def test_cannot_book_again_after_completion(self):
        booking = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        self.move_to_today(booking)
        complete_booking(actor=self.provider_user, booking_id=booking.pk)
        with self.assertRaises(DuplicateBookingError):
            self.submit()


class ReviewTokenTests(HardeningBase):
    def make_token(self, submission_id, **kwargs):
        self.event.refresh_from_db()
        return make_review_token(
            actor=self.customer,
            event=self.event,
            submission_id=submission_id,
            **kwargs,
        )

    def submit_with(self, token, submission_id):
        return submit_event_bookings(
            actor=self.customer,
            event=self.event,
            submission_id=submission_id,
            review_token=token,
        )

    def test_tampered_token_rejected(self):
        submission_id = uuid.uuid4()
        token = self.make_token(submission_id)
        with self.assertRaises(ValidationError):
            self.submit_with(token[:-3] + "abc", submission_id)

    def test_expired_token_rejected(self):
        submission_id = uuid.uuid4()
        token = self.make_token(submission_id)
        with patch("apps.bookings.review_token.MAX_AGE_SECONDS", -1):
            with self.assertRaises(ValidationError):
                self.submit_with(token, submission_id)

    def test_token_for_other_submission_rejected(self):
        token = self.make_token(uuid.uuid4())
        with self.assertRaises(PriceChangedError):
            self.submit_with(token, uuid.uuid4())

    def test_price_change_after_review_rejected(self):
        submission_id = uuid.uuid4()
        token = self.make_token(submission_id)
        Service.objects.filter(pk=self.service.pk).update(
            base_price=Decimal("1200.00")
        )
        with self.assertRaises(PriceChangedError):
            self.submit_with(token, submission_id)
        self.assertEqual(Booking.objects.count(), 0)

    def test_budget_change_after_review_rejected(self):
        submission_id = uuid.uuid4()
        token = self.make_token(submission_id)
        Event.objects.filter(pk=self.event.pk).update(budget=Decimal("5000.00"))
        with self.assertRaises(PriceChangedError):
            self.submit_with(token, submission_id)

    def test_selection_change_after_review_rejected(self):
        submission_id = uuid.uuid4()
        token = self.make_token(submission_id)
        EventService.objects.filter(event=self.event).delete()
        with self.assertRaises(PriceChangedError):
            self.submit_with(token, submission_id)

    def test_over_budget_requires_explicit_acknowledgement(self):
        Event.objects.filter(pk=self.event.pk).update(budget=Decimal("500.00"))
        submission_id = uuid.uuid4()
        token = self.make_token(submission_id)
        with self.assertRaises(ValidationError):
            self.submit_with(token, submission_id)
        self.assertEqual(Booking.objects.count(), 0)

        acknowledged = self.make_token(submission_id, over_budget_acknowledged=True)
        bookings = self.submit_with(acknowledged, submission_id)
        self.assertEqual(len(bookings), 1)


class AtomicityTests(HardeningBase):
    def test_notification_failure_rolls_back_everything(self):
        with patch(
            "apps.bookings.services.notify_booking_created",
            side_effect=ValidationError("فشل الإشعار"),
        ):
            with self.assertRaises(ValidationError):
                self.submit()
        self.assertEqual(Booking.objects.count(), 0)

    def test_snapshot_does_not_change_after_service_edit(self):
        booking = self.submit()[0]
        Service.objects.filter(pk=self.service.pk).update(
            name="اسم جديد", base_price=Decimal("9999.00")
        )
        ProviderProfile.objects.filter(pk=self.provider.pk).update(
            business_name="اسم تجاري جديد"
        )
        booking.refresh_from_db()
        self.assertEqual(booking.service_name, "تصوير احترافي")
        self.assertEqual(booking.provider_name, "مزود الاختبار")
        self.assertEqual(booking.unit_price, Decimal("1000.00"))
        self.assertEqual(booking.total_price, Decimal("1000.00"))