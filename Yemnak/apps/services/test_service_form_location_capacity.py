from django.test import TestCase

from .models import Category, Service
from .provider_forms import ServiceForm
from .test_provider_services import make_provider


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


class ServiceFormLocationCapacityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        _, cls.profile = make_provider("sf_owner")

    def form(self, **extra):
        return ServiceForm(data(**extra), provider=self.profile)

    def test_valid_coordinates_and_capacity_saved(self):
        form = self.form(latitude="24.713552", longitude="46.675297", capacity="200")
        self.assertTrue(form.is_valid(), form.errors)
        service = form.save()
        service.refresh_from_db()
        self.assertEqual(str(service.latitude), "24.713552")
        self.assertEqual(str(service.longitude), "46.675297")
        self.assertEqual(service.capacity, 200)

    def test_all_optional(self):
        form = self.form()
        self.assertTrue(form.is_valid(), form.errors)
        service = form.save()
        self.assertIsNone(service.latitude)
        self.assertIsNone(service.capacity)

    def test_out_of_range_coordinates_rejected(self):
        for extra in (
            {"latitude": "91", "longitude": "46"},
            {"latitude": "24", "longitude": "181"},
            {"latitude": "-91", "longitude": "46"},
            {"latitude": "24", "longitude": "-181"},
        ):
            with self.subTest(extra=extra):
                self.assertFalse(self.form(**extra).is_valid())

    def test_one_coordinate_without_the_other_rejected(self):
        for extra in ({"latitude": "24.7"}, {"longitude": "46.6"}):
            with self.subTest(extra=extra):
                form = self.form(**extra)
                self.assertFalse(form.is_valid())

    def test_capacity_must_be_positive(self):
        for value in ("0", "-5"):
            with self.subTest(value=value):
                form = self.form(capacity=value)
                self.assertFalse(form.is_valid())
                self.assertIn("capacity", form.errors)

    def test_hall_requires_capacity_when_publishing(self):
        for slug in ("wedding-halls", "chalets"):
            with self.subTest(slug=slug):
                form = self.form(category=slug, status="published")
                self.assertFalse(form.is_valid())
                self.assertIn("capacity", form.errors)

    def test_hall_draft_does_not_require_capacity(self):
        form = self.form(category="wedding-halls", status="draft")
        self.assertTrue(form.is_valid(), form.errors)

    def test_capacity_conflicting_with_max_guests_rejected(self):
        category = Category.objects.get(slug="wedding-halls")
        names = [spec["name"] for spec in category.fields_schema]
        self.assertIn("max_guests", names)
        form = self.form(
            category="wedding-halls",
            capacity="300",
            **{"wedding-halls__max_guests": "200"},
        )
        self.assertFalse(form.is_valid())
        self.assertIn("capacity", form.errors)

    def test_capacity_defaults_to_max_guests(self):
        form = self.form(
            category="wedding-halls", **{"wedding-halls__max_guests": "200"}
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().capacity, 200)

    def test_matching_capacity_and_max_guests_accepted(self):
        form = self.form(
            category="wedding-halls",
            capacity="200",
            **{"wedding-halls__max_guests": "200"},
        )
        self.assertTrue(form.is_valid(), form.errors)
