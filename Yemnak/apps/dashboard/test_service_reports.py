
from datetime import date, timedelta
from decimal import Decimal

from django.test import SimpleTestCase, TestCase

from apps.bookings.models import Booking
from apps.bookings.tests import BookingTestMixin
from apps.events.models import Event, EventService
from apps.providers.models import ProviderProfile
from apps.services.models import (
    Category,
    Service,
    ServiceAvailability,
)

from .service_reports import (
    get_service_pricing_report,
    get_service_capacity_report,
    get_service_location_report,
    get_service_availability_report,
    resolve_calendar_month,
)


Unit = Service.PricingUnit
State = ServiceAvailability.State


# ==========================================
# PRICING REPORT TESTS
# ==========================================

class ServicePricingReportTests(SimpleTestCase):

    def make_service(self, unit, price="100.00", **kwargs):

        data = {
            "category": Category(slug="photography"),
            "name": "خدمة اختبار",
            "pricing_unit": unit,
            "base_price": Decimal(price),
            "details": {},
        }

        data.update(kwargs)

        return Service(**data)

    def assert_examples(self, report, expected):

        actual = [
            (item["quantity"], item["total"])
            for item in report["examples"]
        ]

        self.assertEqual(actual, expected)
        self.assertTrue(report["is_valid"])
        self.assertEqual(report["errors"], [])

    def test_per_event_pricing(self):

        service = self.make_service(Unit.PER_EVENT)

        report = get_service_pricing_report(service)

        self.assert_examples(
            report,
            [(1, Decimal("100.00"))],
        )

    def test_per_day_pricing(self):

        service = self.make_service(Unit.PER_DAY)

        report = get_service_pricing_report(service)

        self.assert_examples(
            report,
            [(1, Decimal("100.00"))],
        )

    def test_per_guest_pricing(self):

        service = self.make_service(
            Unit.PER_GUEST,
            price="25.50",
        )

        report = get_service_pricing_report(service)

        self.assert_examples(
            report,
            [
                (10, Decimal("255.00")),
                (50, Decimal("1275.00")),
                (100, Decimal("2550.00")),
            ],
        )

    def test_per_hour_pricing(self):

        service = self.make_service(Unit.PER_HOUR)

        report = get_service_pricing_report(service)

        self.assert_examples(
            report,
            [
                (1, Decimal("100.00")),
                (4, Decimal("400.00")),
                (8, Decimal("800.00")),
            ],
        )

    def test_per_item_pricing(self):

        service = self.make_service(Unit.PER_ITEM)

        report = get_service_pricing_report(service)

        self.assert_examples(
            report,
            [
                (1, Decimal("100.00")),
                (5, Decimal("500.00")),
                (10, Decimal("1000.00")),
            ],
        )

    def test_guest_examples_respect_recorded_capacity(self):

        service = self.make_service(
            Unit.PER_GUEST,
            capacity=50,
        )

        report = get_service_pricing_report(service)

        self.assertEqual(
            [
                item["quantity"]
                for item in report["examples"]
            ],
            [10, 50],
        )

    def test_guest_examples_respect_dynamic_capacity(self):

        service = self.make_service(
            Unit.PER_GUEST,
            details={"max_guests": 25},
        )

        report = get_service_pricing_report(service)

        self.assertEqual(
            [
                item["quantity"]
                for item in report["examples"]
            ],
            [10],
        )

    def test_negative_price_is_invalid(self):

        service = self.make_service(
            Unit.PER_EVENT,
            price="-100.00",
        )

        report = get_service_pricing_report(service)

        self.assertFalse(report["is_valid"])
        self.assertTrue(report["errors"])
        self.assertEqual(report["examples"], [])

    def test_zero_price_is_valid(self):

        service = self.make_service(
            Unit.PER_EVENT,
            price="0.00",
        )

        report = get_service_pricing_report(service)

        self.assert_examples(
            report,
            [(1, Decimal("0.00"))],
        )

    def test_invalid_pricing_unit(self):

        service = self.make_service("invalid")

        report = get_service_pricing_report(service)

        self.assertFalse(report["is_valid"])
        self.assertTrue(report["errors"])
        self.assertEqual(report["examples"], [])

    def test_currency_and_price_formatting(self):

        service = self.make_service(
            Unit.PER_EVENT,
            price="1250.50",
        )

        report = get_service_pricing_report(service)

        self.assertEqual(report["currency"], "SAR")
        self.assertEqual(report["currency_label"], "ر.س")

        self.assertEqual(
            report["formatted_price"],
            "1,250.50",
        )

        self.assertEqual(
            report["examples"][0]["formatted_total"],
            "1,250.50",
        )

    def test_report_does_not_modify_service(self):

        service = self.make_service(
            Unit.PER_GUEST,
            capacity=50,
        )

        original = service.__dict__.copy()

        get_service_pricing_report(service)

        self.assertEqual(service.__dict__, original)


