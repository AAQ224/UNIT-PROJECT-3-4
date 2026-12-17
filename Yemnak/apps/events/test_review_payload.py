from decimal import Decimal
from unittest import mock

from django.contrib.messages import get_messages
from django.core import signing
from django.test import TestCase
from django.urls import reverse

from apps.bookings.exceptions import BookingError
from apps.bookings.review_token import SALT, build_review_payload
from apps.bookings.tests import BookingTestMixin

from .models import Event, EventService


class ReviewPayloadTests(BookingTestMixin, TestCase):
    def setUp(self):
        self.url = reverse("events:journey_review", args=[self.event.pk])
        self.services_url = reverse(
            "events:journey_services", args=[self.event.pk]
        )
        self.client.force_login(self.customer)

    def load(self, token):
        return signing.loads(token, salt=SALT)

    def test_anonymous_user_is_redirected(self):
        self.client.logout()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)

    def test_other_customer_gets_404(self):
        self.client.force_login(self.other_customer)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 404)

    def test_signed_token_matches_displayed_payload(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        saved = self.load(response.context["review_token"])
        self.assertEqual(saved, response.context["payload"])

    def test_page_shows_date_from_payload(self):
        response = self.client.get(self.url)
        payload = response.context["payload"]
        self.assertContains(response, payload["date"].replace("-", "/"))

    def test_token_matches_payload_even_if_event_changes_during_build(self):
        real_build = build_review_payload

        def build_then_change(**kwargs):
            payload = real_build(**kwargs)
            Event.objects.filter(pk=self.event.pk).update(city="جدة")
            return payload

        with mock.patch(
            "apps.events.views.build_review_payload",
            side_effect=build_then_change,
        ):
            response = self.client.get(self.url)

        saved = self.load(response.context["review_token"])
        self.assertEqual(saved, response.context["payload"])
        self.assertEqual(saved["city"], "الرياض")
        self.assertContains(response, "الرياض")

    def test_no_acknowledged_token_when_within_budget(self):
        response = self.client.get(self.url)
        self.assertFalse(response.context["payload"]["is_over_budget"])
        self.assertEqual(response.context["acknowledged_token"], "")

    def test_acknowledged_token_matches_payload_when_over_budget(self):
        Event.objects.filter(pk=self.event.pk).update(
            budget=Decimal("500.00")
        )
        response = self.client.get(self.url)
        payload = response.context["payload"]
        self.assertTrue(payload["is_over_budget"])
        acknowledged = self.load(response.context["acknowledged_token"])
        self.assertEqual(
            acknowledged, {**payload, "over_budget_acknowledged": True}
        )

    def test_booking_error_redirects_with_message(self):
        with mock.patch(
            "apps.events.views.build_review_payload",
            side_effect=BookingError("خطأ تجريبي"),
        ):
            response = self.client.get(self.url)
        self.assertRedirects(response, self.services_url)
        self.assertEqual(len(list(get_messages(response.wsgi_request))), 1)

    def test_no_selected_services_redirects_with_message(self):
        EventService.objects.filter(event=self.event).delete()
        response = self.client.get(self.url)
        self.assertRedirects(response, self.services_url)
        self.assertEqual(len(list(get_messages(response.wsgi_request))), 1)