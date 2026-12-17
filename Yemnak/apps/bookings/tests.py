import uuid
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.events.models import Event, EventService
from apps.providers.models import ProviderProfile
from apps.services.models import Category, Service

from .models import Booking
from .review_token import make_review_token
from .services import submit_event_bookings


class BookingTestMixin:
    @classmethod
    def setUpTestData(cls):
        cls.customer = User.objects.create_user(
            username="customer_a", password="Pass12345!", role="customer"
        )
        cls.other_customer = User.objects.create_user(
            username="customer_b", password="Pass12345!", role="customer"
        )
        cls.provider_user = User.objects.create_user(
            username="provider_a", password="Pass12345!", role=User.Role.PROVIDER
        )
        cls.provider = ProviderProfile.objects.create(
            user=cls.provider_user,
            business_name="مزود الاختبار",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=ProviderProfile.Verification.APPROVED,
        )
        cls.service = Service.objects.create(
            provider=cls.provider,
            category=Category.objects.get(slug="photography"),
            name="تصوير احترافي",
            description="وصف الخدمة",
            base_price=Decimal("1000.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            details={},
            status=Service.Status.PUBLISHED,
        )
        cls.event = Event.objects.create(
            owner=cls.customer,
            title="حفل تخرج",
            event_type="graduation",
            date=timezone.localdate() + timedelta(days=30),
            city="الرياض",
            venue_choice="private",
            location="حي النرجس",
            guests_count=50,
        )
        EventService.objects.create(event=cls.event, service=cls.service, quantity=1)

    def submit(self, submission_id=None, actor=None, event=None):
        submission_id = submission_id or uuid.uuid4()
        actor = actor or self.customer
        event = event or self.event
        token = make_review_token(
            actor=actor, event=event, submission_id=submission_id
        )
        return submit_event_bookings(
            actor=actor,
            event=event,
            submission_id=submission_id,
            review_token=token,
        )


class SubmitBookingTests(BookingTestMixin, TestCase):
    def test_submit_creates_pending_booking_with_snapshot(self):
        bookings = self.submit()
        self.assertEqual(len(bookings), 1)
        booking = bookings[0]
        self.assertEqual(booking.status, Booking.Status.PENDING)
        self.assertEqual(booking.unit_price, Decimal("1000.00"))
        self.assertEqual(booking.total_price, Decimal("1000.00"))
        self.assertEqual(booking.quantity, 1)
        self.assertEqual(booking.event_date, self.event.date)
        self.assertEqual(booking.service_name, "تصوير احترافي")
        self.assertEqual(booking.provider_name, "مزود الاختبار")
        self.assertEqual(booking.venue_location, "حي النرجس")

    def test_same_submission_id_does_not_duplicate(self):
        submission_id = uuid.uuid4()
        first = self.submit(submission_id=submission_id)
        second = self.submit(submission_id=submission_id)
        self.assertEqual(Booking.objects.count(), 1)
        self.assertEqual(first[0].pk, second[0].pk)

    def test_other_customer_gets_404(self):
        with self.assertRaises(Http404):
            self.submit(actor=self.other_customer)

    def test_provider_cannot_submit(self):
        with self.assertRaises(PermissionDenied):
            self.submit(actor=self.provider_user)






from .exceptions import BookingConflictError, InvalidBookingTransition
from .services import confirm_booking


class ConfirmBookingTests(BookingTestMixin, TestCase):
    def make_competing_event(self):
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

    def test_provider_confirms_pending_booking(self):
        booking = self.submit()[0]
        confirmed = confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        self.assertEqual(confirmed.status, Booking.Status.CONFIRMED)
        self.assertIsNotNone(confirmed.confirmed_at)

    def test_confirm_rejects_competing_pending_bookings(self):
        first = self.submit()[0]
        event2 = self.make_competing_event()
        second = self.submit(actor=self.other_customer, event=event2)[0]
        confirm_booking(actor=self.provider_user, booking_id=first.pk)
        second.refresh_from_db()
        self.assertEqual(second.status, Booking.Status.REJECTED)
        self.assertNotEqual(second.rejection_reason, "")
        self.assertIsNotNone(second.rejected_at)

    def test_other_provider_gets_404(self):
        booking = self.submit()[0]
        other_user = User.objects.create_user(
            username="provider_b", password="Pass12345!", role=User.Role.PROVIDER
        )
        ProviderProfile.objects.create(
            user=other_user,
            business_name="مزود ثاني",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=ProviderProfile.Verification.APPROVED,
        )
        with self.assertRaises(Http404):
            confirm_booking(actor=other_user, booking_id=booking.pk)

    def test_customer_cannot_confirm(self):
        booking = self.submit()[0]
        with self.assertRaises(PermissionDenied):
            confirm_booking(actor=self.customer, booking_id=booking.pk)

    def test_confirm_twice_is_invalid(self):
        booking = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        with self.assertRaises(InvalidBookingTransition):
            confirm_booking(actor=self.provider_user, booking_id=booking.pk)

    def test_cannot_submit_on_confirmed_day(self):
        booking = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        event2 = self.make_competing_event()
        with self.assertRaises(BookingConflictError):
            self.submit(actor=self.other_customer, event=event2)





from django.core.exceptions import ValidationError

from .services import cancel_booking, complete_booking, reject_booking


class TransitionTests(BookingTestMixin, TestCase):
    def make_confirmed(self):
        booking = self.submit()[0]
        return confirm_booking(actor=self.provider_user, booking_id=booking.pk)

    def move_to_today(self, booking):
        Booking.objects.filter(pk=booking.pk).update(
            event_date=timezone.localdate()
        )

    def test_provider_rejects_with_reason(self):
        booking = self.submit()[0]
        rejected = reject_booking(
            actor=self.provider_user, booking_id=booking.pk, reason="غير متفرغ"
        )
        self.assertEqual(rejected.status, Booking.Status.REJECTED)
        self.assertEqual(rejected.rejection_reason, "غير متفرغ")
        self.assertIsNotNone(rejected.rejected_at)

    def test_reject_requires_reason(self):
        booking = self.submit()[0]
        with self.assertRaises(ValidationError):
            reject_booking(actor=self.provider_user, booking_id=booking.pk, reason="  ")

    def test_cannot_reject_confirmed_booking(self):
        booking = self.make_confirmed()
        with self.assertRaises(InvalidBookingTransition):
            reject_booking(
                actor=self.provider_user, booking_id=booking.pk, reason="سبب"
            )

    def test_customer_cancels_pending(self):
        booking = self.submit()[0]
        cancelled = cancel_booking(
            actor=self.customer, booking_id=booking.pk, reason="تغيرت الخطة"
        )
        self.assertEqual(cancelled.status, Booking.Status.CANCELLED)
        self.assertEqual(cancelled.cancelled_by, self.customer)
        self.assertIsNotNone(cancelled.cancelled_at)

    def test_cancel_requires_reason(self):
        booking = self.submit()[0]
        with self.assertRaises(ValidationError):
            cancel_booking(actor=self.customer, booking_id=booking.pk, reason="")

    def test_other_customer_cannot_cancel(self):
        booking = self.submit()[0]
        with self.assertRaises(Http404):
            cancel_booking(
                actor=self.other_customer, booking_id=booking.pk, reason="سبب"
            )

    def test_provider_cannot_cancel(self):
        booking = self.submit()[0]
        with self.assertRaises(PermissionDenied):
            cancel_booking(
                actor=self.provider_user, booking_id=booking.pk, reason="سبب"
            )

    def test_customer_cancels_confirmed_before_event_day(self):
        booking = self.make_confirmed()
        cancelled = cancel_booking(
            actor=self.customer, booking_id=booking.pk, reason="سبب"
        )
        self.assertEqual(cancelled.status, Booking.Status.CANCELLED)

    def test_customer_cannot_cancel_confirmed_on_event_day(self):
        booking = self.make_confirmed()
        self.move_to_today(booking)
        with self.assertRaises(ValidationError):
            cancel_booking(actor=self.customer, booking_id=booking.pk, reason="سبب")

    def test_admin_can_cancel_confirmed_on_event_day(self):
        admin = User.objects.create_user(
            username="admin_a",
            password="Pass12345!",
            is_staff=True,
            is_superuser=True,
        )
        booking = self.make_confirmed()
        self.move_to_today(booking)
        cancelled = cancel_booking(actor=admin, booking_id=booking.pk, reason="سبب")
        self.assertEqual(cancelled.status, Booking.Status.CANCELLED)

    def test_cancelled_booking_is_final(self):
        booking = self.submit()[0]
        cancel_booking(actor=self.customer, booking_id=booking.pk, reason="سبب")
        with self.assertRaises(InvalidBookingTransition):
            cancel_booking(actor=self.customer, booking_id=booking.pk, reason="سبب")

    def test_cannot_complete_before_event_day(self):
        booking = self.make_confirmed()
        with self.assertRaises(ValidationError):
            complete_booking(actor=self.provider_user, booking_id=booking.pk)

    def test_provider_completes_on_event_day(self):
        booking = self.make_confirmed()
        self.move_to_today(booking)
        completed = complete_booking(actor=self.provider_user, booking_id=booking.pk)
        self.assertEqual(completed.status, Booking.Status.COMPLETED)
        self.assertIsNotNone(completed.completed_at)





from .selectors import (
    get_admin_bookings,
    get_booking_for_actor,
    get_competing_pending_bookings,
    get_customer_bookings,
    get_provider_bookings,
    has_active_event_booking,
    has_booking_conflict,
)


class SelectorTests(BookingTestMixin, TestCase):
    def test_customer_sees_only_own_bookings(self):
        booking = self.submit()[0]
        self.assertIn(booking, get_customer_bookings(self.customer))
        self.assertEqual(get_customer_bookings(self.other_customer).count(), 0)

    def test_provider_sees_only_own_service_bookings(self):
        booking = self.submit()[0]
        self.assertIn(booking, get_provider_bookings(self.provider_user))
        self.assertEqual(get_provider_bookings(self.customer).count(), 0)

    def test_admin_bookings_only_for_admin(self):
        admin = User.objects.create_user(
            username="admin_s",
            password="Pass12345!",
            is_staff=True,
            is_superuser=True,
        )
        booking = self.submit()[0]
        self.assertIn(booking, get_admin_bookings(admin))
        self.assertEqual(get_admin_bookings(self.customer).count(), 0)

    def test_get_booking_for_actor_hides_strangers(self):
        booking = self.submit()[0]
        found = get_booking_for_actor(actor=self.customer, booking_id=booking.pk)
        self.assertEqual(found.pk, booking.pk)
        with self.assertRaises(Http404):
            get_booking_for_actor(actor=self.other_customer, booking_id=booking.pk)

    def test_conflict_only_for_confirmed_or_completed(self):
        booking = self.submit()[0]
        self.assertFalse(
            has_booking_conflict(service=self.service, date=self.event.date)
        )
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        self.assertTrue(
            has_booking_conflict(service=self.service, date=self.event.date)
        )
        self.assertFalse(
            has_booking_conflict(
                service=self.service,
                date=self.event.date,
                exclude_booking_id=booking.pk,
            )
        )

    def test_competing_pending_bookings(self):
        first = self.submit()[0]
        event2 = Event.objects.create(
            owner=self.other_customer,
            title="مناسبة ثانية",
            event_type="graduation",
            date=self.event.date,
            city="الرياض",
            venue_choice="private",
            location="حي الملقا",
            guests_count=30,
        )
        EventService.objects.create(event=event2, service=self.service, quantity=1)
        second = self.submit(actor=self.other_customer, event=event2)[0]
        competing = get_competing_pending_bookings(
            service=self.service,
            date=self.event.date,
            exclude_booking_id=first.pk,
        )
        self.assertEqual(list(competing), [second])

    def test_active_event_booking_ends_after_cancel(self):
        booking = self.submit()[0]
        self.assertTrue(
            has_active_event_booking(event=self.event, service=self.service)
        )
        cancel_booking(actor=self.customer, booking_id=booking.pk, reason="سبب")
        self.assertFalse(
            has_active_event_booking(event=self.event, service=self.service)
        )