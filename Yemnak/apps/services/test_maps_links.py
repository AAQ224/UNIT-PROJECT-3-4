from decimal import Decimal
from unittest import mock

from django.test import SimpleTestCase, TestCase

from .maps_links import (
    MAX_REDIRECTS,
    MapsLinkError,
    coordinates_from_link,
    extract_coordinates,
    is_allowed_link,
)
from .provider_forms import ServiceForm
from .test_provider_services import make_provider

HOP = "apps.services.maps_links.next_hop"
POINT = (Decimal("24.713600"), Decimal("46.675300"))


class ExtractTests(SimpleTestCase):
    def test_place_coordinates_win_over_viewport(self):
        url = (
            "https://www.google.com/maps/place/Hall/@24.7000,46.6000,17z/"
            "data=!3m1!4b1!4m6!3d24.713552!4d46.675297"
        )
        self.assertEqual(
            extract_coordinates(url), (Decimal("24.713552"), Decimal("46.675297"))
        )

    def test_common_formats(self):
        for url in (
            "https://www.google.com/maps/@24.7136,46.6753,15z",
            "https://maps.google.com/?q=24.7136,46.6753",
            "https://www.google.com/maps?q=24.7136%2C46.6753",
            "https://www.google.com/maps/dir/?api=1&destination=24.7136,46.6753",
            "https://www.google.com/maps/search/?api=1&query=24.7136,46.6753",
        ):
            with self.subTest(url=url):
                self.assertEqual(extract_coordinates(url), POINT)

    def test_out_of_range_and_missing_give_none(self):
        self.assertIsNone(extract_coordinates("https://www.google.com/maps/@95.0,46.0,15z"))
        self.assertIsNone(extract_coordinates("https://www.google.com/maps/@24.7,190.0,15z"))
        self.assertIsNone(extract_coordinates("https://www.google.com/maps/place/NoCoords"))


class HostTests(SimpleTestCase):
    def test_only_google_hosts_allowed(self):
        for url in (
            "https://www.google.com/maps",
            "https://maps.google.com/",
            "https://www.google.com.sa/maps",
            "https://maps.app.goo.gl/abc",
        ):
            with self.subTest(url=url):
                self.assertTrue(is_allowed_link(url))
        for url in (
            "https://evil.example/@24.7,46.6",
            "https://google.com.evil.example/@24.7,46.6",
            "https://notgoogle.com/",
            "ftp://www.google.com/",
            "javascript:alert(1)",
        ):
            with self.subTest(url=url):
                self.assertFalse(is_allowed_link(url))


class CoordinatesFromLinkTests(SimpleTestCase):
    def test_full_link_needs_no_network(self):
        with mock.patch(HOP) as hop:
            self.assertEqual(
                coordinates_from_link("https://www.google.com/maps/@24.7136,46.6753,15z"),
                POINT,
            )
        hop.assert_not_called()

    def test_short_link_is_followed(self):
        full = "https://www.google.com/maps/place/Hall/@24.7136,46.6753,17z"
        with mock.patch(HOP, return_value=full) as hop:
            self.assertEqual(coordinates_from_link("https://maps.app.goo.gl/abc"), POINT)
        hop.assert_called_once()

    def test_redirect_to_foreign_host_is_refused(self):
        with mock.patch(HOP, return_value="https://evil.example/@24.7136,46.6753"):
            with self.assertRaises(MapsLinkError):
                coordinates_from_link("https://maps.app.goo.gl/abc")

    def test_redirect_loop_stops(self):
        with mock.patch(HOP, return_value="https://maps.app.goo.gl/loop") as hop:
            with self.assertRaises(MapsLinkError):
                coordinates_from_link("https://maps.app.goo.gl/loop")
        self.assertLessEqual(hop.call_count, MAX_REDIRECTS + 1)

    def test_network_failure_gives_clean_error(self):
        with mock.patch(HOP, side_effect=MapsLinkError("x")):
            with self.assertRaises(MapsLinkError):
                coordinates_from_link("https://maps.app.goo.gl/abc")

    def test_non_google_link_is_refused(self):
        with self.assertRaises(MapsLinkError):
            coordinates_from_link("https://evil.example/maps/@24.7,46.6")


def data(**extra):
    base = {
        "name": "Test service",
        "category": "photography",
        "description": "desc",
        "base_price": "100",
        "pricing_unit": "per_event",
        "status": "draft",
    }
    base.update(extra)
    return base


class ServiceFormLinkTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        _, cls.profile = make_provider("link_owner")

    def form(self, **extra):
        return ServiceForm(data(**extra), provider=self.profile)

    def test_link_fills_coordinates(self):
        form = self.form(maps_link="https://www.google.com/maps/@24.7136,46.6753,15z")
        self.assertTrue(form.is_valid(), form.errors)
        service = form.save()
        service.refresh_from_db()
        self.assertEqual(str(service.latitude), "24.713600")
        self.assertEqual(str(service.longitude), "46.675300")

    def test_link_wins_over_typed_coordinates(self):
        form = self.form(
            maps_link="https://www.google.com/maps/@24.7136,46.6753,15z",
            latitude="10.5", longitude="20.5",
        )
        self.assertTrue(form.is_valid(), form.errors)
        service = form.save()
        self.assertEqual(str(service.latitude), "24.713600")

    def test_unreadable_link_is_a_field_error(self):
        with mock.patch(HOP, side_effect=MapsLinkError("cannot")):
            form = self.form(maps_link="https://www.google.com/maps/place/NoCoords")
            self.assertFalse(form.is_valid())
        self.assertIn("maps_link", form.errors)

    def test_non_google_link_is_a_field_error(self):
        form = self.form(maps_link="https://evil.example/@24.7136,46.6753")
        self.assertFalse(form.is_valid())
        self.assertIn("maps_link", form.errors)

    def test_empty_link_changes_nothing(self):
        form = self.form(latitude="24.713552", longitude="46.675297")
        self.assertTrue(form.is_valid(), form.errors)
        service = form.save()
        self.assertEqual(str(service.latitude), "24.713552")