# ==========================================
# CAPACITY REPORT TESTS
# ==========================================

class ServiceCapacityReportTests(SimpleTestCase):

    def make_service(
        self,
        capacity=None,
        details=None,
        slug="photography",
    ):

        return Service(
            category=Category(slug=slug),
            capacity=capacity,
            details={} if details is None else details,
        )

    def test_optional_capacity_can_be_missing(self):

        service = self.make_service()

        report = get_service_capacity_report(service)

        self.assertFalse(report["has_capacity"])
        self.assertIsNone(report["effective_capacity"])
        self.assertEqual(report["source"], "none")
        self.assertTrue(report["is_valid"])

        self.assertTrue(
            report["meets_publication_requirements"]
        )

    def test_recorded_capacity_is_used(self):

        service = self.make_service(capacity=100)

        report = get_service_capacity_report(service)

        self.assertEqual(
            report["recorded_capacity"],
            100,
        )

        self.assertEqual(
            report["effective_capacity"],
            100,
        )

        self.assertEqual(report["source"], "capacity")
        self.assertTrue(report["has_capacity"])
        self.assertTrue(report["is_valid"])

    def test_dynamic_capacity_is_used(self):

        service = self.make_service(
            details={"max_guests": 150},
        )

        report = get_service_capacity_report(service)

        self.assertEqual(report["max_guests"], 150)

        self.assertEqual(
            report["effective_capacity"],
            150,
        )

        self.assertEqual(report["source"], "max_guests")
        self.assertTrue(report["is_valid"])

    def test_matching_capacity_values_are_valid(self):

        service = self.make_service(
            capacity=100,
            details={"max_guests": 100},
        )

        report = get_service_capacity_report(service)

        self.assertTrue(report["is_valid"])
        self.assertEqual(report["source"], "capacity")

        self.assertEqual(
            report["effective_capacity"],
            100,
        )

    def test_conflicting_capacity_values_are_invalid(self):

        service = self.make_service(
            capacity=100,
            details={"max_guests": 200},
        )

        report = get_service_capacity_report(service)

        self.assertFalse(report["is_valid"])
        self.assertTrue(report["errors"])

        self.assertFalse(
            report["meets_publication_requirements"]
        )

    def test_wedding_hall_requires_capacity_for_publication(self):

        service = self.make_service(
            slug="wedding-halls",
        )

        report = get_service_capacity_report(service)

        self.assertTrue(
            report["is_required_for_publication"]
        )

        self.assertTrue(report["is_valid"])

        self.assertFalse(
            report["meets_publication_requirements"]
        )

        self.assertTrue(report["publication_errors"])

    def test_chalet_requires_capacity_for_publication(self):

        service = self.make_service(slug="chalets")

        report = get_service_capacity_report(service)

        self.assertTrue(
            report["is_required_for_publication"]
        )

        self.assertFalse(
            report["meets_publication_requirements"]
        )

    def test_required_capacity_can_be_satisfied(self):

        service = self.make_service(
            capacity=300,
            slug="wedding-halls",
        )

        report = get_service_capacity_report(service)

        self.assertTrue(
            report["meets_publication_requirements"]
        )

    def test_invalid_recorded_capacities(self):

        for capacity in (0, -1, 100001, True):

            with self.subTest(capacity=capacity):

                service = self.make_service(
                    capacity=capacity,
                )

                report = get_service_capacity_report(
                    service
                )

                self.assertFalse(report["is_valid"])

    def test_invalid_dynamic_capacities(self):

        for capacity in (0, -1, 100001, True, "100"):

            with self.subTest(capacity=capacity):

                service = self.make_service(
                    details={"max_guests": capacity},
                )

                report = get_service_capacity_report(
                    service
                )

                self.assertFalse(report["is_valid"])

    def test_invalid_details_structure(self):

        service = self.make_service(
            details=["invalid"],
        )

        report = get_service_capacity_report(service)

        self.assertFalse(report["is_valid"])
        self.assertTrue(report["errors"])

        self.assertFalse(
            report["meets_publication_requirements"]
        )

    def test_capacity_boundaries(self):

        for capacity in (1, 100000):

            with self.subTest(capacity=capacity):

                service = self.make_service(
                    capacity=capacity,
                )

                report = get_service_capacity_report(
                    service
                )

                self.assertTrue(report["is_valid"])

                self.assertEqual(
                    report["effective_capacity"],
                    capacity,
                )


