from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.bookings.tests import BookingTestMixin
from apps.main.home_services import (
    HOME_CITIES,
    get_featured_services,
    get_nearby_venues,
)
from apps.providers.forms import CITIES
from apps.services.models import Category, Service


class HomeServicesTestBase(BookingTestMixin, TestCase):
    def make_service(self, slug, name, city="", status=None):
        return Service.objects.create(
            provider=self.provider,
            category=Category.objects.get(slug=slug),
            name=name,
            description="وصف الخدمة",
            base_price=Decimal("5000.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            details={},
            city=city,
            status=status or Service.Status.PUBLISHED,
        )


class HomeServicesTests(HomeServicesTestBase):
    def test_home_cities_are_official_cities(self):
        for city in HOME_CITIES:
            self.assertIn(city, CITIES)

    def test_featured_includes_published_service(self):
        self.assertIn(self.service, get_featured_services())

    def test_featured_excludes_draft_service(self):
        draft = self.make_service(
            "photography", "خدمة مسودة", status=Service.Status.DRAFT
        )

        self.assertNotIn(draft, get_featured_services())

    def test_featured_respects_limit(self):
        for i in range(8):
            self.make_service("photography", f"خدمة {i}")

        self.assertEqual(len(get_featured_services(limit=6)), 6)

    def test_nearby_venues_only_venue_categories(self):
        venue = self.make_service("wedding-halls", "قاعة الرياض الكبرى", "الرياض")
        other = self.make_service("photography", "تصوير الرياض", "الرياض")

        result = get_nearby_venues("الرياض")

        self.assertIn(venue, result)
        self.assertNotIn(other, result)

    def test_nearby_venues_filters_by_city(self):
        riyadh = self.make_service("wedding-halls", "قاعة الرياض الكبرى", "الرياض")
        jeddah = self.make_service("wedding-halls", "قاعة جدة الفاخرة", "جدة")

        result = get_nearby_venues("جدة")

        self.assertIn(jeddah, result)
        self.assertNotIn(riyadh, result)

    def test_unknown_city_is_ignored(self):
        riyadh = self.make_service("wedding-halls", "قاعة الرياض الكبرى", "الرياض")
        jeddah = self.make_service("wedding-halls", "قاعة جدة الفاخرة", "جدة")

        result = get_nearby_venues("Nowhere")

        self.assertIn(riyadh, result)
        self.assertIn(jeddah, result)


class HomePageTests(HomeServicesTestBase):
    def setUp(self):
        self.make_service("wedding-halls", "قاعة الرياض الكبرى", "الرياض")
        self.make_service("wedding-halls", "قاعة جدة الفاخرة", "جدة")

    def test_home_shows_featured_service(self):
        response = self.client.get(reverse("main:index"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "تصوير احترافي")

    def test_home_shows_all_venues_without_city(self):
        response = self.client.get(reverse("main:index"))

        self.assertContains(response, "قاعة الرياض الكبرى")
        self.assertContains(response, "قاعة جدة الفاخرة")

    def test_home_filters_venues_by_city(self):
        response = self.client.get(reverse("main:index"), {"city": "جدة"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["selected_city"], "جدة")
        venue_names = [v.name for v in response.context["nearby_venues"]]
        self.assertEqual(venue_names, ["قاعة جدة الفاخرة"])

    def test_home_ignores_invalid_city(self):
        response = self.client.get(reverse("main:index"), {"city": "xyz"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["selected_city"], "")