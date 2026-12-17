import uuid
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.bookings.review_token import make_review_token
from apps.bookings.services import submit_event_bookings
from apps.providers.models import ProviderProfile
from apps.services.models import Category, Service

from .models import Event, EventNeed, EventService
from .needs import ensure_event_needs
from .selection_services import (
    add_event_service,
    get_event_cost_summary,
    remove_event_service,
    update_event_service_quantity,
)

Unit = Service.PricingUnit


class SelectionServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = User.objects.create_user(
            username="sel_customer", password="Pass12345!", role="customer"
        )
        cls.other_customer = User.objects.create_user(
            username="sel_other", password="Pass12345!", role="customer"
        )
        cls.provider_user = User.objects.create_user(
            username="sel_provider", password="Pass12345!", role=User.Role.PROVIDER
        )
        cls.provider = ProviderProfile.objects.create(
            user=cls.provider_user,
            business_name="مزود الاختيار",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=ProviderProfile.Verification.APPROVED,
        )
        cls.event = Event.objects.create(
            owner=cls.customer,
            title="حفل خطوبة",
            event_type="engagement",
            date=timezone.localdate() + timedelta(days=30),
            city="الرياض",
            venue_choice="platform",
            location="حي النرجس",
            guests_count=50,
            budget=Decimal("1500.00"),
        )
        ensure_event_needs(cls.event)
        EventNeed.objects.filter(event=cls.event).update(status="needed")

    def make_service(
        self,
        name="تصوير",
        unit=Unit.PER_EVENT,
        price="1000.00",
        slug="photography",
        status=Service.Status.PUBLISHED,
        capacity=None,
    ):
        return Service.objects.create(
            provider=self.provider,
            category=Category.objects.get(slug=slug),
            name=name,
            description="وصف",
            base_price=Decimal(price),
            pricing_unit=unit,
            details={},
            status=status,
            capacity=capacity,
        )

    def add(self, service, quantity=None, actor=None, event=None):
        return add_event_service(
            actor=actor or self.customer,
            event=event or self.event,
            service=service,
            quantity=quantity,
        )

    def test_add_service_creates_selection(self):
        service = self.make_service()
        selection = self.add(service)
        self.assertEqual(selection.quantity, 1)
        self.assertEqual(self.event.selected_services.count(), 1)

    def test_duplicate_service_rejected(self):
        service = self.make_service()
        self.add(service)
        with self.assertRaises(ValidationError):
            self.add(service)

    def test_other_customer_gets_404(self):
        service = self.make_service()
        with self.assertRaises(Http404):
            self.add(service, actor=self.other_customer)

    def test_provider_cannot_add(self):
        service = self.make_service()
        with self.assertRaises(PermissionDenied):
            self.add(service, actor=self.provider_user)

    def test_draft_service_rejected(self):
        service = self.make_service(status=Service.Status.DRAFT)
        with self.assertRaises(ValidationError):
            self.add(service)

    def test_only_one_venue_allowed(self):
        hall_one = self.make_service(
            name="قاعة 1", slug="wedding-halls", capacity=100
        )
        hall_two = self.make_service(
            name="قاعة 2", slug="chalets", capacity=100
        )
        self.add(hall_one)
        with self.assertRaises(ValidationError):
            self.add(hall_two)

    def test_per_guest_quantity_uses_guests_count(self):
        service = self.make_service(
            name="ضيافة", unit=Unit.PER_GUEST, price="20.00", slug="hospitality"
        )
        selection = self.add(service)
        self.assertEqual(selection.quantity, 50)

    def test_per_hour_requires_valid_quantity(self):
        service = self.make_service(name="تصوير بالساعة", unit=Unit.PER_HOUR)
        with self.assertRaises(ValidationError):
            self.add(service)
        with self.assertRaises(ValidationError):
            self.add(service, quantity=30)
        selection = self.add(service, quantity=3)
        self.assertEqual(selection.quantity, 3)

    def test_update_quantity(self):
        service = self.make_service(name="تصوير بالساعة", unit=Unit.PER_HOUR)
        selection = self.add(service, quantity=3)
        updated = update_event_service_quantity(
            actor=self.customer, selection=selection, quantity=5
        )
        self.assertEqual(updated.quantity, 5)
        with self.assertRaises(ValidationError):
            update_event_service_quantity(
                actor=self.customer, selection=selection, quantity=30
            )

    def test_remove_deletes_selection_only(self):
        service = self.make_service()
        selection = self.add(service)
        remove_event_service(actor=self.customer, selection=selection)
        self.assertEqual(EventService.objects.count(), 0)
        self.assertTrue(Service.objects.filter(pk=service.pk).exists())

    def test_other_customer_cannot_remove(self):
        service = self.make_service()
        selection = self.add(service)
        with self.assertRaises(Http404):
            remove_event_service(actor=self.other_customer, selection=selection)

    def test_cannot_remove_with_active_booking(self):
        service = self.make_service()
        selection = self.add(service)
        self.event.venue_choice = "private"
        self.event.save()
        submission_id = uuid.uuid4()
        token = make_review_token(
            actor=self.customer, event=self.event, submission_id=submission_id
        )
        submit_event_bookings(
            actor=self.customer,
            event=self.event,
            submission_id=submission_id,
            review_token=token,
        )
        with self.assertRaises(ValidationError):
            remove_event_service(actor=self.customer, selection=selection)
        with self.assertRaises(ValidationError):
            update_event_service_quantity(
                actor=self.customer, selection=selection, quantity=1
            )

    def test_cost_summary_over_budget(self):
        self.add(self.make_service())
        self.add(
            self.make_service(
                name="ضيافة", unit=Unit.PER_GUEST, price="20.00", slug="hospitality"
            )
        )
        summary = get_event_cost_summary(actor=self.customer, event=self.event)
        self.assertEqual(summary.estimated_total, Decimal("2000.00"))
        self.assertEqual(summary.remaining_budget, Decimal("-500.00"))
        self.assertTrue(summary.is_over_budget)
        self.assertTrue(summary.requires_price_confirmation)

    def test_cost_summary_without_budget(self):
        self.event.budget = None
        self.event.save()
        self.add(self.make_service())
        summary = get_event_cost_summary(actor=self.customer, event=self.event)
        self.assertEqual(summary.estimated_total, Decimal("1000.00"))
        self.assertIsNone(summary.remaining_budget)
        self.assertFalse(summary.is_over_budget)

    def test_cost_summary_marks_unavailable_service(self):
        service = self.make_service()
        self.add(service)
        service.status = Service.Status.DRAFT
        service.save()
        summary = get_event_cost_summary(actor=self.customer, event=self.event)
        self.assertFalse(summary.items[0].is_eligible)
        self.assertEqual(summary.estimated_total, Decimal("0.00"))
        self.assertEqual(summary.unavailable_services, [service])