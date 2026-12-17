from decimal import Decimal
from types import SimpleNamespace

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from . import pricing
from .models import Service

Unit = Service.PricingUnit


def svc(unit=Unit.PER_EVENT, capacity=None, details=None):
    return SimpleNamespace(pricing_unit=unit, capacity=capacity, details=details or {})


class ResolveQuantityTests(SimpleTestCase):
    def q(self, unit, guests=100, requested=None):
        return pricing.resolve_quantity(
            service=svc(unit), guests_count=guests, requested_quantity=requested
        )

    def test_fixed_units_are_one(self):
        for unit in (Unit.PER_EVENT, Unit.PER_DAY):
            with self.subTest(unit=unit):
                self.assertEqual(self.q(unit), 1)
                self.assertEqual(self.q(unit, requested=50), 1)

    def test_per_guest_uses_guests_count_and_ignores_request(self):
        self.assertEqual(self.q(Unit.PER_GUEST, guests=200), 200)
        self.assertEqual(self.q(Unit.PER_GUEST, guests=200, requested=1), 200)

    def test_per_guest_limits(self):
        for bad in (0, -5, 1_000_000):
            with self.subTest(guests=bad):
                with self.assertRaises(ValidationError):
                    self.q(Unit.PER_GUEST, guests=bad)
        self.assertEqual(self.q(Unit.PER_GUEST, guests=999_999), 999_999)

    def test_per_hour_range(self):
        self.assertEqual(self.q(Unit.PER_HOUR, requested=1), 1)
        self.assertEqual(self.q(Unit.PER_HOUR, requested=24), 24)
        for bad in (0, 25, -1):
            with self.subTest(hours=bad):
                with self.assertRaises(ValidationError):
                    self.q(Unit.PER_HOUR, requested=bad)

    def test_per_item_range(self):
        self.assertEqual(self.q(Unit.PER_ITEM, requested=10), 10)
        for bad in (0, -1, 1_000_000):
            with self.subTest(items=bad):
                with self.assertRaises(ValidationError):
                    self.q(Unit.PER_ITEM, requested=bad)

    def test_requested_quantity_is_required_for_hour_and_item(self):
        for unit in (Unit.PER_HOUR, Unit.PER_ITEM):
            with self.subTest(unit=unit):
                with self.assertRaises(ValidationError):
                    self.q(unit)

    def test_rejects_non_integers(self):
        for bad in (2.5, "2.5", "abc", True, Decimal("2.5"), [], ""):
            with self.subTest(value=bad):
                with self.assertRaises(ValidationError):
                    self.q(Unit.PER_ITEM, requested=bad)

    def test_accepts_integer_like_values(self):
        for ok in (3, "3", " 3 ", Decimal("3"), 3.0):
            with self.subTest(value=ok):
                self.assertEqual(self.q(Unit.PER_ITEM, requested=ok), 3)

    def test_unknown_unit(self):
        with self.assertRaises(ValidationError):
            self.q("per_month", requested=1)


class CalculateTotalTests(SimpleTestCase):
    def total(self, price, quantity):
        return pricing.calculate_service_total(unit_price=price, quantity=quantity)

    def test_basic_and_type(self):
        result = self.total(Decimal("100.00"), 4)
        self.assertEqual(result, Decimal("400.00"))
        self.assertIsInstance(result, Decimal)

    def test_contract_example_is_20100(self):
        parts = [
            self.total(Decimal("10000"), 1),
            self.total(Decimal("25"), 200),
            self.total(Decimal("400"), 4),
            self.total(Decimal("2500"), 1),
            self.total(Decimal("10"), 100),
        ]
        total = sum(parts, Decimal("0"))
        self.assertEqual(total, Decimal("20100.00"))
        self.assertEqual(Decimal("25000") - total, Decimal("4900.00"))

    def test_rounds_half_up_not_bankers(self):
        self.assertEqual(self.total(Decimal("0.005"), 1), Decimal("0.01"))
        self.assertEqual(self.total(Decimal("0.015"), 1), Decimal("0.02"))
        self.assertEqual(self.total(Decimal("0.025"), 1), Decimal("0.03"))
        self.assertEqual(self.total(Decimal("1.004"), 1), Decimal("1.00"))

    def test_no_float_error(self):
        self.assertEqual(self.total(Decimal("0.10"), 3), Decimal("0.30"))
        self.assertEqual(self.total(0.1, 3), Decimal("0.30"))

    def test_accepts_numeric_strings_and_ints(self):
        self.assertEqual(self.total("12.5", 2), Decimal("25.00"))
        self.assertEqual(self.total(7, 3), Decimal("21.00"))

    def test_zero_price_is_allowed(self):
        self.assertEqual(self.total(Decimal("0"), 5), Decimal("0.00"))

    def test_invalid_inputs(self):
        for price, qty in ((Decimal("-1"), 1), (Decimal("10"), 0), (Decimal("10"), -2), (Decimal("10"), 1.5)):
            with self.subTest(price=price, qty=qty):
                with self.assertRaises(ValidationError):
                    self.total(price, qty)


class CapacityTests(SimpleTestCase):
    def test_capacity_field_wins(self):
        self.assertEqual(pricing.get_effective_capacity(service=svc(capacity=300, details={"max_guests": 100})), 300)

    def test_falls_back_to_max_guests(self):
        self.assertEqual(pricing.get_effective_capacity(service=svc(details={"max_guests": 250})), 250)

    def test_no_capacity(self):
        self.assertIsNone(pricing.get_effective_capacity(service=svc()))
        self.assertIsNone(pricing.get_effective_capacity(service=svc(details={"max_guests": "x"})))
        self.assertIsNone(pricing.get_effective_capacity(service=svc(details={"max_guests": True})))
        self.assertIsNone(pricing.get_effective_capacity(service=svc(details={"max_guests": 0})))

    def test_validate_within_and_over_capacity(self):
        service = svc(capacity=200)
        pricing.validate_service_capacity(service=service, guests_count=200)
        with self.assertRaises(ValidationError):
            pricing.validate_service_capacity(service=service, guests_count=201)

    def test_validate_without_capacity_only_checks_positive(self):
        pricing.validate_service_capacity(service=svc(), guests_count=5000)
        for bad in (0, -1, "x", 2.5):
            with self.subTest(guests=bad):
                with self.assertRaises(ValidationError):
                    pricing.validate_service_capacity(service=svc(), guests_count=bad)
