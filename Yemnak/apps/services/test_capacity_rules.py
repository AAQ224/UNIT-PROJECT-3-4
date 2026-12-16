from types import SimpleNamespace

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase

from .models import Category, Service
from .pricing import (
    MAX_CAPACITY,
    get_effective_capacity,
    resolve_capacity,
)
from .provider_forms import ServiceForm
from .test_provider_services import make_provider


class ResolveCapacityTests(SimpleTestCase):
    def test_none_when_nothing_given(self):
        self.assertIsNone(resolve_capacity(capacity=None, max_guests=None))

    def test_capacity_alone(self):
        self.assertEqual(resolve_capacity(capacity=150, max_guests=None), 150)

    def test_falls_back_to_max_guests(self):
        self.assertEqual(resolve_capacity(capacity=None, max_guests=200), 200)

    def test_equal_values_accepted(self):
        self.assertEqual(resolve_capacity(capacity=200, max_guests=200), 200)

    def test_conflict_rejected(self):
        with self.assertRaises(ValidationError) as ctx:
            resolve_capacity(capacity=300, max_guests=200)
        self.assertIn("capacity", ctx.exception.message_dict)

    def test_invalid_max_guests_rejected(self):
        for bad in (0, -5, True, False, "abc", "200", 1.5, MAX_CAPACITY + 1):
            with self.subTest(bad=bad):
                with self.assertRaises(ValidationError) as ctx:
                    resolve_capacity(capacity=None, max_guests=bad)
                self.assertIn("max_guests", ctx.exception.message_dict)

    def test_invalid_capacity_rejected(self):
        for bad in (0, -1, True, "x", 2.5, MAX_CAPACITY + 1):
            with self.subTest(bad=bad):
                with self.assertRaises(ValidationError) as ctx:
                    resolve_capacity(capacity=bad, max_guests=None)
                self.assertIn("capacity", ctx.exception.message_dict)

    def test_upper_bound_accepted(self):
        self.assertEqual(
            resolve_capacity(capacity=MAX_CAPACITY, max_guests=None), MAX_CAPACITY
        )

    def test_required(self):
        with self.assertRaises(ValidationError) as ctx:
            resolve_capacity(capacity=None, max_guests=None, required=True)
        self.assertIn("capacity", ctx.exception.message_dict)
        self.assertEqual(
            resolve_capacity(capacity=None, max_guests=50, required=True), 50
        )


class EffectiveCapacityTests(SimpleTestCase):
    def service(self, capacity=None, details=None):
        return SimpleNamespace(capacity=capacity, details=details or {})

    def test_capacity_wins(self):
        self.assertEqual(
            get_effective_capacity(service=self.service(100, {"max_guests": 200})), 100
        )

    def test_invalid_max_guests_ignored(self):
        for bad in (0, -1, True, "200", 1.5, None):
            with self.subTest(bad=bad):
                service = self.service(None, {"max_guests": bad})
                self.assertIsNone(get_effective_capacity(service=service))

    def test_valid_max_guests_used(self):
        self.assertEqual(
            get_effective_capacity(service=self.service(None, {"max_guests": 80})), 80
        )


class ServiceModelCapacityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        _, cls.profile = make_provider("cap_owner")
        cls.hall = Category.objects.get(slug="wedding-halls")

    def build(self, **extra):
        data = dict(
            provider=self.profile,
            category=self.hall,
            name="Hall A",
            description="d",
            base_price=100,
            pricing_unit="per_event",
            status="draft",
        )
        data.update(extra)
        return Service(**data)

    def test_conflicting_capacity_rejected_in_clean(self):
        service = self.build(capacity=300, details={"max_guests": 200})
        with self.assertRaises(ValidationError) as ctx:
            service.clean()
        self.assertIn("capacity", ctx.exception.message_dict)

    def test_invalid_max_guests_rejected_in_clean(self):
        service = self.build(details={"max_guests": 0})
        with self.assertRaises(ValidationError) as ctx:
            service.clean()
        self.assertIn("details", ctx.exception.message_dict)

    def test_matching_values_pass_clean(self):
        self.build(capacity=200, details={"max_guests": 200}).clean()


class EditKeepsLocationAndCapacityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        _, cls.profile = make_provider("edit_owner")

    def data(self, **extra):
        base = {
            "name": "Photo A",
            "category": "photography",
            "description": "desc",
            "base_price": "100",
            "pricing_unit": "per_event",
            "status": "draft",
            "latitude": "24.713552",
            "longitude": "46.675297",
            "capacity": "150",
        }
        base.update(extra)
        return base

    def test_edit_keeps_coordinates_and_capacity(self):
        form = ServiceForm(self.data(), provider=self.profile)
        self.assertTrue(form.is_valid(), form.errors)
        service = form.save()

        edit = ServiceForm(
            self.data(name="Photo B"), provider=self.profile, instance=service
        )
        self.assertTrue(edit.is_valid(), edit.errors)
        edit.save()
        service.refresh_from_db()
        self.assertEqual(service.name, "Photo B")
        self.assertEqual(str(service.latitude), "24.713552")
        self.assertEqual(str(service.longitude), "46.675297")
        self.assertEqual(service.capacity, 150)

    def test_initial_values_loaded_on_edit(self):
        form = ServiceForm(self.data(), provider=self.profile)
        self.assertTrue(form.is_valid(), form.errors)
        service = form.save()
        unbound = ServiceForm(provider=self.profile, instance=service)
        self.assertEqual(str(unbound.initial["latitude"]), "24.713552")
        self.assertEqual(str(unbound.initial["longitude"]), "46.675297")
        self.assertEqual(unbound.initial["capacity"], 150)

    def test_capacity_above_limit_rejected(self):
        form = ServiceForm(
            self.data(capacity=str(MAX_CAPACITY + 1)), provider=self.profile
        )
        self.assertFalse(form.is_valid())
        self.assertIn("capacity", form.errors)
