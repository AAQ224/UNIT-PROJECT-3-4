from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import path

from Yemnak.urls import urlpatterns as root_urlpatterns

from apps.accounts.models import User
from apps.providers.models import ProviderProfile
from apps.services.models import Category, Service

from .public_views import service_list

urlpatterns = [
    path("services/", service_list, name="test_service_list"),
] + root_urlpatterns


@override_settings(ROOT_URLCONF="apps.main.test_public_services")
class ServiceListTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.provider_user = User.objects.create_user(
            username="svc_provider",
            password="Pass12345!",
            role="provider",
        )
        cls.provider = ProviderProfile.objects.create(
            user=cls.provider_user,
            business_name="مزود القائمة",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=ProviderProfile.Verification.APPROVED,
        )
        cls.photography = Category.objects.get(slug="photography")
        cls.catering = Category.objects.get(slug="catering")

    def make_service(self, name, category=None, price="1000.00", city="الرياض", status=None):
        return Service.objects.create(
            provider=self.provider,
            category=category or self.photography,
            name=name,
            description="وصف الخدمة",
            base_price=Decimal(price),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            city=city,
            details={},
            status=status or Service.Status.PUBLISHED,
        )

    def names(self, response):
        return [service.name for service in response.context["page_obj"]]

    def test_page_opens(self):
        response = self.client.get("/services/")
        self.assertEqual(response.status_code, 200)

    def test_shows_published_and_hides_draft(self):
        self.make_service("خدمة منشورة")
        self.make_service("خدمة مسودة", status=Service.Status.DRAFT)
        response = self.client.get("/services/")
        self.assertEqual(self.names(response), ["خدمة منشورة"])

    def test_hides_service_of_unapproved_provider(self):
        self.make_service("خدمة ظاهرة")
        other_user = User.objects.create_user(
            username="svc_pending",
            password="Pass12345!",
            role="provider",
        )
        pending = ProviderProfile.objects.create(
            user=other_user,
            business_name="مزود غير معتمد",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=ProviderProfile.Verification.PENDING,
        )
        Service.objects.create(
            provider=pending,
            category=self.photography,
            name="خدمة مخفية",
            description="وصف",
            base_price=Decimal("500.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            details={},
            status=Service.Status.PUBLISHED,
        )
        response = self.client.get("/services/")
        self.assertEqual(self.names(response), ["خدمة ظاهرة"])

    def test_filter_by_category(self):
        self.make_service("تصوير", category=self.photography)
        self.make_service("ضيافة", category=self.catering)
        response = self.client.get("/services/", {"category": "catering"})
        self.assertEqual(self.names(response), ["ضيافة"])

    def test_filter_by_city(self):
        self.make_service("في الرياض", city="الرياض")
        self.make_service("في جدة", city="جدة")
        response = self.client.get("/services/", {"city": "جدة"})
        self.assertEqual(self.names(response), ["في جدة"])

    def test_filter_by_price_range(self):
        self.make_service("رخيصة", price="100.00")
        self.make_service("متوسطة", price="500.00")
        self.make_service("غالية", price="5000.00")
        response = self.client.get("/services/", {"min_price": "200", "max_price": "1000"})
        self.assertEqual(self.names(response), ["متوسطة"])

    def test_search_by_name(self):
        self.make_service("تصوير زفاف")
        self.make_service("قهوة وضيافة")
        response = self.client.get("/services/", {"q": "زفاف"})
        self.assertEqual(self.names(response), ["تصوير زفاف"])

    def test_sort_by_price_ascending(self):
        self.make_service("ب", price="900.00")
        self.make_service("أ", price="100.00")
        response = self.client.get("/services/", {"sort": "price_asc"})
        self.assertEqual(self.names(response), ["أ", "ب"])

    def test_sort_by_price_descending(self):
        self.make_service("ب", price="900.00")
        self.make_service("أ", price="100.00")
        response = self.client.get("/services/", {"sort": "price_desc"})
        self.assertEqual(self.names(response), ["ب", "أ"])

    def test_invalid_price_range_shows_form_errors(self):
        self.make_service("خدمة")
        response = self.client.get("/services/", {"min_price": "500", "max_price": "100"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)

    def test_pagination_second_page(self):
        for number in range(13):
            self.make_service(f"خدمة {number}")
        first = self.client.get("/services/")
        second = self.client.get("/services/", {"page": 2})
        self.assertEqual(len(first.context["page_obj"]), 12)
        self.assertEqual(len(second.context["page_obj"]), 1)

    def test_empty_state_message(self):
        response = self.client.get("/services/", {"q": "ما-له-وجود"})
        self.assertContains(response, "ما لقينا خدمات مطابقة")