from decimal import Decimal

from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils.html import escape

from .maps import directions_url, location_context, search_url
from .models import Service
from .test_provider_services import add_service, make_provider

Published = Service.Status.PUBLISHED

DIRECTIONS = (
    "https://www.google.com/maps/dir/"
    "?api=1&destination=24.713600,46.675300&travelmode=driving"
)


class MapsHelpersTests(SimpleTestCase):
    def test_directions_url_matches_google_format(self):
        url = directions_url(Decimal("24.7136"), Decimal("46.6753"))
        self.assertEqual(url, DIRECTIONS)

    def test_directions_url_negative_coordinates(self):
        url = directions_url(Decimal("-33.8688"), Decimal("-70.5"))
        self.assertIn("destination=-33.868800,-70.500000", url)

    def test_search_url_encodes_text(self):
        url = search_url("Al Narjis & Riyadh")
        self.assertTrue(url.startswith("https://www.google.com/maps/search/?api=1&query="))
        self.assertNotIn(" ", url)
        self.assertNotIn("& R", url)

    def test_no_location_gives_none(self):
        class Empty:
            latitude = None
            longitude = None
            address = ""
            city = "Riyadh"
            category = type("Category", (), {"slug": "wedding-halls"})

        self.assertIsNone(location_context(Empty))


class ServiceLocationPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        _, cls.profile = make_provider("map_owner")

    def page(self, **extra):
        service = add_service(self.profile, "Hall", status=Published, **extra)
        return self.client.get(reverse("services:detail", args=[service.pk]))

    def test_point_shows_map_and_google_link(self):
        response = self.page(
            latitude=Decimal("24.7136"), longitude=Decimal("46.6753"),
            address="Narjis", city="Riyadh",
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "data-service-map")
        self.assertContains(response, 'data-lat="24.713600"')
        self.assertContains(response, 'data-lng="46.675300"')
        self.assertContains(response, escape(DIRECTIONS))
        self.assertContains(response, "leaflet@1.9.4/dist/leaflet.js")

    def test_address_only_shows_search_link_without_map(self):
        response = self.page(address="Narjis", city="Riyadh")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "data-service-map")
        self.assertContains(response, escape("https://www.google.com/maps/search/?api=1&query="))

    def test_no_location_hides_section(self):
        response = self.page()
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "google.com/maps")
        self.assertNotContains(response, "data-service-map")

    def test_tile_policy_referrer_in_script(self):
        from django.contrib.staticfiles import finders

        path = finders.find("services/js/location_view.js")
        self.assertIsNotNone(path)
        with open(path, encoding="utf-8") as f:
            source = f.read()
        self.assertIn("strict-origin-when-cross-origin", source)

    def test_non_venue_category_keeps_location_private(self):
        response = self.page(
            category="photography", details={},
            latitude=Decimal("24.7136"), longitude=Decimal("46.6753"),
            address="Home 1", city="Riyadh",
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "google.com/maps")
        self.assertNotContains(response, "data-service-map")
        self.assertNotContains(response, "Home 1")

    def test_chalet_shows_location(self):
        response = self.page(
            category="chalets",
            latitude=Decimal("24.7136"), longitude=Decimal("46.6753"),
            details={"max_guests": 20},
        )
        self.assertContains(response, "data-service-map")
