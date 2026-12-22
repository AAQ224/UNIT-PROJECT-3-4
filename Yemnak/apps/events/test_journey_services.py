from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.providers.models import ProviderProfile
from apps.services.models import Category, Service

from .models import Event, EventNeed, EventService
from .needs import ensure_event_needs


class JourneyServicesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = User.objects.create_user(
            username="journey_customer",
            password="Pass12345!",
            role="customer",
        )
        cls.other_customer = User.objects.create_user(
            username="journey_other",
            password="Pass12345!",
            role="customer",
        )
        provider_user = User.objects.create_user(
            username="journey_provider",
            password="Pass12345!",
            role="provider",
        )
        cls.provider = ProviderProfile.objects.create(
            user=provider_user,
            business_name="مزود الرحلة",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=ProviderProfile.Verification.APPROVED,
        )
        cls.event = Event.objects.create(
            owner=cls.customer,
            title="زواج فيصل",
            event_type="wedding",
            date=timezone.localdate() + timedelta(days=30),
            city="الرياض",
            venue_choice="private",
            location="حي النرجس",
            guests_count=50,
        )
        ensure_event_needs(cls.event)
        EventNeed.objects.filter(
            event=cls.event,
            category="photography",
        ).update(status="needed")

        cls.photo_service = cls.make_service(
            "تصوير الزفاف",
            "photography",
        )
        cls.url = reverse(
            "events:journey_services",
            args=[cls.event.pk],
        )

    @classmethod
    def make_service(cls, name, category_slug, city="الرياض", status=None):
        return Service.objects.create(
            provider=cls.provider,
            category=Category.objects.get(slug=category_slug),
            name=name,
            description="وصف الخدمة",
            base_price=Decimal("1000.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            city=city,
            details={},
            status=status or Service.Status.PUBLISHED,
        )

    def login(self, user=None):
        self.client.login(
            username=(user or self.customer).username,
            password="Pass12345!",
        )

    def messages_of(self, response):
        return [
            str(message)
            for message in response.context["messages"]
        ]

    def test_anonymous_is_redirected(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)

    def test_owner_sees_available_service(self):
        self.login()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "تصوير الزفاف")

    def test_other_customer_gets_404(self):
        self.login(self.other_customer)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 404)

    def test_need_not_selected_is_hidden(self):
        hospitality_service = self.make_service(
            "ضيافة الاختبار",
            "hospitality",
        )

        self.login()
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        self.assertContains(
            response,
            'data-ym-anchor="photography"',
        )

        self.assertContains(
            response,
            self.photo_service.name,
        )

        self.assertNotContains(
            response,
            'data-ym-anchor="hospitality"',
        )

        self.assertNotContains(
            response,
            hospitality_service.name,
        )

    def test_service_from_other_city_is_hidden(self):
        self.make_service(
            "تصوير جدة",
            "photography",
            city="جدة",
        )
        self.login()
        response = self.client.get(self.url)
        self.assertNotContains(response, "تصوير جدة")

    def test_venue_hidden_when_private_and_shown_when_platform(self):
        self.make_service("قاعة الاختبار", "wedding-halls")
        self.login()

        response = self.client.get(self.url)
        self.assertNotContains(response, "قاعة الاختبار")

        Event.objects.filter(pk=self.event.pk).update(
            venue_choice="platform",
        )

        response = self.client.get(self.url)
        self.assertContains(response, "قاعة الاختبار")

    def test_add_service(self):
        self.login()
        response = self.client.post(
            self.url,
            {
                "action": "add",
                "service_id": self.photo_service.pk,
            },
        )
        self.assertRedirects(response, self.url)
        self.assertTrue(
            EventService.objects.filter(
                event=self.event,
                service=self.photo_service,
            ).exists()
        )

    def test_hourly_service_quantity_in_partial_form(self):
        self.photo_service.pricing_unit = (
            Service.PricingUnit.PER_HOUR
        )
        self.photo_service.save(update_fields=["pricing_unit"])

        self.login()
        response = self.client.get(self.url)

        self.assertContains(
            response,
            'data-ym-region="journey-services"',
        )
        self.assertContains(response, "عدد الساعات")

        response = self.client.post(
            self.url,
            {
                "action": "add",
                "service_id": self.photo_service.pk,
                "quantity": 4,
            },
            HTTP_X_YEMNAK_PARTIAL="1",
            follow=True,
        )

        self.assertEqual(response.status_code, 200)

        selection = EventService.objects.get(
            event=self.event,
            service=self.photo_service,
        )

        self.assertEqual(selection.quantity, 4)
        self.assertEqual(
            response.context["summary"].estimated_total,
            Decimal("4000.00"),
        )

    def test_reject_invalid_hourly_quantity(self):
        self.photo_service.pricing_unit = (
            Service.PricingUnit.PER_HOUR
        )
        self.photo_service.save(update_fields=["pricing_unit"])

        self.login()
        response = self.client.post(
            self.url,
            {
                "action": "add",
                "service_id": self.photo_service.pk,
                "quantity": 25,
            },
            HTTP_X_YEMNAK_PARTIAL="1",
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            EventService.objects.filter(
                event=self.event,
            ).exists()
        )
        self.assertTrue(self.messages_of(response))

    def test_add_draft_service_is_rejected(self):
        draft = self.make_service(
            "مسودة",
            "photography",
            status=Service.Status.DRAFT,
        )

        self.login()
        response = self.client.post(
            self.url,
            {
                "action": "add",
                "service_id": draft.pk,
            },
        )

        self.assertEqual(response.status_code, 404)
        self.assertFalse(
            EventService.objects.filter(
                event=self.event,
            ).exists()
        )

    def test_add_with_invalid_id_is_404(self):
        self.login()

        response = self.client.post(
            self.url,
            {
                "action": "add",
                "service_id": "abc",
            },
        )

        self.assertEqual(response.status_code, 404)

    def test_remove_service(self):
        selection = EventService.objects.create(
            event=self.event,
            service=self.photo_service,
            quantity=1,
        )

        self.login()
        response = self.client.post(
            self.url,
            {
                "action": "remove",
                "selection_id": selection.pk,
            },
        )

        self.assertRedirects(response, self.url)
        self.assertFalse(
            EventService.objects.filter(
                pk=selection.pk,
            ).exists()
        )

    def test_update_with_invalid_quantity_shows_error(self):
        selection = EventService.objects.create(
            event=self.event,
            service=self.photo_service,
            quantity=1,
        )

        self.login()
        response = self.client.post(
            self.url,
            {
                "action": "update",
                "selection_id": selection.pk,
                "quantity": "abc",
            },
            follow=True,
        )

        self.assertIn(
            "الكمية غير صحيحة.",
            self.messages_of(response),
        )

        selection.refresh_from_db()
        self.assertEqual(selection.quantity, 1)

    def test_cannot_remove_selection_of_other_event(self):
        other_event = Event.objects.create(
            owner=self.other_customer,
            title="مناسبة ثانية",
            event_type="wedding",
            date=timezone.localdate() + timedelta(days=30),
            city="الرياض",
            venue_choice="private",
            location="حي ثاني",
            guests_count=20,
        )

        selection = EventService.objects.create(
            event=other_event,
            service=self.photo_service,
            quantity=1,
        )

        self.login()
        response = self.client.post(
            self.url,
            {
                "action": "remove",
                "selection_id": selection.pk,
            },
        )

        self.assertEqual(response.status_code, 404)
        self.assertTrue(
            EventService.objects.filter(
                pk=selection.pk,
            ).exists()
        )

    def test_unknown_action_shows_error(self):
        self.login()

        response = self.client.post(
            self.url,
            {"action": "hack"},
            follow=True,
        )

        self.assertIn(
            "إجراء غير معروف.",
            self.messages_of(response),
        )

    def test_saving_needs_redirects_to_services(self):
        self.login()

        needs_url = reverse(
            "events:journey_needs",
            args=[self.event.pk],
        )

        response = self.client.post(needs_url, {})
        self.assertRedirects(response, self.url)