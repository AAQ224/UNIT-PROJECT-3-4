from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from apps.bookings.tests import BookingTestMixin


class LocationPickerTests(BookingTestMixin, TestCase):
    def setUp(self):
        self.client.force_login(self.provider_user)

    def check_page(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "data-location-picker")
        self.assertContains(response, 'data-lat-input="id_latitude"')
        self.assertContains(response, 'data-lng-input="id_longitude"')
        self.assertContains(response, "leaflet@1.9.4/dist/leaflet.js")
        self.assertContains(response, "providers/js/location_picker.js")
        # manual fallback fields are still on the page
        self.assertContains(response, 'id="id_latitude"')
        self.assertContains(response, 'id="id_longitude"')

    def test_profile_edit_has_picker(self):
        self.check_page(reverse("providers:profile_edit"))

    def test_service_create_has_picker(self):
        self.check_page(reverse("providers:service_create"))

    def test_service_edit_has_picker(self):
        self.check_page(reverse("providers:service_edit", args=[self.service.pk]))

    def test_static_script_is_found(self):
        self.assertIsNotNone(finders.find("providers/js/location_picker.js"))

    def test_tile_layer_sends_referrer(self):
        path = finders.find("providers/js/location_picker.js")
        with open(path, encoding="utf-8") as f:
            source = f.read()
        self.assertIn("referrerPolicy", source)
        self.assertIn("strict-origin-when-cross-origin", source)
