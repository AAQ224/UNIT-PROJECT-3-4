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