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


@override_settings(ROOT_URLCONF="apps.main.test_public_capacity")
class ServiceCapacityFilterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        provider_user = User.objects.create_user(
            username="cap_provider",
            password="Pass12345!",
            role="provider",
        )
        cls.provider = ProviderProfile.objects.create(
            user=provider_user,
            business_name="مزود السعة",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=ProviderProfile.Verification.APPROVED,
        )
        cls.catering = Category.objects.get(slug="catering")
        cls.hall = Category.objects.get(slug="wedding-halls")

    def make_service(self, name, category=None, capacity=None, details=None):
        return Service.objects.create(
            provider=self.provider,
            category=category or self.catering,
            name=name,
            description="وصف",
            base_price=Decimal("1000.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            capacity=capacity,
            details=details or {},
            status=Service.Status.PUBLISHED,
        )

    def names(self, guests):
        response = self.client.get("/services/", {"guests": guests})
        self.assertEqual(response.status_code, 200)
        return [service.name for service in response.context["page_obj"]]

    def test_capacity_field_excludes_small_service_in_any_category(self):
        self.make_service("صغيرة", capacity=50)
        self.assertEqual(self.names(100), [])

    def test_capacity_field_keeps_large_enough_service(self):
        self.make_service("كافية", capacity=150)
        self.assertEqual(self.names(100), ["كافية"])

    def test_capacity_equal_to_guests_is_kept(self):
        self.make_service("مطابقة", capacity=100)
        self.assertEqual(self.names(100), ["مطابقة"])

    def test_legacy_max_guests_excludes_small_service(self):
        self.make_service(
            "قاعة قديمة صغيرة", category=self.hall, details={"max_guests": 50}
        )
        self.assertEqual(self.names(100), [])

    def test_legacy_max_guests_keeps_large_enough_service(self):
        self.make_service(
            "قاعة قديمة كبيرة", category=self.hall, details={"max_guests": 300}
        )
        self.assertEqual(self.names(100), ["قاعة قديمة كبيرة"])

    def test_service_without_capacity_is_kept(self):
        self.make_service("بدون سعة")
        self.assertEqual(self.names(100), ["بدون سعة"])

    def test_capacity_field_has_priority_over_max_guests(self):
        self.make_service(
            "الأولوية للسعة", capacity=200, details={"max_guests": 50}
        )
        self.assertEqual(self.names(100), ["الأولوية للسعة"])

    def test_zero_capacity_falls_back_to_max_guests(self):
        self.make_service(
            "سعة صفر كافية", capacity=0, details={"max_guests": 200}
        )
        self.make_service(
            "سعة صفر صغيرة", capacity=0, details={"max_guests": 50}
        )
        self.assertEqual(self.names(100), ["سعة صفر كافية"])

    def test_without_guests_filter_all_are_shown(self):
        self.make_service("صغيرة", capacity=50)
        self.make_service("قديمة", details={"max_guests": 50})
        response = self.client.get("/services/")
        self.assertEqual(len(response.context["page_obj"]), 2)