import os
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from .forms import BusinessProfileForm

User = get_user_model()

PRIVATE_URLS = [
    "providers:dashboard",
    "providers:profile",
    "providers:profile_edit",
    "providers:bookings",
    "providers:calendar",
    "providers:analytics",
    "providers:services",
]


def make_user(username, role):
    return User.objects.create_user(
        username=username, password="Pass12345!x", role=role
    )


def make_image(name="logo.png", size=(10, 10)):
    buffer = BytesIO()
    Image.new("RGB", size, "white").save(buffer, "PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


def valid_data(**overrides):
    data = {
        "business_name": "قاعة الريان",
        "description": "قاعة مناسبات",
        "city": "الرياض",
        "address": "حي النخيل، شارع الأمير",
        "coverage_radius_km": 25,
        "phone": "0512345678",
    }
    data.update(overrides)
    return data


class AccessControlTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.provider = make_user("provider1", User.Role.PROVIDER)
        cls.customer = make_user("customer1", User.Role.CUSTOMER)

    def test_anonymous_is_redirected(self):
        for name in PRIVATE_URLS:
            with self.subTest(url=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 302)

    def test_customer_is_forbidden(self):
        self.client.force_login(self.customer)
        for name in PRIVATE_URLS:
            with self.subTest(url=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 403)

    def test_provider_can_open_pages(self):
        self.client.force_login(self.provider)
        for name in PRIVATE_URLS:
            with self.subTest(url=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)


class BusinessProfileFormTests(TestCase):
    def test_valid_data(self):
        form = BusinessProfileForm(valid_data(), {"logo": make_image()})
        self.assertTrue(form.is_valid(), form.errors)

    def test_required_fields(self):
        form = BusinessProfileForm({})
        self.assertFalse(form.is_valid())
        for field in ["business_name", "description", "city",
                      "address", "coverage_radius_km", "phone"]:
            self.assertIn(field, form.errors)

    def test_phone_formats(self):
        for phone in ["0512345678", "+966512345678", "051 234 5678"]:
            with self.subTest(phone=phone):
                form = BusinessProfileForm(valid_data(phone=phone))
                self.assertTrue(form.is_valid(), form.errors)
        form = BusinessProfileForm(valid_data(phone="051 234 5678"))
        form.is_valid()
        self.assertEqual(form.cleaned_data["phone"], "0512345678")

    def test_invalid_phone(self):
        for phone in ["123", "0412345678", "05123"]:
            with self.subTest(phone=phone):
                form = BusinessProfileForm(valid_data(phone=phone))
                self.assertIn("phone", form.errors)

    def test_fake_image_rejected(self):
        fake = SimpleUploadedFile("fake.png", b"not an image",
                                  content_type="image/png")
        form = BusinessProfileForm(valid_data(), {"logo": fake})
        self.assertIn("logo", form.errors)

    def test_wrong_extension_rejected(self):
        form = BusinessProfileForm(
            valid_data(), {"logo": make_image(name="logo.gif")}
        )
        self.assertIn("logo", form.errors)

    def test_large_image_rejected(self):
        raw = Image.frombytes("RGB", (1200, 1200), os.urandom(1200 * 1200 * 3))
        buffer = BytesIO()
        raw.save(buffer, "PNG")
        big = SimpleUploadedFile("big.png", buffer.getvalue(),
                                 content_type="image/png")
        form = BusinessProfileForm(valid_data(), {"cover": big})
        self.assertIn("cover", form.errors)

    def test_social_links_hosts(self):
        bad = BusinessProfileForm(valid_data(instagram="https://example.com/x"))
        self.assertIn("instagram", bad.errors)
        good = BusinessProfileForm(
            valid_data(instagram="https://instagram.com/yemnak")
        )
        self.assertTrue(good.is_valid(), good.errors)


class ProfileEditViewTests(TestCase):
    def setUp(self):
        self.client.force_login(make_user("provider2", User.Role.PROVIDER))
        self.url = reverse("providers:profile_edit")

    def test_invalid_post_shows_errors(self):
        response = self.client.post(self.url, {})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)

    def test_valid_post_does_not_claim_saved(self):
        response = self.client.post(self.url, valid_data(), follow=True)
        self.assertEqual(response.status_code, 200)
        texts = [str(m) for m in response.context["messages"]]
        self.assertTrue(any("سيتم تفعيل الحفظ" in t for t in texts))


from types import SimpleNamespace

from django.contrib.auth.models import AnonymousUser
from django.template.loader import render_to_string
from django.test import RequestFactory


def _render_public(**overrides):
    provider = SimpleNamespace(
        business_name="قاعة الريان",
        description="قاعة مناسبات",
        logo=None,
        cover=None,
        city="الرياض",
        address="حي النخيل شارع سري 123",
        phone="0512345678",
        public_email="info@example.com",
        instagram="",
        x_url="",
        website="",
        coverage_radius_km=25,
        verification_status="verified",
    )
    for key, value in overrides.items():
        setattr(provider, key, value)
    request = RequestFactory().get("/")
    request.user = AnonymousUser()
    return render_to_string(
        "providers/public_profile.html",
        {"provider": provider, "services": [], "rating": None},
        request=request,
    )


class PublicProfileTests(TestCase):
    def test_route_is_404_until_models_exist(self):
        url = reverse("providers:public_profile", args=[1])
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_shows_public_information(self):
        html = _render_public()
        self.assertIn("قاعة الريان", html)
        self.assertIn("الرياض", html)
        self.assertIn("info@example.com", html)
        self.assertIn("مزوّد موثّق", html)

    def test_hides_private_information(self):
        html = _render_public()
        self.assertNotIn("0512345678", html)
        self.assertNotIn("حي النخيل شارع سري 123", html)

    def test_unverified_has_no_badge(self):
        self.assertNotIn("مزوّد موثّق", _render_public(verification_status="unverified"))

    def test_empty_services_and_reviews(self):
        html = _render_public()
        self.assertIn("لا توجد خدمات منشورة", html)
        self.assertIn("لا توجد تقييمات بعد", html)


from django.db import IntegrityError, transaction

from .models import ProviderProfile


class ProviderProfileModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = make_user("model_provider", User.Role.PROVIDER)

    def test_defaults(self):
        profile = ProviderProfile.objects.create(
            user=self.user, business_name="قاعة الريان"
        )
        self.assertEqual(profile.status, ProviderProfile.Status.ACTIVE)
        self.assertEqual(
            profile.verification_status, ProviderProfile.Verification.PENDING
        )
        self.assertFalse(profile.is_approved)
        self.assertEqual(str(profile), "قاعة الريان")
        self.assertEqual(self.user.provider_profile, profile)

    def test_one_profile_per_user(self):
        ProviderProfile.objects.create(user=self.user, business_name="أ")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProviderProfile.objects.create(user=self.user, business_name="ب")

    def test_completion_percent_uses_real_data(self):
        profile = ProviderProfile(user=self.user, business_name="قاعة الريان")
        self.assertEqual(profile.completion_percent, 12)  # 1 من 8
        profile.city = "الرياض"
        profile.address = "حي النخيل"
        profile.phone = "0512345678"
        profile.description = "قاعة مناسبات"
        self.assertEqual(profile.completion_percent, 62)  # 5 من 8

    def test_is_approved_requires_active_and_approved(self):
        profile = ProviderProfile(
            user=self.user, business_name="أ",
            verification_status=ProviderProfile.Verification.APPROVED,
        )
        self.assertTrue(profile.is_approved)
        profile.status = ProviderProfile.Status.SUSPENDED
        self.assertFalse(profile.is_approved)