# ==========================================
# LOCATION REPORT TESTS
# ==========================================

class ServiceLocationReportTests(SimpleTestCase):

    def make_service(self, **kwargs):

        data = {
            "city": "الرياض",
            "address": "حي النرجس",
        }

        data.update(kwargs)

        return Service(**data)

    def test_location_with_valid_coordinates(self):

        service = self.make_service(
            latitude=Decimal("24.852000"),
            longitude=Decimal("46.683000"),
            coverage_radius_km=40,
        )

        report = get_service_location_report(service)

        self.assertTrue(report["is_valid"])
        self.assertTrue(report["has_coordinates"])
        self.assertTrue(report["has_city"])
        self.assertTrue(report["has_address"])

        self.assertEqual(
            report["coverage_radius_km"],
            40,
        )

    def test_missing_coordinates_are_optional(self):

        service = self.make_service()

        report = get_service_location_report(service)

        self.assertTrue(report["is_valid"])
        self.assertFalse(report["has_coordinates"])
        self.assertEqual(report["maps_url"], "")

    def test_latitude_without_longitude_is_invalid(self):

        service = self.make_service(
            latitude=Decimal("24.85"),
        )

        report = get_service_location_report(service)

        self.assertFalse(report["is_valid"])
        self.assertFalse(report["has_coordinates"])

    def test_longitude_without_latitude_is_invalid(self):

        service = self.make_service(
            longitude=Decimal("46.68"),
        )

        report = get_service_location_report(service)

        self.assertFalse(report["is_valid"])
        self.assertFalse(report["has_coordinates"])

    def test_out_of_range_coordinates_are_invalid(self):

        cases = (
            ("91", "46"),
            ("-91", "46"),
            ("24", "181"),
            ("24", "-181"),
        )

        for latitude, longitude in cases:

            with self.subTest(
                latitude=latitude,
                longitude=longitude,
            ):

                service = self.make_service(
                    latitude=Decimal(latitude),
                    longitude=Decimal(longitude),
                )

                report = get_service_location_report(
                    service
                )

                self.assertFalse(report["is_valid"])

                self.assertFalse(
                    report["has_coordinates"]
                )

                self.assertEqual(
                    report["maps_url"],
                    "",
                )

    def test_non_finite_coordinates_are_invalid(self):

        for value in ("NaN", "Infinity", "-Infinity"):

            with self.subTest(value=value):

                service = self.make_service(
                    latitude=Decimal(value),
                    longitude=Decimal("46"),
                )

                report = get_service_location_report(
                    service
                )

                self.assertFalse(report["is_valid"])

                self.assertFalse(
                    report["has_coordinates"]
                )

    def test_coordinate_boundaries_are_valid(self):

        for latitude, longitude in (
            ("90", "180"),
            ("-90", "-180"),
            ("0", "0"),
        ):

            with self.subTest(
                latitude=latitude,
                longitude=longitude,
            ):

                service = self.make_service(
                    latitude=Decimal(latitude),
                    longitude=Decimal(longitude),
                )

                report = get_service_location_report(
                    service
                )

                self.assertTrue(report["is_valid"])

                self.assertTrue(
                    report["has_coordinates"]
                )

    def test_coverage_radius_boundaries(self):

        for radius in (1, 500):

            with self.subTest(radius=radius):

                service = self.make_service(
                    coverage_radius_km=radius,
                )

                report = get_service_location_report(
                    service
                )

                self.assertTrue(report["is_valid"])

    def test_invalid_coverage_radius(self):

        for radius in (0, -1, 501):

            with self.subTest(radius=radius):

                service = self.make_service(
                    coverage_radius_km=radius,
                )

                report = get_service_location_report(
                    service
                )

                self.assertFalse(report["is_valid"])

    def test_missing_coverage_radius_is_optional(self):

        report = get_service_location_report(
            self.make_service()
        )

        self.assertTrue(report["is_valid"])

        self.assertFalse(
            report["has_coverage_radius"]
        )

    def test_blank_city_and_address_are_detected(self):

        service = self.make_service(
            city="   ",
            address="   ",
        )

        report = get_service_location_report(service)

        self.assertFalse(report["has_city"])
        self.assertFalse(report["has_address"])

    def test_google_maps_url(self):

        service = self.make_service(
            latitude=Decimal("24.852"),
            longitude=Decimal("46.683"),
        )

        report = get_service_location_report(service)

        self.assertEqual(
            report["maps_url"],
            "https://www.google.com/maps/search/"
            "?api=1&query=24.852000%2C46.683000",
        )

        self.assertEqual(
            report["formatted_latitude"],
            "24.852000",
        )

        self.assertEqual(
            report["formatted_longitude"],
            "46.683000",
        )


