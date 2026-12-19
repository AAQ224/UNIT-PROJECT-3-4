import csv
import io
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.tests import BookingTestMixin
from apps.reviews.services import create_review
from .report_views import safe_csv_text


class PlatformReportTests(BookingTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.admin = get_user_model().objects.create_user(
            username="reports_test_admin", password="test123",
            is_staff=True, is_superuser=True,
        )
        self.booking = self.submit()[0]
        self.client.force_login(self.admin)
        self.url = reverse("dashboard:reports")
        self.export = reverse("dashboard:reports_export")

    def test_summary_labeled_by_booking_status(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        rows = response.context["report"]["booking_rows"]
        self.assertEqual(sum(row["count"] for row in rows), 1)
        values = dict(response.context["report"]["value_rows"])
        self.assertEqual(values["قيمة الحجوزات المعلقة"], self.booking.total_price)
        self.assertEqual(values["قيمة الحجوزات المكتملة"], Decimal("0.00"))

    def test_date_filter_includes_current_day_and_excludes_old_period(self):
        day = timezone.localdate()
        response = self.client.get(self.url, {"start": day.isoformat(), "end": day.isoformat()})
        self.assertEqual(dict(response.context["report"]["activity"])["الحجوزات المنشأة"], 1)
        old = (day - timedelta(days=10)).isoformat()
        response = self.client.get(self.url, {"end": old})
        self.assertEqual(dict(response.context["report"]["activity"])["الحجوزات المنشأة"], 0)
        self.assertGreater(dict(response.context["report"]["current"])["إجمالي الحسابات"], 0)

    def test_invalid_range_and_export(self):
        response = self.client.get(self.url, {"start": "2026-02-01", "end": "2026-01-01"})
        self.assertFalse(response.context["valid"])
        self.assertTrue(response.context["form"].errors)
        self.assertEqual(self.client.get(self.export, {"start": "invalid"}).status_code, 400)

    def test_csv_export_matches_booking_count_and_value(self):
        response = self.client.get(self.export)
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        self.assertIn("attachment", response["Content-Disposition"])
        rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
        self.assertIn([Booking.Status.PENDING.label, "1", format(self.booking.total_price, ".2f")], rows)

    def test_status_amounts_separate_and_hidden_reviews_excluded(self):
        Booking.objects.filter(pk=self.booking.pk).update(status=Booking.Status.COMPLETED)
        review = create_review(actor=self.customer, booking_id=self.booking.pk, rating=5, comment="test")
        response = self.client.get(self.url)
        report = response.context["report"]
        self.assertEqual(dict(report["value_rows"])["قيمة الحجوزات المكتملة"], self.booking.total_price)
        self.assertEqual(dict(report["activity"])["متوسط التقييمات الظاهرة"], 5.0)
        type(review).objects.filter(pk=review.pk).update(is_visible=False)
        report = self.client.get(self.url).context["report"]
        self.assertIsNone(dict(report["activity"])["متوسط التقييمات الظاهرة"])

    def test_reports_and_export_denied_for_non_admins(self):
        for user in (self.customer, self.provider_user, None):
            self.client.logout()
            if user is not None:
                self.client.force_login(user)
            for url in (self.url, self.export):
                self.assertIn(self.client.get(url).status_code, (302, 403))

    def test_csv_formula_sanitization(self):
        for value in ("=1+1", " +1", "@SUM(A1)", "-1", "\ttext"):
            self.assertTrue(safe_csv_text(value).startswith("'"))
        self.assertEqual(safe_csv_text("قاعات"), "قاعات")
