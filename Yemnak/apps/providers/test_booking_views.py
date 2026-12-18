from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.bookings.models import Booking
from apps.bookings.tests import BookingTestMixin

from .models import ProviderProfile

Status = Booking.Status


class ProviderBookingViewsTests(BookingTestMixin, TestCase):
    def setUp(self):
        self.client.force_login(self.provider_user)
        self.booking = self.submit()[0]
        self.list_url = reverse("providers:bookings")

    def url(self, name, booking=None):
        return reverse(f"providers:{name}", args=[(booking or self.booking).pk])

    def refresh(self):
        self.booking.refresh_from_db()
        return self.booking.status

    def make_other_provider(self):
        user = User.objects.create_user(
            username="provider_b", password="Pass12345!", role=User.Role.PROVIDER
        )
        ProviderProfile.objects.create(
            user=user,
            business_name="Other provider",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=ProviderProfile.Verification.APPROVED,
        )
        return user

    # ---------- access ----------

    def test_anonymous_is_redirected(self):
        self.client.logout()
        for name in ("bookings", "booking_detail"):
            with self.subTest(name=name):
                url = self.list_url if name == "bookings" else self.url(name)
                self.assertEqual(self.client.get(url).status_code, 302)

    def test_customer_cannot_open_pages(self):
        self.client.force_login(self.customer)
        self.assertNotEqual(self.client.get(self.list_url).status_code, 200)
        self.assertNotEqual(self.client.get(self.url("booking_detail")).status_code, 200)

    def test_customer_cannot_confirm(self):
        self.client.force_login(self.customer)
        self.client.post(self.url("booking_confirm"))
        self.assertEqual(self.refresh(), Status.PENDING)

    # ---------- list ----------

    def test_list_shows_own_booking(self):
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["page"].object_list), [self.booking])
        self.assertEqual(response.context["total"], 1)

    def test_list_status_filter(self):
        response = self.client.get(self.list_url + "?status=confirmed")
        self.assertEqual(list(response.context["page"].object_list), [])
        response = self.client.get(self.list_url + "?status=pending")
        self.assertEqual(list(response.context["page"].object_list), [self.booking])

    def test_list_bad_status_and_page_do_not_crash(self):
        for query in ("?status=hack", "?page=abc", "?page=999", "?status=pending&page=-1"):
            with self.subTest(query=query):
                self.assertEqual(self.client.get(self.list_url + query).status_code, 200)

    def test_other_provider_does_not_see_booking(self):
        self.client.force_login(self.make_other_provider())
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["page"].object_list), [])

    # ---------- detail ----------

    def test_detail_renders_for_owner(self):
        self.assertEqual(self.client.get(self.url("booking_detail")).status_code, 200)

    def test_detail_404_for_other_provider(self):
        self.client.force_login(self.make_other_provider())
        self.assertEqual(self.client.get(self.url("booking_detail")).status_code, 404)

    # ---------- actions ----------

    def test_actions_reject_get(self):
        for name in ("booking_confirm", "booking_reject", "booking_complete"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(self.url(name)).status_code, 405)

    def test_confirm(self):
        response = self.client.post(self.url("booking_confirm"))
        self.assertRedirects(response, self.url("booking_detail"))
        self.assertEqual(self.refresh(), Status.CONFIRMED)

    def test_reject_requires_reason(self):
        for reason in ("", "   "):
            with self.subTest(reason=reason):
                self.client.post(self.url("booking_reject"), {"reason": reason})
                self.assertEqual(self.refresh(), Status.PENDING)

    def test_reject_with_reason(self):
        self.client.post(self.url("booking_reject"), {"reason": "Not available"})
        self.assertEqual(self.refresh(), Status.REJECTED)
        self.assertEqual(self.booking.rejection_reason, "Not available")

    def test_complete_requires_confirmed(self):
        self.client.post(self.url("booking_complete"))
        self.assertEqual(self.refresh(), Status.PENDING)

    def test_cannot_complete_before_event_day(self):
        self.client.post(self.url("booking_confirm"))
        self.client.post(self.url("booking_complete"))
        self.assertEqual(self.refresh(), Status.CONFIRMED)

    def test_confirm_then_complete_on_event_day(self):
        self.client.post(self.url("booking_confirm"))
        Booking.objects.filter(pk=self.booking.pk).update(
            event_date=timezone.localdate()
        )
        self.client.post(self.url("booking_complete"))
        self.assertEqual(self.refresh(), Status.COMPLETED)

    def test_detail_hides_complete_button_before_event_day(self):
        self.client.post(self.url("booking_confirm"))
        response = self.client.get(self.url("booking_detail"))
        self.assertFalse(response.context["can_complete"])
        Booking.objects.filter(pk=self.booking.pk).update(
            event_date=timezone.localdate()
        )
        response = self.client.get(self.url("booking_detail"))
        self.assertTrue(response.context["can_complete"])

    def test_other_provider_cannot_act(self):
        self.client.force_login(self.make_other_provider())
        for name in ("booking_confirm", "booking_reject", "booking_complete"):
            with self.subTest(name=name):
                response = self.client.post(self.url(name), {"reason": "x"})
                self.assertEqual(response.status_code, 404)
        self.assertEqual(self.refresh(), Status.PENDING)
