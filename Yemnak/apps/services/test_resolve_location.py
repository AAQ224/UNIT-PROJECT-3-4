from unittest import mock

from django.test import TestCase
from django.urls import reverse

from .maps_links import MapsLinkError
from .test_provider_services import make_provider

HOP = "apps.services.maps_links.next_hop"
FULL = "https://www.google.com/maps/@24.7136,46.6753,15z"


class ResolveLocationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user, cls.profile = make_provider("resolve_owner")
        cls.url = reverse("providers:service_resolve_location")

    def test_anonymous_is_redirected(self):
        response = self.client.post(self.url, {"link": FULL})
        self.assertEqual(response.status_code, 302)

    def test_get_is_not_allowed(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_full_link_returns_coordinates(self):
        self.client.force_login(self.user)
        response = self.client.post(self.url, {"link": FULL})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(), {"ok": True, "lat": "24.713600", "lng": "46.675300"}
        )

    def test_short_link_is_followed(self):
        self.client.force_login(self.user)
        with mock.patch(HOP, return_value=FULL):
            response = self.client.post(self.url, {"link": "https://maps.app.goo.gl/abc"})
        self.assertEqual(response.json()["lat"], "24.713600")

    def test_bad_link_gives_error_json(self):
        self.client.force_login(self.user)
        for link in ("", "https://evil.example/@24.7,46.6", "not a link"):
            with self.subTest(link=link):
                response = self.client.post(self.url, {"link": link})
                self.assertEqual(response.status_code, 400)
                self.assertFalse(response.json()["ok"])
                self.assertTrue(response.json()["error"])

    def test_unreadable_google_link_gives_error_json(self):
        self.client.force_login(self.user)
        with mock.patch(HOP, side_effect=MapsLinkError("cannot")):
            response = self.client.post(
                self.url, {"link": "https://www.google.com/maps/place/NoCoords"}
            )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"ok": False, "error": "cannot"})

    def test_service_form_page_exposes_the_endpoint(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("providers:service_create"))
        self.assertContains(response, f'data-resolve-url="{self.url}"')
        self.assertContains(response, 'data-link-input="id_maps_link"')
