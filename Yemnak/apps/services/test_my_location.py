from decimal import Decimal

from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from .models import Service
from .test_provider_services import add_service, make_provider

Published = Service.Status.PUBLISHED
POINT = {"latitude": Decimal("24.7136"), "longitude": Decimal("46.6753")}


class MyLocationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        _, cls.profile = make_provider("loc_owner")

    def page(self, **extra):
        service = add_service(self.profile, "Hall", status=Published, **extra)
        return self.client.get(reverse("services:detail", args=[service.pk]))

    def test_button_shown_when_hall_has_point(self):
        response = self.page(**POINT)
        self.assertContains(response, "data-my-location")
        self.assertContains(response, "data-distance")

    def test_button_hidden_without_point(self):
        response = self.page(address="Narjis", city="Riyadh")
        self.assertNotContains(response, "data-my-location")

    def test_button_hidden_for_non_venue(self):
        response = self.page(category="photography", details={}, **POINT)
        self.assertNotContains(response, "data-my-location")

    def test_page_never_embeds_user_location(self):
        response = self.page(**POINT)
        self.assertNotContains(response, "navigator.geolocation")

    def test_script_uses_geolocation_only_in_browser(self):
        path = finders.find("services/js/location_view.js")
        with open(path, encoding="utf-8") as f:
            source = f.read()
        self.assertIn("navigator.geolocation.getCurrentPosition", source)
        self.assertIn("haversine", source)
        for forbidden in ("fetch(", "XMLHttpRequest", "sendBeacon", "localStorage"):
            self.assertNotIn(forbidden, source)
