from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse

from apps.bookings.services import confirm_booking
from apps.bookings.tests import BookingTestMixin
from apps.services.availability import today_in_riyadh
from apps.services.models import Service, ServiceAvailability

from .calendar_grid import BLOCKED, BOOKED, INELIGIBLE, build_month

State = ServiceAvailability.State


def find_cell(rows, day):
    for row in rows:
        for cell in row:
            if cell["date"] == day:
                return cell
    raise AssertionError(f"{day} not in grid")


class CalendarDesignTests(BookingTestMixin, TestCase):
    def setUp(self):
        self.client.force_login(self.provider_user)
        self.url = reverse("providers:calendar")
        self.day = self.event.date
        self.month = f"{self.day.year}-{self.day.month:02d}"
        self.first = date(self.day.year, self.day.month, 1)

    def get(self, **extra):
        query = {"service": self.service.pk, "month": self.month}
        query.update(extra)
        qs = "&".join(f"{k}={v}" for k, v in query.items())
        return self.client.get(f"{self.url}?{qs}")

    def make_draft(self):
        Service.objects.filter(pk=self.service.pk).update(status=Service.Status.DRAFT)
        self.service.refresh_from_db()

    # ---------- eligibility ----------

    def test_banner_only_when_not_eligible(self):
        self.assertNotContains(self.get(), "cal-banner")
        self.make_draft()
        self.assertContains(self.get(), "cal-banner")

    def test_ineligible_state_for_future_days(self):
        self.make_draft()
        cell = find_cell(build_month(service=self.service, first=self.first), self.day)
        self.assertEqual(cell["state"], INELIGIBLE)

    def test_blocked_and_booked_still_win_over_ineligible(self):
        booking = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        next_day = self.day + timedelta(days=1)
        ServiceAvailability.objects.create(
            service=self.service, date=next_day, state=State.BLOCKED
        )
        self.make_draft()
        rows = build_month(service=self.service, first=self.first)
        self.assertEqual(find_cell(rows, self.day)["state"], BOOKED)
        self.assertEqual(find_cell(rows, next_day)["state"], BLOCKED)

    # ---------- bookings inside the cells ----------

    def test_booked_cell_carries_customer_name(self):
        booking = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        cell = find_cell(build_month(service=self.service, first=self.first), self.day)
        self.assertEqual(cell["who"], "customer_a")
        self.assertContains(self.get(), "customer_a")

    def test_pending_does_not_mark_day_booked(self):
        self.submit()
        cell = find_cell(build_month(service=self.service, first=self.first), self.day)
        self.assertNotEqual(cell["state"], BOOKED)
        self.assertEqual(cell["pending"], 1)
        self.assertEqual(cell["who"], "")

    # ---------- selected day panel ----------

    def test_default_selected_day_is_today_in_current_month(self):
        today = today_in_riyadh()
        month = f"{today.year}-{today.month:02d}"
        response = self.get(month=month)
        self.assertEqual(response.context["selected_iso"], today.isoformat())

    def test_default_selected_day_in_other_month_is_first(self):
        response = self.get(month="2030-01")
        self.assertEqual(response.context["selected_iso"], "2030-01-01")

    def test_day_param_selects_that_day(self):
        response = self.get(day=self.day.isoformat())
        self.assertEqual(response.context["selected"]["iso"], self.day.isoformat())
        self.assertEqual(response.content.decode().count("cal-selected"), 1)

    def test_bad_or_foreign_month_day_is_ignored(self):
        for value in ("abc", "2020-01-05", "", "2026-02-31"):
            with self.subTest(day=value):
                response = self.get(month="2030-01", day=value)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["selected_iso"], "2030-01-01")

    def test_panel_lists_bookings_with_link(self):
        booking = self.submit()[0]
        response = self.get(day=self.day.isoformat())
        panel = response.context["selected"]
        self.assertEqual([b.pk for b in panel["bookings"]], [booking.pk])
        self.assertEqual(panel["pending"], 1)
        self.assertContains(
            response, reverse("providers:booking_detail", args=[booking.pk])
        )

    def test_toggle_rules(self):
        response = self.get(day=self.day.isoformat())
        self.assertTrue(response.context["selected"]["can_toggle"])
        self.assertEqual(response.context["selected"]["next_state"], State.BLOCKED)

        ServiceAvailability.objects.create(
            service=self.service, date=self.day, state=State.BLOCKED
        )
        response = self.get(day=self.day.isoformat())
        self.assertEqual(response.context["selected"]["next_state"], State.AVAILABLE)

        past = self.client.get(f"{self.url}?service={self.service.pk}&month=2020-01&day=2020-01-10")
        self.assertFalse(past.context["selected"]["can_toggle"])

    def test_booked_day_cannot_be_toggled(self):
        booking = self.submit()[0]
        confirm_booking(actor=self.provider_user, booking_id=booking.pk)
        response = self.get(day=self.day.isoformat())
        self.assertFalse(response.context["selected"]["can_toggle"])

    # ---------- navigation ----------

    def test_today_button_targets_current_month(self):
        today = today_in_riyadh()
        response = self.get()
        self.assertEqual(response.context["today_iso"], today.isoformat())
        self.assertContains(response, f"day={today.isoformat()}")
