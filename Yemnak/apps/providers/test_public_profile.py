from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.services.models import Category, Service

from .models import ProviderProfile

User = get_user_model()
Verification = ProviderProfile.Verification
Status = ProviderProfile.Status


def make_profile(username, verification=Verification.APPROVED, status=Status.ACTIVE, **extra):
    user = User.objects.create_user(
        username=username, password="Pass12345!x", role=User.Role.PROVIDER
    )
    data = {
        "business_name": f"نشاط {username}",
        "description": "قاعة مناسبات",
        "city": "الرياض",
        "address": "حي سري شارع الأمير 123",
        "phone": "0512345678",
        "public_email": "info@example.com",
        "instagram": "https://instagram.com/yemnak",
    }
    data.update(extra)
    return ProviderProfile.objects.create(
        user=user, verification_status=verification, status=status, **data
    )


def make_service(profile, name, status=Service.Status.PUBLISHED, category="wedding-halls"):
    return Service.objects.create(
        provider=profile,
        category=Category.objects.get(slug=category),
        name=name,
        description="وصف",
        base_price=Decimal("1500"),
        pricing_unit=Service.PricingUnit.PER_EVENT,
        status=status,
        details={"max_guests": 100},
    )


def page(pk):
    return reverse("providers:public_profile", args=[pk])


class PublicProfilePageTests(TestCase):
    def test_anonymous_sees_approved_active_provider(self):
        profile = make_profile("pub_ok")
        response = self.client.get(page(profile.pk))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "نشاط pub_ok")
        self.assertContains(response, "الرياض")
        self.assertContains(response, "info@example.com")
        self.assertContains(response, "https://instagram.com/yemnak")
        self.assertContains(response, "مزوّد موثّق")

    def test_private_data_is_not_exposed(self):
        profile = make_profile("pub_private")
        response = self.client.get(page(profile.pk))
        self.assertNotContains(response, "0512345678")
        self.assertNotContains(response, "حي سري شارع الأمير 123")

    def test_hidden_unless_approved_and_active(self):
        cases = [
            ("pub_pending", Verification.PENDING, Status.ACTIVE),
            ("pub_rejected", Verification.REJECTED, Status.ACTIVE),
            ("pub_suspended", Verification.APPROVED, Status.SUSPENDED),
        ]
        for username, verification, status in cases:
            with self.subTest(username=username):
                profile = make_profile(username, verification, status)
                self.assertEqual(self.client.get(page(profile.pk)).status_code, 404)

    def test_unknown_provider_is_404(self):
        self.assertEqual(self.client.get(page(999999)).status_code, 404)

    def test_only_published_services_are_listed(self):
        profile = make_profile("pub_services")
        make_service(profile, "خدمة منشورة")
        make_service(profile, "خدمة مسودة", Service.Status.DRAFT)
        make_service(profile, "خدمة مؤرشفة", Service.Status.ARCHIVED)
        response = self.client.get(page(profile.pk))
        self.assertContains(response, "خدمة منشورة")
        self.assertNotContains(response, "خدمة مسودة")
        self.assertNotContains(response, "خدمة مؤرشفة")
        self.assertContains(response, "1500")

    def test_other_providers_services_are_not_listed(self):
        first = make_profile("pub_first")
        second = make_profile("pub_second")
        make_service(first, "خدمة الأول")
        make_service(second, "خدمة الثاني")
        response = self.client.get(page(first.pk))
        self.assertContains(response, "خدمة الأول")
        self.assertNotContains(response, "خدمة الثاني")

    def test_service_in_inactive_category_is_hidden(self):
        profile = make_profile("pub_category")
        make_service(profile, "خدمة التصوير", category="photography")
        Category.objects.filter(slug="photography").update(is_active=False)
        response = self.client.get(page(profile.pk))
        self.assertNotContains(response, "خدمة التصوير")

    def test_empty_states(self):
        profile = make_profile("pub_empty")
        response = self.client.get(page(profile.pk))
        self.assertContains(response, "لا توجد خدمات منشورة")
        self.assertContains(response, "لا توجد تقييمات بعد")