# ==========================================
# CALENDAR MONTH TESTS
# ==========================================

class ServiceCalendarMonthTests(SimpleTestCase):

    TODAY = date(2026, 12, 17)

    def test_default_month(self):

        result = resolve_calendar_month(
            today=self.TODAY,
        )

        self.assertEqual(
            result,
            date(2026, 12, 1),
        )

    def test_explicit_month(self):

        result = resolve_calendar_month(
            year=2027,
            month=2,
            today=self.TODAY,
        )

        self.assertEqual(
            result,
            date(2027, 2, 1),
        )

    def test_string_query_parameters(self):

        result = resolve_calendar_month(
            year="2027",
            month="3",
            today=self.TODAY,
        )

        self.assertEqual(
            result,
            date(2027, 3, 1),
        )

    def test_invalid_parameters_fall_back_to_current_month(self):

        cases = (
            ("invalid", 1),
            (2026, "invalid"),
            (2026, 0),
            (2026, 13),
            (1899, 12),
            (2101, 1),
            (None, 1),
            (2026, None),
        )

        for year, month in cases:

            with self.subTest(
                year=year,
                month=month,
            ):

                result = resolve_calendar_month(
                    year=year,
                    month=month,
                    today=self.TODAY,
                )

                self.assertEqual(
                    result,
                    date(2026, 12, 1),
                )

    def test_calendar_year_boundaries(self):

        for year in (1900, 2100):

            with self.subTest(year=year):

                result = resolve_calendar_month(
                    year=year,
                    month=1,
                    today=self.TODAY,
                )

                self.assertEqual(
                    result,
                    date(year, 1, 1),
                )


# ==========================================
# AVAILABILITY REPORT TESTS
# ==========================================

