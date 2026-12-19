from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.test import Client, TestCase
from django.urls import reverse

from apps.bookings.models import Booking
from apps.bookings.services import confirm_booking
from apps.bookings.tests import BookingTestMixin


class AdminBookingManagementTests(BookingTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.admin = get_user_model().objects.create_user(
            username="booking_dashboard_admin", password="test123",
            is_staff=True, is_superuser=True,
        )
        self.booking = self.submit()[0]
        self.list_url = reverse("dashboard:bookings_list")
        self.detail_url = reverse("dashboard:booking_detail", args=[self.booking.pk])
        self.client.force_login(self.admin)

    def logs(self):
        return LogEntry.objects.filter(
            content_type=ContentType.objects.get_for_model(Booking),
            object_id=str(self.booking.pk),
        )

    def test_list_search_status_and_date(self):
        response = self.client.get(self.list_url, {
            "q": str(self.booking.pk), "status": Booking.Status.PENDING,
            "date": self.booking.event_date.isoformat(),
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn(self.booking, list(response.context["page_obj"]))
        self.assertEqual(self.client.get(self.list_url, {"status": Booking.Status.CANCELLED}).context["page_obj"].paginator.count, 0)

    def test_detail_and_missing_booking(self):
        response = self.client.get(self.detail_url)
        self.assertEqual(response.context["booking"], self.booking)
        self.assertContains(response, self.booking.service_name)
        self.assertEqual(self.client.get(reverse("dashboard:booking_detail", args=[99999999])).status_code, 404)

    def test_cancel_pending_and_record_audit(self):
        response = self.client.post(self.detail_url, {"reason": "اختبار الإلغاء", "acknowledge": "on"})
        self.assertRedirects(response, self.detail_url)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.CANCELLED)
        self.assertEqual(self.booking.cancelled_by, self.admin)
        self.assertEqual(self.booking.cancellation_reason, "اختبار الإلغاء")
        self.assertEqual(self.logs().count(), 1)

    def test_cancel_confirmed(self):
        confirm_booking(actor=self.provider_user, booking_id=self.booking.pk)
        response = self.client.post(self.detail_url, {"reason": "اختبار", "acknowledge": "on"})
        self.assertRedirects(response, self.detail_url)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.CANCELLED)

    def test_completed_booking_not_cancelled(self):
        Booking.objects.filter(pk=self.booking.pk).update(status=Booking.Status.COMPLETED)
        response = self.client.post(self.detail_url, {"reason": "اختبار", "acknowledge": "on"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.COMPLETED)
        self.assertFalse(self.logs().exists())

    def test_reason_and_acknowledgement_required(self):
        for data in ({"reason": " ", "acknowledge": "on"}, {"reason": "سبب"}, {"reason": "x"*501, "acknowledge": "on"}):
            response = self.client.post(self.detail_url, data)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.context["form"].errors)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.PENDING)

    def test_customer_provider_and_anonymous_cannot_access(self):
        for user in (self.customer, self.provider_user, None):
            self.client.logout()
            if user is not None:
                self.client.force_login(user)
            for response in (
                self.client.get(self.list_url),
                self.client.get(self.detail_url),
                self.client.post(self.detail_url, {"reason": "اختبار", "acknowledge": "on"}),
            ):
                self.assertIn(response.status_code, (302, 403))
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.PENDING)

    def test_get_and_csrf_do_not_cancel(self):
        self.client.get(self.detail_url, {"reason": "test", "acknowledge": "on"})
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.admin)
        self.assertEqual(csrf_client.post(self.detail_url, {"reason": "test", "acknowledge": "on"}).status_code, 403)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.PENDING)
        self.assertFalse(self.logs().exists())
