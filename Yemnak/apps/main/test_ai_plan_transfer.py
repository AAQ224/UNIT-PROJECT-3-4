from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.bookings.models import Booking
from apps.events.models import Event, EventService
from apps.providers.models import ProviderProfile
from apps.services.availability import today_in_riyadh
from apps.services.models import Category, Service, ServiceAvailability


class AIPlanTransferTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.customer = User.objects.create_user(username="transfer_customer", password="pw")
        cls.other = User.objects.create_user(username="transfer_other", password="pw")
        provider_user = User.objects.create_user(username="transfer_provider", password="pw", role=User.Role.PROVIDER)
        cls.provider = ProviderProfile.objects.create(
            user=provider_user, business_name="Test provider",
            status=ProviderProfile.Status.ACTIVE, verification_status=ProviderProfile.Verification.APPROVED,
        )
        cls.photo = cls.create_service("Photo", "photography", "300")
        cls.alt = cls.create_service("Alternative", "photography", "400")
        cls.hospitality = cls.create_service("Hospitality", "hospitality", "300")
        cls.day = today_in_riyadh() + timedelta(days=10)

    @classmethod
    def create_service(cls, name, slug, price):
        return Service.objects.create(
            provider=cls.provider, category=Category.objects.get(slug=slug),
            name=name, description="Test", base_price=Decimal(price),
            pricing_unit=Service.PricingUnit.PER_EVENT, status=Service.Status.PUBLISHED,
            city="الرياض", capacity=80,
        )

    def setUp(self):
        self.client.force_login(self.customer)
        self.url = reverse("main:ai_accept_plan")

    def quote(self, venue="private", budget="500"):
        with patch("apps.main.gemini_client.configured", return_value=False):
            response = self.client.post(reverse("main:ai_planner"), {
                "event_type": "graduation", "date": self.day.isoformat(), "guests": 50,
                "budget": budget, "venue": venue, "hours": 4,
            })
        self.assertEqual(response.status_code, 200)
        return response.context["quote"]

    def post_data(self, **kwargs):
        return {"quote": self.quote(), "title": "Test event", "location": "Test location",
                "location_maps_url": "https://www.google.com/maps?q=24.7,46.7",
                "choice_photography": str(self.alt.pk), **kwargs}

    def test_transfer_alternative_and_repeat(self):
        data = self.post_data()
        result = self.client.post(self.url, data)
        event = Event.objects.get(owner=self.customer)
        self.assertRedirects(result, reverse("events:journey_services", args=[event.pk]), fetch_redirect_response=False)
        self.assertEqual(event.budget, Decimal("500"))
        self.assertEqual(event.date, self.day)
        self.assertEqual(event.city, "الرياض")
        self.assertEqual(event.guests_count, 50)
        self.assertEqual(event.location_maps_url, data["location_maps_url"])
        self.assertEqual(EventService.objects.get(event=event).service_id, self.alt.pk)
        self.assertEqual(event.needs.get(category="photography").status, "needed")
        self.assertFalse(Booking.objects.exists())
        repeat = self.client.post(self.url, data)
        self.assertEqual(repeat.url, result.url)
        self.assertEqual(Event.objects.count(), 1)

    def test_price_change_rolls_back(self):
        data = self.post_data()
        Service.objects.filter(pk=self.alt.pk).update(base_price=Decimal("450"))
        self.client.post(self.url, data)
        self.assertFalse(Event.objects.exists())
        self.assertFalse(EventService.objects.exists())

    def test_blocked_service_rolls_back(self):
        data = self.post_data()
        ServiceAvailability.objects.create(service=self.alt, date=self.day, state=ServiceAvailability.State.BLOCKED)
        self.client.post(self.url, data)
        self.assertFalse(Event.objects.exists())

    def test_other_account_cannot_apply(self):
        data = self.post_data()
        self.client.force_login(self.other)
        self.client.post(self.url, data)
        self.assertFalse(Event.objects.exists())

    def test_over_budget_rejected_on_server(self):
        data = self.post_data(choice_hospitality=str(self.hospitality.pk))
        self.client.post(self.url, data)
        self.assertFalse(Event.objects.exists())

    def test_tampered_token_and_invalid_id(self):
        data = self.post_data()
        self.client.post(self.url, {**data, "quote": data["quote"] + "x"})
        self.client.post(self.url, {**data, "choice_photography": "999999999"})
        self.assertFalse(Event.objects.exists())

    def test_private_location_required(self):
        data = self.post_data(location_maps_url="")
        self.client.post(self.url, data)
        self.assertFalse(Event.objects.exists())

    def test_platform_needs_venue(self):
        data = self.post_data()
        data["quote"] = self.quote(venue="platform")
        self.client.post(self.url, data)
        self.assertFalse(Event.objects.exists())

    def test_get_does_not_create_event(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertFalse(Event.objects.exists())

    @patch("apps.main.gemini_client.configured", return_value=False)
    def test_picker_uses_signed_catalog_choices(self, configured):
        response = self.client.post(reverse("main:ai_planner"), {
            "event_type": "graduation", "date": self.day.isoformat(), "guests": 50,
            "budget": "500", "venue": "private", "hours": 4,
        })
        self.assertContains(response, 'id="ai-dialog-photography"')
        self.assertContains(response, 'name="choice_photography"')
        self.assertContains(response, f'data-ai-select="{self.alt.pk}"')
        self.assertContains(response, 'data-ai-dialog-remaining')
        self.assertContains(response, 'data-ai-select=""')
        self.assertContains(response, 'name="quote"')