class ServiceAvailabilityReportTests(
    BookingTestMixin,
    TestCase,
):

    def get_report(
        self,
        service=None,
        year=None,
        month=None,
        today=None,
    ):

        target_date = self.event.date

        return get_service_availability_report(
            service or self.service,
            year=(
                target_date.year
                if year is None
                else year
            ),
            month=(
                target_date.month
                if month is None
                else month
            ),
            today=today or target_date.replace(day=1),
        )

    def get_cell(self, report, target_date=None):

        target_date = target_date or self.event.date

        for week in report["weeks"]:

            for cell in week:

                if cell["is_empty"]:
                    continue

                if cell["date"] == target_date:
                    return cell

        self.fail(
            f"Calendar date not found: {target_date}"
        )

    def mark_day(
        self,
        target_date=None,
        state=State.BLOCKED,
        service=None,
    ):

        return ServiceAvailability.objects.create(
            service=service or self.service,
            date=target_date or self.event.date,
            state=state,
        )

    def create_booking_with_status(self, status):

        booking = self.submit()[0]

        updates = {"status": status}

        if status == Booking.Status.REJECTED:
            updates["rejection_reason"] = "رفض تجريبي"

        elif status == Booking.Status.CANCELLED:
            updates["cancellation_reason"] = "إلغاء تجريبي"

        Booking.objects.filter(
            pk=booking.pk,
        ).update(**updates)

        booking.refresh_from_db()

        return booking

    def test_public_service_is_available_by_default(self):

        report = self.get_report()

        self.assertTrue(
            report["is_publicly_visible"]
        )

        self.assertEqual(
            report["statistics"]["available_days"],
            report["statistics"]["total_days"],
        )

        self.assertEqual(
            self.get_cell(report)["status"],
            "available",
        )

    def test_manually_blocked_day(self):

        self.mark_day()

        report = self.get_report()

        cell = self.get_cell(report)

        self.assertEqual(cell["status"], "blocked")
        self.assertTrue(cell["is_blocked"])

        self.assertEqual(
            report["statistics"]["blocked_days"],
            1,
        )

    def test_explicit_available_day(self):

        self.mark_day(state=State.AVAILABLE)

        report = self.get_report()

        self.assertEqual(
            self.get_cell(report)["status"],
            "available",
        )

    def test_confirmed_booking_occupies_day(self):

        self.create_booking_with_status(
            Booking.Status.CONFIRMED
        )

        report = self.get_report()

        cell = self.get_cell(report)

        self.assertEqual(cell["status"], "booked")
        self.assertTrue(cell["is_booked"])

        self.assertEqual(
            report["statistics"]["booked_days"],
            1,
        )

    def test_completed_booking_occupies_day(self):

        self.create_booking_with_status(
            Booking.Status.COMPLETED
        )

        report = self.get_report()

        self.assertEqual(
            self.get_cell(report)["status"],
            "booked",
        )

    def test_pending_booking_does_not_occupy_day(self):

        self.submit()

        report = self.get_report()

        cell = self.get_cell(report)

        self.assertEqual(cell["status"], "available")
        self.assertTrue(cell["has_pending"])
        self.assertEqual(cell["pending_count"], 1)

        self.assertEqual(
            report["statistics"]["pending_requests"],
            1,
        )

        self.assertEqual(
            report["statistics"]["booked_days"],
            0,
        )

    def test_multiple_pending_requests_are_grouped(self):

        self.submit()

        other_event = Event.objects.create(
            owner=self.other_customer,
            title="مناسبة أخرى",
            event_type="graduation",
            date=self.event.date,
            city="الرياض",
            venue_choice="private",
            location="حي الملقا",
            guests_count=30,
        )

        EventService.objects.create(
            event=other_event,
            service=self.service,
            quantity=1,
        )

        self.submit(
            actor=self.other_customer,
            event=other_event,
        )

        report = self.get_report()

        cell = self.get_cell(report)

        self.assertEqual(cell["pending_count"], 2)

        self.assertEqual(
            report["statistics"]["pending_requests"],
            2,
        )

        self.assertEqual(
            report["statistics"]["pending_days"],
            1,
        )

        self.assertEqual(cell["status"], "available")

    def test_rejected_booking_does_not_occupy_day(self):

        self.create_booking_with_status(
            Booking.Status.REJECTED
        )

        report = self.get_report()

        self.assertEqual(
            self.get_cell(report)["status"],
            "available",
        )

        self.assertEqual(
            report["statistics"]["pending_requests"],
            0,
        )

    def test_cancelled_booking_does_not_occupy_day(self):

        self.create_booking_with_status(
            Booking.Status.CANCELLED
        )

        report = self.get_report()

        self.assertEqual(
            self.get_cell(report)["status"],
            "available",
        )

    def test_pending_booking_and_manual_block(self):

        self.submit()
        self.mark_day()

        report = self.get_report()

        cell = self.get_cell(report)

        self.assertEqual(cell["status"], "blocked")
        self.assertTrue(cell["has_pending"])
        self.assertFalse(cell["has_conflict"])

    def test_booking_and_manual_block_conflict(self):

        self.create_booking_with_status(
            Booking.Status.CONFIRMED
        )

        # Simulate inconsistent historical data.
        self.mark_day()

        report = self.get_report()

        cell = self.get_cell(report)

        self.assertEqual(cell["status"], "booked")
        self.assertTrue(cell["is_booked"])
        self.assertTrue(cell["is_blocked"])
        self.assertTrue(cell["has_conflict"])

        self.assertTrue(report["has_conflicts"])

        self.assertEqual(
            report["statistics"]["conflicting_days"],
            1,
        )

    def test_past_days_are_marked_correctly(self):

        today = date(2026, 12, 17)

        report = self.get_report(
            year=2026,
            month=12,
            today=today,
        )

        self.assertEqual(
            report["statistics"]["past_days"],
            16,
        )

        self.assertEqual(
            report["statistics"]["available_days"],
            15,
        )

        self.assertEqual(
            self.get_cell(
                report,
                date(2026, 12, 16),
            )["status"],
            "past",
        )

    def test_today_is_marked_without_being_past(self):

        report = self.get_report(
            today=self.event.date,
        )

        cell = self.get_cell(report)

        self.assertTrue(cell["is_today"])
        self.assertFalse(cell["is_past"])
        self.assertEqual(cell["status"], "available")

    def test_historical_booking_remains_visible(self):

        self.create_booking_with_status(
            Booking.Status.COMPLETED
        )

        report = self.get_report(
            today=self.event.date + timedelta(days=1),
        )

        cell = self.get_cell(report)

        self.assertTrue(cell["is_past"])
        self.assertEqual(cell["status"], "booked")

    def test_historical_manual_block_remains_visible(self):

        self.mark_day()

        report = self.get_report(
            today=self.event.date + timedelta(days=1),
        )

        cell = self.get_cell(report)

        self.assertTrue(cell["is_past"])
        self.assertEqual(cell["status"], "blocked")

    def test_draft_service_is_unavailable(self):

        Service.objects.filter(
            pk=self.service.pk,
        ).update(
            status=Service.Status.DRAFT,
        )

        report = self.get_report()

        self.assertFalse(
            report["is_publicly_visible"]
        )

        self.assertEqual(
            report["statistics"]["unavailable_days"],
            report["statistics"]["total_days"],
        )

    def test_archived_service_is_unavailable(self):

        Service.objects.filter(
            pk=self.service.pk,
        ).update(
            status=Service.Status.ARCHIVED,
        )

        report = self.get_report()

        self.assertEqual(
            self.get_cell(report)["status"],
            "unavailable",
        )

    def test_suspended_provider_makes_service_unavailable(self):

        ProviderProfile.objects.filter(
            pk=self.provider.pk,
        ).update(
            status=ProviderProfile.Status.SUSPENDED,
        )

        report = self.get_report()

        self.assertFalse(
            report["is_publicly_visible"]
        )

        self.assertEqual(
            self.get_cell(report)["status"],
            "unavailable",
        )

    def test_unapproved_provider_makes_service_unavailable(self):

        ProviderProfile.objects.filter(
            pk=self.provider.pk,
        ).update(
            verification_status=(
                ProviderProfile.Verification.REJECTED
            ),
        )

        report = self.get_report()

        self.assertEqual(
            self.get_cell(report)["status"],
            "unavailable",
        )

    def test_inactive_category_makes_service_unavailable(self):

        Category.objects.filter(
            pk=self.service.category_id,
        ).update(is_active=False)

        report = self.get_report()

        self.assertEqual(
            self.get_cell(report)["status"],
            "unavailable",
        )

    def test_inactive_provider_account_is_unavailable(self):

        type(self.provider_user).objects.filter(
            pk=self.provider_user.pk,
        ).update(is_active=False)

        report = self.get_report()

        self.assertEqual(
            self.get_cell(report)["status"],
            "unavailable",
        )

    def test_hidden_service_preserves_confirmed_booking(self):

        self.create_booking_with_status(
            Booking.Status.CONFIRMED
        )

        Service.objects.filter(
            pk=self.service.pk,
        ).update(
            status=Service.Status.ARCHIVED,
        )

        report = self.get_report()

        self.assertFalse(
            report["is_publicly_visible"]
        )

        self.assertEqual(
            self.get_cell(report)["status"],
            "booked",
        )

    def test_statistics_cover_all_days_exactly_once(self):

        self.create_booking_with_status(
            Booking.Status.CONFIRMED
        )

        self.mark_day(
            target_date=self.event.date.replace(day=1),
        )

        report = self.get_report()

        stats = report["statistics"]

        counted_days = sum(
            stats[key]
            for key in (
                "available_days",
                "booked_days",
                "blocked_days",
                "past_days",
                "unavailable_days",
            )
        )

        self.assertEqual(
            counted_days,
            stats["total_days"],
        )

    def test_leap_year_has_29_days(self):

        report = self.get_report(
            year=2028,
            month=2,
            today=date(2028, 2, 1),
        )

        self.assertEqual(
            report["statistics"]["total_days"],
            29,
        )

        self.assertEqual(
            report["last_day"],
            date(2028, 2, 29),
        )

    def test_non_leap_year_has_28_days(self):

        report = self.get_report(
            year=2027,
            month=2,
            today=date(2027, 2, 1),
        )

        self.assertEqual(
            report["statistics"]["total_days"],
            28,
        )

    def test_calendar_weeks_start_on_sunday(self):

        report = self.get_report(
            year=2026,
            month=12,
            today=date(2026, 12, 1),
        )

        first_week = report["weeks"][0]

        self.assertEqual(
            report["weekday_names"][0],
            "الأحد",
        )

        self.assertTrue(first_week[0]["is_empty"])
        self.assertTrue(first_week[1]["is_empty"])
        self.assertEqual(first_week[2]["day"], 1)

        for week in report["weeks"]:
            self.assertEqual(len(week), 7)

    def test_december_navigation_crosses_year_boundary(self):

        report = self.get_report(
            year=2026,
            month=12,
        )

        self.assertEqual(report["next_year"], 2027)
        self.assertEqual(report["next_month"], 1)
        self.assertEqual(report["previous_year"], 2026)
        self.assertEqual(report["previous_month"], 11)

    def test_january_navigation_crosses_year_boundary(self):

        report = self.get_report(
            year=2027,
            month=1,
        )

        self.assertEqual(report["previous_year"], 2026)
        self.assertEqual(report["previous_month"], 12)

    def test_navigation_respects_minimum_year(self):

        report = self.get_report(
            year=1900,
            month=1,
        )

        self.assertFalse(
            report["has_previous_month"]
        )

        self.assertTrue(report["has_next_month"])

    def test_navigation_respects_maximum_year(self):

        report = self.get_report(
            year=2100,
            month=12,
        )

        self.assertFalse(
            report["has_next_month"]
        )

        self.assertTrue(
            report["has_previous_month"]
        )

    def test_current_month_metadata(self):

        today = date(2026, 12, 17)

        report = self.get_report(
            year=2026,
            month=12,
            today=today,
        )

        self.assertTrue(report["is_current_month"])
        self.assertEqual(report["current_year"], 2026)
        self.assertEqual(report["current_month"], 12)

        self.assertEqual(
            report["month_label"],
            "ديسمبر 2026",
        )

    def test_report_uses_only_four_database_queries(self):

        with self.assertNumQueries(4):

            report = self.get_report()

        self.assertTrue(report["weeks"])
