from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.bookings.services import confirm_booking
from apps.bookings.tests import BookingTestMixin
from apps.services.availability import today_in_riyadh
from apps.services.models import Category, Service, ServiceAvailability

from .calendar_grid import (
    AVAILABLE,
    BLOCKED,
    BOOKED,
    PAST,
    build_month,
    parse_month,
    shift_month,
)
from .models import ProviderProfile

State = ServiceAvailability.State


def find_cell(rows, day):
    for row in rows:
        for item in row:
            if item["date"] == day:
                return item
    raise AssertionError(f"{day} not in grid")


class MonthHelpersTests(TestCase):
    def test_parse_month_valid(self):
        self.assertEqual(parse_month("2026-12"), date(2026, 12, 1))

    def test_parse_month_invalid_falls_back_to_current_month(self):
        today = date(2026, 12, 17)
        for bad in (None, "", "abc", "2026-13", "2026-00", "1999-01", "2101-01", "2026"):
            with self.subTest(bad=bad):
                self.assertEqual(parse_month(bad, today=today), date(2026, 12, 1))

    def test_shift_month(self):
        self.assertEqual(shift_month(date(2026, 12, 1), 1), date(2027, 1, 1))
        self.assertEqual(shift_month(date(2027, 1, 1), -1), date(2026, 12, 1))


class CalendarTests(BookingTestMixin, TestCase):
    def setUp(self):
        self.client.force_login(self.provider_user)
        self.url = reverse("providers:calendar")
        self.day = self.event.date
        self.month = f"{self.day.year}-{self.day.month:02d}"

    def post(self, day, state, service=None, **extra):
        data = {
            "service": (service or self.service).pk,
            "date": day.isoformat() if hasattr(day, "isoformat") else day,
            "state": state,
        }
        data.update(extra)
        return self.client.post(self.url, data)

    def state_row(self, day=None):
        return ServiceAvailability.objects.filter(
            service=self.service, date=day or self.day
        ).first()

    # ---------- page ----------

    def test_page_renders_for_owner(self):
        response = self.client.get(f"{self.url}?service={self.service.pk}&month={self.month}")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.service.name)

    def test_page_without_params_renders(self):
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_bad_params_do_not_crash(self):
        for query in ("?service=abc&month=zzz", "?service=999999", "?month=2026-99"):
            with self.subTest(query=query):
                self.assertEqual(self.client.get(self.url + query).status_code, 200)

    # ---------- block / open ----------

    def test_block_then_open_day(self):
        response = self.post(self.day, State.BLOCKED)
        self.assertRedirects(
            response,
            f"{self.url}?service={self.service.pk}&month={self.month}&day={self.day.isoformat()}",
            fetch_redirect_response=False,
        )
        self.assertEqual(self.state_row().state, State.BLOCKED)
        self.post(self.day, State.AVAILABLE)
        self.assertEqual(self.state_row().state, State.AVAILABLE)

    def test_cannot_block_confirmed_day(self):
        booking = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        self.post(self.day, State.BLOCKED)
        row = self.state_row()
        self.assertTrue(row is None or row.state != State.BLOCKED)

    def test_past_day_is_rejected(self):
        yesterday = today_in_riyadh() - timedelta(days=1)
        self.post(yesterday, State.BLOCKED)
        self.assertIsNone(self.state_row(yesterday))

    def test_other_providers_service_is_not_touched(self):
        other_user = User.objects.create_user(
            username="provider_b", password="Pass12345!", role=User.Role.PROVIDER
        )
        other_profile = ProviderProfile.objects.create(
            user=other_user,
            business_name="Other",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=ProviderProfile.Verification.APPROVED,
        )
        other_service = Service.objects.create(
            provider=other_profile,
            category=Category.objects.get(slug="photography"),
            name="Other service",
            description="d",
            base_price=Decimal("10"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            details={},
            status=Service.Status.PUBLISHED,
        )
        response = self.post(self.day, State.BLOCKED, service=other_service)
        self.assertEqual(response.status_code, 302)
        self.assertFalse(ServiceAvailability.objects.filter(date=self.day).exists())

    def test_invalid_post_data_does_not_crash_or_write(self):
        good = {
            "service": self.service.pk,
            "date": self.day.isoformat(),
            "state": State.BLOCKED,
        }
        for override in (
            {"date": "bad-date"},
            {"date": ""},
            {"state": "weird"},
            {"state": ""},
            {"service": "abc"},
            {"service": ""},
            {"service": "999999"},
        ):
            with self.subTest(override=override):
                response = self.client.post(self.url, {**good, **override})
                self.assertEqual(response.status_code, 302)
        self.assertFalse(ServiceAvailability.objects.exists())

    # ---------- access ----------

    def test_anonymous_is_redirected(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.assertEqual(self.post(self.day, State.BLOCKED).status_code, 302)
        self.assertFalse(ServiceAvailability.objects.exists())

    def test_customer_cannot_use_calendar(self):
        self.client.force_login(self.customer)
        self.assertIn(self.client.get(self.url).status_code, (302, 403))
        self.assertIn(self.post(self.day, State.BLOCKED).status_code, (302, 403))
        self.assertFalse(ServiceAvailability.objects.exists())

    # ---------- grid states ----------

    def test_grid_states(self):
        first = date(self.day.year, self.day.month, 1)

        rows = build_month(service=self.service, first=first)
        self.assertEqual(find_cell(rows, self.day)["state"], AVAILABLE)

        booking = self.submit()[0]
        rows = build_month(service=self.service, first=first)
        cell = find_cell(rows, self.day)
        self.assertEqual(cell["state"], AVAILABLE)
        self.assertEqual(cell["pending"], 1)

        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        rows = build_month(service=self.service, first=first)
        cell = find_cell(rows, self.day)
        self.assertEqual(cell["state"], BOOKED)
        self.assertEqual(cell["pending"], 0)

        next_day = self.day + timedelta(days=1)
        ServiceAvailability.objects.create(
            service=self.service, date=next_day, state=State.BLOCKED
        )
        rows = build_month(service=self.service, first=first)
        self.assertEqual(find_cell(rows, next_day)["state"], BLOCKED)

    def test_past_month_is_all_past(self):
        rows = build_month(service=self.service, first=date(2020, 1, 1))
        in_month = [c for row in rows for c in row if c["in_month"]]
        self.assertEqual(len(in_month), 31)
        self.assertTrue(all(c["state"] == PAST for c in in_month))

    def test_today_is_not_past(self):
        today = today_in_riyadh()
        rows = build_month(service=self.service, first=today.replace(day=1))
        cell = find_cell(rows, today)
        self.assertEqual(cell["state"], AVAILABLE)
        self.assertTrue(cell["is_today"])
