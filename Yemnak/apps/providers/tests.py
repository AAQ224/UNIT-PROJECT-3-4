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
