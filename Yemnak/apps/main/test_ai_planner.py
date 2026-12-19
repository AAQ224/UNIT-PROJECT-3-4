import json
import os
from datetime import timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from apps.bookings.models import Booking
from apps.events.models import Event
from apps.providers.models import ProviderProfile
from apps.services.availability import today_in_riyadh
from apps.services.models import Category, Service, ServiceAvailability

from . import gemini_client


class GeminiClientTests(SimpleTestCase):
    @patch.dict(os.environ, {"GEMINI_API_KEY": "not-a-real-key", "GEMINI_MODEL": "gemini-3.5-flash-lite"})
    @patch("apps.main.gemini_client.build_opener")
    def test_structured_response_and_header(self, build):
        response = MagicMock()
        response.read.return_value = json.dumps({"candidates": [{"finishReason": "STOP",
            "content": {"parts": [{"text": '{"service_ids":[1]}'}]}}]}).encode()
        build.return_value.open.return_value.__enter__.return_value = response
        self.assertEqual(gemini_client.choose_services(occasion="زواج", guests=20,
                         budget=Decimal("100"), options=[]), [1])
        request = build.return_value.open.call_args.args[0]
        self.assertEqual(request.get_header("X-goog-api-key"), "not-a-real-key")
        self.assertNotIn("not-a-real-key", request.full_url)

    @patch.dict(os.environ, {"GEMINI_API_KEY": ""})
    def test_missing_key(self):
        with self.assertRaises(gemini_client.GeminiError):
            gemini_client.choose_services(occasion="زواج", guests=20, budget=Decimal("100"), options=[])


class AIPlannerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.customer = User.objects.create_user(username="ai_customer", password="pw")
        cls.provider_user = User.objects.create_user(username="ai_provider", password="pw", role=User.Role.PROVIDER)
        cls.provider = ProviderProfile.objects.create(
            user=cls.provider_user, business_name="Test provider",
            status=ProviderProfile.Status.ACTIVE, verification_status=ProviderProfile.Verification.APPROVED,
        )
        cls.cat = Category.objects.get(slug="photography")
        cls.day = today_in_riyadh() + timedelta(days=10)
        cls.service = cls.make_service("Matched")
        cls.small = cls.make_service("Too small", capacity=10)
        cls.other_city = cls.make_service("Other city", city="جدة")
        cls.blocked = cls.make_service("Blocked")
        ServiceAvailability.objects.create(service=cls.blocked, date=cls.day, state=ServiceAvailability.State.BLOCKED)
        cls.draft = cls.make_service("Draft", status=Service.Status.DRAFT)

    @classmethod
    def make_service(cls, name, **kwargs):
        fields = dict(provider=cls.provider, category=cls.cat, name=name, description="Test",
                      base_price=Decimal("300"), pricing_unit=Service.PricingUnit.PER_EVENT,
                      status=Service.Status.PUBLISHED, city="الرياض", capacity=80)
        fields.update(kwargs)
        return Service.objects.create(**fields)

    def setUp(self):
        cache.delete(f"yemnak-ai-user:{self.customer.pk}")
        self.client.force_login(self.customer)
        self.url = reverse("main:ai_planner")
        self.data = {"event_type": "graduation", "date": self.day.isoformat(),
                     "guests": 50, "budget": "500", "venue": "private", "hours": 4}

    @patch("apps.main.gemini_client.configured", return_value=True)
    @patch("apps.main.gemini_client.choose_services")
    def test_real_catalog_only(self, choose, configured):
        choose.return_value = [self.service.pk]
        response = self.client.post(self.url, self.data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["source"], "gemini")
        self.assertEqual(response.context["total"], Decimal("300"))
        self.assertEqual(response.context["remaining"], Decimal("200"))
        self.assertEqual([o["id"] for o in choose.call_args.kwargs["options"]], [self.service.pk])
        self.assertFalse(Event.objects.exists())
        self.assertFalse(Booking.objects.exists())

    @patch("apps.main.gemini_client.configured", return_value=True)
    @patch("apps.main.gemini_client.choose_services", return_value=[999999999])
    def test_unknown_id_replaced_by_labelled_local_plan(self, choose, configured):
        response = self.client.post(self.url, self.data)
        self.assertEqual(response.context["source"], "catalog")
        self.assertEqual(response.context["selected"][0].service.pk, self.service.pk)

    @patch("apps.main.gemini_client.configured", return_value=True)
    @patch("apps.main.gemini_client.choose_services")
    def test_over_budget_has_no_api_call(self, choose, configured):
        response = self.client.post(self.url, {**self.data, "budget": "10"})
        self.assertEqual(response.context["selected"], [])
        choose.assert_not_called()

    @patch("apps.main.gemini_client.configured", return_value=False)
    def test_no_key_local_estimate(self, configured):
        response = self.client.post(self.url, self.data)
        self.assertEqual(response.context["source"], "catalog")
        self.assertEqual(response.context["total"], Decimal("300"))

    @patch("apps.main.gemini_client.choose_services")
    def test_invalid_form_does_not_call_api(self, choose):
        response = self.client.post(self.url, {**self.data, "guests": 0})
        self.assertFalse(response.context["form"].is_valid())
        choose.assert_not_called()

    def test_permissions(self):
        self.client.force_login(self.provider_user)
        self.assertIn(self.client.get(self.url).status_code, (302, 403))
        self.client.logout()
        self.assertIn(self.client.get(self.url).status_code, (302, 403))
