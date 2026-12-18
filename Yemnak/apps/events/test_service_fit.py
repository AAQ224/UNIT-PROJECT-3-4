from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.providers.models import ProviderProfile
from apps.services.models import Category, Service

from .category_mapping import NEED_CATEGORY_SLUGS
from .models import NEEDS_BY_EVENT_TYPE, Event, EventNeed, EventService
from .needs import ensure_event_needs
from .selection_services import add_event_service


class ServiceFitTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = User.objects.create_user(
            username="fit_customer", password="Pass12345!", role="customer"
        )
        provider_user = User.objects.create_user(
            username="fit_provider",
            password="Pass12345!",
            role=User.Role.PROVIDER,
        )
        cls.provider = ProviderProfile.objects.create(
            user=provider_user,
            business_name="مزود التوافق",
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
        )
        ensure_event_needs(cls.event)
        EventNeed.objects.filter(event=cls.event).update(status="needed")

    def make_service(self, slug="photography", city="", name="خدمة"):
        return Service.objects.create(
            provider=self.provider,
            category=Category.objects.get(slug=slug),
            name=name,
            description="وصف",
            base_price=Decimal("1000.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            details={},
            status=Service.Status.PUBLISHED,
            capacity=100,
            city=city,
        )

    def add(self, service):
        return add_event_service(
            actor=self.customer, event=self.event, service=service
        )

    def set_need_status(self, category, status):
        EventNeed.objects.filter(
            event=self.event, category=category
        ).update(status=status)

    def test_matching_service_is_added(self):
        selection = self.add(self.make_service())
        self.assertEqual(selection.event, self.event)

    def test_service_without_city_is_added(self):
        selection = self.add(self.make_service(city=""))
        self.assertEqual(EventService.objects.count(), 1)
        self.assertIsNotNone(selection)

    def test_service_in_same_city_is_added(self):
        self.add(self.make_service(city="الرياض"))
        self.assertEqual(EventService.objects.count(), 1)

    def test_service_in_other_city_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.add(self.make_service(city="جدة"))
        self.assertEqual(EventService.objects.count(), 0)

    def test_pending_need_is_rejected(self):
        self.set_need_status("photography", "pending")
        with self.assertRaises(ValidationError):
            self.add(self.make_service())
        self.assertEqual(EventService.objects.count(), 0)

    def test_prepared_need_is_rejected(self):
        self.set_need_status("photography", "prepared")
        with self.assertRaises(ValidationError):
            self.add(self.make_service())

    def test_skipped_need_is_rejected(self):
        self.set_need_status("photography", "skipped")
        with self.assertRaises(ValidationError):
            self.add(self.make_service())

    def test_missing_need_is_rejected(self):
        EventNeed.objects.filter(
            event=self.event, category="photography"
        ).delete()
        with self.assertRaises(ValidationError):
            self.add(self.make_service())

    def test_venue_requires_platform_choice(self):
        hall = self.make_service(slug="wedding-halls", name="قاعة")
        for choice in ("private", "later"):
            Event.objects.filter(pk=self.event.pk).update(
                venue_choice=choice
            )
            with self.assertRaises(ValidationError):
                self.add(hall)
        self.assertEqual(EventService.objects.count(), 0)

    def test_venue_is_added_when_platform_choice(self):
        self.add(self.make_service(slug="wedding-halls", name="قاعة"))
        self.assertEqual(EventService.objects.count(), 1)

    def test_category_outside_event_type_is_rejected(self):
        allowed = NEEDS_BY_EVENT_TYPE["engagement"]
        other_code = next(
            (code for code in NEED_CATEGORY_SLUGS if code not in allowed),
            None,
        )
        if other_code is None:
            self.skipTest("كل الفئات ضمن احتياجات هذا النوع")
        slug = NEED_CATEGORY_SLUGS[other_code][0]
        with self.assertRaises(ValidationError):
            self.add(self.make_service(slug=slug))

    def test_manual_post_cannot_bypass_fit_rules(self):
        service = self.make_service(city="جدة")
        self.client.force_login(self.customer)
        response = self.client.post(
            reverse("events:journey_services", args=[self.event.pk]),
            {"action": "add", "service_id": service.pk},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(EventService.objects.count(), 0)