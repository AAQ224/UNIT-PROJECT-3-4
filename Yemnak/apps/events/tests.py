from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from decimal import Decimal

from django.db import IntegrityError, transaction

from apps.providers.models import ProviderProfile
from apps.services.models import Category, Service

from .category_mapping import (
    NEED_CATEGORY_SLUGS,
    get_categories_for_need,
    get_category_slugs_for_need,
    is_venue_category,
)
from .models import Event, EventNeed, EventService


class JourneyNeedsTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(
            username="customer_a",
            password="Pass12345!",
            role="customer",
        )
        self.client.login(username="customer_a", password="Pass12345!")
        self.event = Event.objects.create(
            owner=self.user,
            title="زواج",
            event_type="wedding",
            date=timezone.localdate() + timedelta(days=10),
            city="الرياض",
            guests_count=50,
        )
        self.url = reverse("events:journey_needs", args=[self.event.pk])

    def test_get_does_not_create_needs(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(EventNeed.objects.count(), 0)

    def test_post_creates_needs_without_duplicates(self):
        self.client.post(self.url)
        self.client.post(self.url)
        self.assertEqual(EventNeed.objects.filter(event=self.event).count(), 8)


class CategoryMappingTests(TestCase):
    def test_venue_combines_two_categories(self):
        self.assertEqual(
            get_category_slugs_for_need("venue"),
            ("wedding-halls", "chalets"),
        )

    def test_all_need_codes_are_mapped(self):
        need_codes = {code for code, label in EventNeed.CATEGORIES}
        self.assertEqual(set(NEED_CATEGORY_SLUGS), need_codes)

    def test_every_value_is_a_tuple(self):
        for slugs in NEED_CATEGORY_SLUGS.values():
            self.assertIsInstance(slugs, tuple)

    def test_every_mapped_slug_exists(self):
        all_slugs = [slug for slugs in NEED_CATEGORY_SLUGS.values() for slug in slugs]
        self.assertEqual(Category.objects.filter(slug__in=all_slugs).count(), len(all_slugs))

    def test_unknown_need_returns_empty(self):
        self.assertEqual(get_category_slugs_for_need("xyz"), ())
        self.assertEqual(get_categories_for_need("xyz").count(), 0)

    def test_inactive_category_is_hidden(self):
        Category.objects.filter(slug="photography").update(is_active=False)
        self.assertEqual(get_categories_for_need("photography").count(), 0)

    def test_is_venue_category(self):
        self.assertTrue(is_venue_category(Category.objects.get(slug="chalets")))
        self.assertFalse(is_venue_category(Category.objects.get(slug="catering")))



class EventServiceModelTests(TestCase):
    def setUp(self):
        User = get_user_model()
        customer = User.objects.create_user(
            username="es_customer",
            password="Pass12345!",
            role="customer",
        )
        provider_user = User.objects.create_user(
            username="es_provider",
            password="Pass12345!",
            role=User.Role.PROVIDER,
        )
        provider = ProviderProfile.objects.create(
            user=provider_user,
            business_name="نشاط تجريبي",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=ProviderProfile.Verification.APPROVED,
        )
        self.service = Service.objects.create(
            provider=provider,
            category=Category.objects.get(slug="photography"),
            name="تصوير تجريبي",
            description="وصف",
            base_price=Decimal("1000"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            details={},
        )
        self.event = Event.objects.create(
            owner=customer,
            title="تخرج",
            event_type="graduation",
            date=timezone.localdate() + timedelta(days=10),
            city="الرياض",
            guests_count=30,
        )

    def test_selection_is_saved_with_default_quantity(self):
        selection = EventService.objects.create(event=self.event, service=self.service)
        self.assertEqual(selection.quantity, 1)
        self.assertEqual(self.event.selected_services.count(), 1)

    def test_duplicate_selection_rejected(self):
        EventService.objects.create(event=self.event, service=self.service)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                EventService.objects.create(event=self.event, service=self.service)

    def test_quantity_must_be_at_least_one(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                EventService.objects.create(
                    event=self.event, service=self.service, quantity=0
                )

    def test_same_service_allowed_in_another_event(self):
        other = Event.objects.create(
            owner=self.event.owner,
            title="مناسبة ثانية",
            event_type="family",
            date=timezone.localdate() + timedelta(days=20),
            city="جدة",
            guests_count=20,
        )
        EventService.objects.create(event=self.event, service=self.service)
        EventService.objects.create(event=other, service=self.service)
        self.assertEqual(EventService.objects.count(), 2)

    def test_deleting_selection_keeps_the_service(self):
        selection = EventService.objects.create(event=self.event, service=self.service)
        selection.delete()
        self.assertTrue(Service.objects.filter(pk=self.service.pk).exists())

    def test_selection_deleted_with_event(self):
        EventService.objects.create(event=self.event, service=self.service)
        self.event.delete()
        self.assertEqual(EventService.objects.count(), 0)