from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.bookings.models import Booking
from apps.events.models import Event, EventNeed, EventService
from apps.providers.models import ProviderProfile
from .availability import today_in_riyadh
from .models import Category, Service, ServiceAvailability


class DirectBookingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.customer = User.objects.create_user(username="direct_customer", password="pw")
        cls.other = User.objects.create_user(username="direct_other", password="pw")
        cls.provider_user = User.objects.create_user(username="direct_provider", role=User.Role.PROVIDER, password="pw")
        cls.provider = ProviderProfile.objects.create(
            user=cls.provider_user, business_name="Test provider",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=ProviderProfile.Verification.APPROVED,
        )
        cls.service = Service.objects.create(
            provider=cls.provider, category=Category.objects.get(slug="photography"),
            name="Test photo", description="Description", base_price=Decimal("1000.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT, status=Service.Status.PUBLISHED,
            city="الرياض", capacity=80,
        )
        cls.day = today_in_riyadh() + timedelta(days=10)

    def setUp(self):
        self.client.force_login(self.customer)
        self.url = reverse("services:book", args=[self.service.pk]) + "?date=" + self.day.isoformat()
        self.detail = reverse("services:detail", args=[self.service.pk]) + "?date=" + self.day.isoformat()
        self.data = {
            "title": "Direct event", "event_type": "graduation", "city": "الرياض",
            "location": "حي النرجس", "guests_count": 50,
            "venue_choice": "private", "location_maps_url": "https://www.google.com/maps?q=24.7,46.6",
        }

    def test_direct_flow_submits_real_booking_only_after_review(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Event.objects.exists())
        response = self.client.post(self.url, self.data)
        event = Event.objects.get(owner=self.customer)
        self.assertRedirects(response, reverse("events:journey_review", args=[event.pk]))
        self.assertFalse(Booking.objects.exists())
        review = self.client.get(response.url)
        self.assertEqual(review.status_code, 200)
        response = self.client.post(reverse("bookings:submit", args=[event.pk]), {
            "submission_id": str(review.context["submission_id"]),
            "review_token": review.context["review_token"],
        })
        self.assertRedirects(response, reverse("bookings:list"))
        booking = Booking.objects.get(event=event)
        self.assertEqual(booking.status, Booking.Status.PENDING)
        self.assertEqual(booking.service_id, self.service.pk)
        self.assertEqual(booking.total_price, Decimal("1000.00"))
        self.assertIn("destination=24.700000,46.600000", booking.venue_maps_url)
        page = self.client.get(self.detail)
        self.assertTrue(page.context["has_own_active"])
        self.assertEqual([b.pk for b in page.context["own_bookings"]], [booking.pk])
        self.client.force_login(self.other)
        page = self.client.get(self.detail)
        self.assertFalse(page.context["own_bookings"])
        for row in page.context["calendar"]["weeks"]:
            for cell in row:
                self.assertNotIn("who", cell)
                self.assertNotIn("pending", cell)
        self.assertFalse(page.context["has_own_active"])

    def test_capacity_failure_rolls_back_new_event(self):
        response = self.client.post(self.url, {**self.data, "guests_count": 81})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertFalse(Event.objects.exists())
        self.assertFalse(EventService.objects.exists())

    def test_blocked_day_cannot_prepare_booking(self):
        ServiceAvailability.objects.create(service=self.service, date=self.day, state=ServiceAvailability.State.BLOCKED)
        response = self.client.post(self.url, self.data)
        self.assertRedirects(response, reverse("services:detail", args=[self.service.pk]))
        self.assertFalse(Event.objects.exists())

    def test_existing_empty_event_is_used(self):
        event = Event.objects.create(
            owner=self.customer, date=self.day, title="Existing", event_type="graduation",
            city="الرياض", venue_choice="private", location="حي النرجس", guests_count=30,
        )
        EventNeed.objects.create(event=event, category="photography", status="needed")
        response = self.client.post(self.url, {"event": event.pk})
        self.assertRedirects(response, reverse("events:journey_review", args=[event.pk]) + f"?direct_service={self.service.pk}")
        self.assertEqual(Event.objects.count(), 1)
        self.assertTrue(EventService.objects.filter(event=event, service=self.service).exists())

    def test_other_customer_event_not_accepted(self):
        event = Event.objects.create(
            owner=self.other, date=self.day, title="Other", event_type="graduation",
            city="الرياض", venue_choice="private", location="حي النرجس", guests_count=30,
        )
        response = self.client.post(self.url, {"event": event.pk})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertFalse(EventService.objects.exists())

    def test_provider_cannot_book(self):
        self.client.force_login(self.provider_user)
        self.assertEqual(self.client.post(self.url, self.data).status_code, 403)

    def test_guest_redirects_to_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def _venue_for_quantity_test(self, unit):
        return Service.objects.create(
            provider=self.provider, category=Category.objects.get(slug="wedding-halls"),
            name="Quantity hall", description="Description", base_price=Decimal("500"),
            pricing_unit=unit, status=Service.Status.PUBLISHED,
            city="الرياض", address="عنوان القاعة", capacity=100,
        )

    def _venue_page_for_quantity_test(self):
        return self.client.post(self.url, {
            **self.data, "venue_choice": "platform", "location_maps_url": "",
        })

    def test_fixed_venue_quantity_is_automatic(self):
        hall = self._venue_for_quantity_test(Service.PricingUnit.PER_EVENT)
        page = self._venue_page_for_quantity_test()
        self.assertNotContains(page, 'id="venue-quantity"')
        self.assertEqual(page.context["service_total"], Decimal("1000.00"))
        self.assertEqual(page.context["venues"][0].effective_capacity, 100)
        response = self.client.post(self.url, {
            "stage": "venue", "draft": page.context["draft"], "venue_id": hall.pk,
            "venue_quantity": "9999999",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(EventService.objects.get(service=hall).quantity, 1)

    def test_guest_venue_quantity_uses_guest_count(self):
        hall = self._venue_for_quantity_test(Service.PricingUnit.PER_GUEST)
        page = self._venue_page_for_quantity_test()
        self.assertNotContains(page, 'id="venue-quantity"')
        response = self.client.post(self.url, {
            "stage": "venue", "draft": page.context["draft"], "venue_id": hall.pk,
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(EventService.objects.get(service=hall).quantity, 50)

    def test_hourly_venue_requires_valid_hours(self):
        hall = self._venue_for_quantity_test(Service.PricingUnit.PER_HOUR)
        page = self._venue_page_for_quantity_test()
        self.assertContains(page, 'id="venue-quantity"')
        fields = {"stage": "venue", "draft": page.context["draft"], "venue_id": hall.pk}
        for invalid in ("", "0", "25", "1.5"):
            response = self.client.post(self.url, {**fields, "venue_quantity": invalid})
            self.assertEqual(response.status_code, 200)
            self.assertFalse(Event.objects.exists())
        response = self.client.post(self.url, {**fields, "venue_quantity": "3"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(EventService.objects.get(service=hall).quantity, 3)

    def test_item_venue_uses_requested_quantity(self):
        hall = self._venue_for_quantity_test(Service.PricingUnit.PER_ITEM)
        page = self._venue_page_for_quantity_test()
        self.assertContains(page, 'id="venue-quantity"')
        response = self.client.post(self.url, {
            "stage": "venue", "draft": page.context["draft"], "venue_id": hall.pk,
            "venue_quantity": "4",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(EventService.objects.get(service=hall).quantity, 4)


    def test_private_map_is_required_and_non_google_rejected(self):
        for link in ("", "https://example.org/maps", "https://www.google.com/url?q=https://example.org"):
            response = self.client.post(self.url, {**self.data, "location_maps_url": link})
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.context["form"].errors)
        self.assertFalse(Event.objects.exists())

    def test_platform_location_shared_and_follow_on_does_not_rebook_venue(self):
        from apps.bookings.services import confirm_booking
        hall = Service.objects.create(
            provider=self.provider, category=Category.objects.get(slug="wedding-halls"),
            name="Hall", description="Description", base_price=Decimal("5000"),
            pricing_unit=Service.PricingUnit.PER_EVENT, status=Service.Status.PUBLISHED,
            city="الرياض", address="عنوان القاعة", capacity=100,
            latitude=Decimal("24.700000"), longitude=Decimal("46.600000"),
        )
        response = self.client.post(self.url, {**self.data, "venue_choice": "platform", "location_maps_url": ""})
        self.assertEqual(response.status_code, 200)
        self.assertIn(hall, response.context["venues"])
        self.assertFalse(Event.objects.exists())
        response = self.client.post(self.url, {
            "stage": "venue", "draft": response.context["draft"],
            "venue_id": hall.pk, "venue_quantity": 1,
        })
        event = Event.objects.get(owner=self.customer)
        self.assertRedirects(response, reverse("events:journey_review", args=[event.pk]))
        review = self.client.get(response.url)
        self.assertEqual([row["service_id"] for row in review.context["payload"]["items"]], [hall.pk])
        self.client.post(reverse("bookings:submit", args=[event.pk]), {
            "submission_id": str(review.context["submission_id"]),
            "review_token": review.context["review_token"],
        })
        hall_booking = Booking.objects.get(event=event, service=hall)
        self.assertFalse(Booking.objects.filter(event=event, service=self.service).exists())
        self.assertTrue(hall_booking.venue_maps_url)
        confirm_booking(actor=self.provider_user, booking_id=hall_booking.pk)
        review = self.client.get(reverse("events:journey_review", args=[event.pk]))
        self.assertEqual([row["service_id"] for row in review.context["payload"]["items"]], [self.service.pk])
        self.client.post(reverse("bookings:submit", args=[event.pk]), {
            "submission_id": str(review.context["submission_id"]),
            "review_token": review.context["review_token"],
        })
        photo_booking = Booking.objects.get(event=event, service=self.service)
        self.assertEqual(hall_booking.venue_maps_url, photo_booking.venue_maps_url)
        # A later listing edit must not change the accepted venue's booking snapshot.
        Service.objects.filter(pk=hall.pk).update(latitude=Decimal("25.000000"))
        extra = Service.objects.create(
            provider=self.provider, category=Category.objects.get(slug="photography"),
            name="Extra photo", description="Description", base_price=Decimal("300"),
            pricing_unit=Service.PricingUnit.PER_EVENT, status=Service.Status.PUBLISHED,
            city="الرياض",
        )
        url = reverse("services:book", args=[extra.pk]) + "?date=" + self.day.isoformat()
        response = self.client.post(url, {"event": event.pk})
        self.assertRedirects(response, reverse("events:journey_review", args=[event.pk]) + f"?direct_service={extra.pk}")
        review = self.client.get(response.url)
        self.assertEqual([item["service_id"] for item in review.context["payload"]["items"]], [extra.pk])
        self.client.post(reverse("bookings:submit", args=[event.pk]), {
            "submission_id": str(review.context["submission_id"]),
            "review_token": review.context["review_token"],
        })
        self.assertEqual(Booking.objects.filter(event=event).count(), 3)
        self.assertEqual(Booking.objects.get(event=event, service=extra).venue_maps_url, hall_booking.venue_maps_url)

