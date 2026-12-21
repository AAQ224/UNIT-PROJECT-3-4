import tempfile
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.services.models import Category, Service

from .models import ProviderProfile

User = get_user_model()


def make_user(username, role=None):
    return User.objects.create_user(
        username=username,
        password="Pass12345!x",
        role=role or User.Role.PROVIDER,
    )


def png(name="logo.png"):
    buffer = BytesIO()
    Image.new("RGB", (10, 10), "white").save(buffer, "PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


def form_data(**overrides):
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


class ProfileSavingTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._media = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls._override = override_settings(MEDIA_ROOT=cls._media.name)
        cls._override.enable()

    @classmethod
    def tearDownClass(cls):
        cls._override.disable()
        cls._media.cleanup()
        super().tearDownClass()

    def setUp(self):
        self.user = make_user("save_provider")
        self.client.force_login(self.user)
        self.url = reverse("providers:profile_edit")

    def test_first_save_creates_pending_profile(self):
        response = self.client.post(self.url, form_data())
        self.assertRedirects(response, reverse("providers:profile"))
        profile = ProviderProfile.objects.get(user=self.user)
        self.assertEqual(profile.business_name, "قاعة الريان")
        self.assertEqual(
            profile.verification_status, ProviderProfile.Verification.PENDING
        )
        self.assertEqual(profile.status, ProviderProfile.Status.ACTIVE)

    def test_cannot_set_status_or_verification(self):
        self.client.post(
            self.url,
            form_data(status="suspended", verification_status="approved"),
        )
        profile = ProviderProfile.objects.get(user=self.user)
        self.assertEqual(profile.status, ProviderProfile.Status.ACTIVE)
        self.assertEqual(
            profile.verification_status, ProviderProfile.Verification.PENDING
        )

    def test_editing_updates_the_same_profile(self):
        self.client.post(self.url, form_data())
        self.client.post(self.url, form_data(business_name="اسم جديد"))
        self.assertEqual(ProviderProfile.objects.filter(user=self.user).count(), 1)
        self.assertEqual(
            ProviderProfile.objects.get(user=self.user).business_name, "اسم جديد"
        )

    def approve(self, submitted=True):
        from django.utils import timezone
        self.client.post(self.url, form_data())
        ProviderProfile.objects.filter(user=self.user).update(
            verification_status=ProviderProfile.Verification.APPROVED,
            verification_submitted_at=timezone.now() if submitted else None,
        )

    def test_non_material_edit_keeps_approval(self):
        self.approve()
        self.client.post(
            self.url, form_data(description="New description", coverage_radius_km=40)
        )
        profile = ProviderProfile.objects.get(user=self.user)
        self.assertEqual(profile.description, "New description")
        self.assertEqual(
            profile.verification_status, ProviderProfile.Verification.APPROVED
        )
        self.assertIsNotNone(profile.verification_submitted_at)

    def test_material_edit_resets_approved_profile(self):
        for field, value in (
            ("business_name", "New Name"),
            ("phone", "0598765432"),
            ("address", "New address 5"),
            ("website", "https://example.com"),
        ):
            with self.subTest(field=field):
                self.approve()
                self.client.post(self.url, form_data(**{field: value}))
                profile = ProviderProfile.objects.get(user=self.user)
                self.assertEqual(
                    profile.verification_status, ProviderProfile.Verification.PENDING
                )
                self.assertIsNone(profile.verification_submitted_at)

    def test_material_edit_clears_submitted_pending(self):
        self.approve()
        ProviderProfile.objects.filter(user=self.user).update(
            verification_status=ProviderProfile.Verification.PENDING
        )
        self.client.post(self.url, form_data(phone="0598765432"))
        profile = ProviderProfile.objects.get(user=self.user)
        self.assertIsNone(profile.verification_submitted_at)

    def test_draft_edit_stays_draft(self):
        self.approve(submitted=False)
        ProviderProfile.objects.filter(user=self.user).update(
            verification_status=ProviderProfile.Verification.PENDING
        )
        self.client.post(self.url, form_data(phone="0598765432"))
        profile = ProviderProfile.objects.get(user=self.user)
        self.assertEqual(
            profile.verification_status, ProviderProfile.Verification.PENDING
        )
        self.assertIsNone(profile.verification_submitted_at)

    def test_invalid_post_saves_nothing(self):
        response = self.client.post(self.url, form_data(phone="123"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("phone", response.context["form"].errors)
        self.assertFalse(ProviderProfile.objects.filter(user=self.user).exists())

    def test_logo_is_saved(self):
        self.client.post(self.url, {**form_data(), "logo": png()})
        profile = ProviderProfile.objects.get(user=self.user)
        self.assertTrue(profile.logo)
        self.assertTrue(profile.logo.name.startswith("providers/logos/"))

    def test_fake_logo_is_rejected(self):
        fake = SimpleUploadedFile("x.png", b"not an image", content_type="image/png")
        response = self.client.post(self.url, {**form_data(), "logo": fake})
        self.assertEqual(response.status_code, 200)
        self.assertIn("logo", response.context["form"].errors)
        self.assertFalse(ProviderProfile.objects.filter(user=self.user).exists())

    def test_form_is_prefilled_when_editing(self):
        self.client.post(self.url, form_data())
        response = self.client.get(self.url)
        self.assertContains(response, "قاعة الريان")


class ProfileOwnershipTests(TestCase):
    def test_user_cannot_modify_another_profile(self):
        owner = make_user("owner_user")
        other = make_user("other_user")
        profile = ProviderProfile.objects.create(user=owner, business_name="الأصلي")

        self.client.force_login(other)
        self.client.post(reverse("providers:profile_edit"), form_data(business_name="مخترق"))

        profile.refresh_from_db()
        self.assertEqual(profile.business_name, "الأصلي")
        self.assertEqual(
            ProviderProfile.objects.get(user=other).business_name, "مخترق"
        )

    def test_customer_cannot_post(self):
        customer = make_user("cust_user", role=User.Role.CUSTOMER)
        self.client.force_login(customer)
        response = self.client.post(reverse("providers:profile_edit"), form_data())
        self.assertEqual(response.status_code, 403)
        self.assertEqual(ProviderProfile.objects.count(), 0)

    def test_anonymous_cannot_post(self):
        response = self.client.post(reverse("providers:profile_edit"), form_data())
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ProviderProfile.objects.count(), 0)


class ProfilePagesTests(TestCase):
    def setUp(self):
        self.user = make_user("pages_provider")
        self.client.force_login(self.user)

    def test_profile_page_without_profile_shows_empty_state(self):
        response = self.client.get(reverse("providers:profile"))
        self.assertContains(response, "لم تنشئ ملفك التجاري بعد")

    def test_profile_page_shows_saved_data(self):
        ProviderProfile.objects.create(
            user=self.user, business_name="قاعة الريان", city="الرياض"
        )
        response = self.client.get(reverse("providers:profile"))
        self.assertContains(response, "قاعة الريان")
        self.assertContains(response, "بانتظار الاعتماد")

    def test_dashboard_without_profile(self):
        response = self.client.get(reverse("providers:dashboard"))
        self.assertContains(response, "لم يتم إنشاء الملف التجاري بعد")
        self.assertIsNone(response.context["stats"][0]["value"])

    def test_dashboard_shows_real_completion(self):
        ProviderProfile.objects.create(
            user=self.user,
            business_name="قاعة الريان",
            description="وصف",
            city="الرياض",
            address="حي النخيل",
        )
        response = self.client.get(reverse("providers:dashboard"))
        self.assertEqual(response.context["completion"], 50)
        self.assertContains(response, "اكتمال الملف 50%")

    def test_dashboard_counts_only_published_services(self):
        profile = ProviderProfile.objects.create(
            user=self.user, business_name="قاعة الريان"
        )
        admin = User.objects.create_superuser(
            username="dashboard_moderator", password="Pass12345!x"
        )
        category = Category.objects.create(name="ت", slug="test-cat", fields_schema=[])
        common = {
            "provider": profile,
            "category": category,
            "description": "د",
            "base_price": 100,
            "pricing_unit": Service.PricingUnit.PER_EVENT,
        }
        published = Service.objects.create(
            name="منشورة", status=Service.Status.PUBLISHED, **common
        )
        Service.objects.create(name="مسودة", **common)
        Service.objects.create(
            name="مؤرشفة", status=Service.Status.ARCHIVED, **common
        )
        Service.objects.create(
            name="موقوفة",
            status=Service.Status.PUBLISHED,
            moderation_status=Service.ModerationStatus.SUSPENDED,
            moderation_reason="Test administrative suspension",
            moderated_at=timezone.now(),
            moderated_by=admin,
            **common,
        )

        def assert_available_count(expected):
            response = self.client.get(reverse("providers:dashboard"))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.context["stats"][0]["value"], expected)

        assert_available_count(0)

        # Populate administrative decision metadata in the test fixture.
        ProviderProfile.objects.filter(pk=profile.pk).update(
            verification_status=ProviderProfile.Verification.APPROVED,
            verification_updated_at=timezone.now(),
            verification_updated_by=admin,
        )
        assert_available_count(1)

        Category.objects.filter(pk=category.pk).update(is_active=False)
        assert_available_count(0)
        Category.objects.filter(pk=category.pk).update(is_active=True)
        assert_available_count(1)

        Service.objects.filter(pk=published.pk).update(
            moderation_status=Service.ModerationStatus.SUSPENDED,
            moderation_reason="Test administrative suspension",
            moderated_at=timezone.now(),
            moderated_by=admin,
        )
        assert_available_count(0)
        Service.objects.filter(pk=published.pk).update(
            moderation_status=Service.ModerationStatus.ACTIVE,
            moderation_reason="Test administrative reactivation",
            moderated_at=timezone.now(),
            moderated_by=admin,
        )
        assert_available_count(1)

        ProviderProfile.objects.filter(pk=profile.pk).update(
            status=ProviderProfile.Status.SUSPENDED,
            suspension_reason="Test provider suspension",
            status_updated_at=timezone.now(),
            status_updated_by=admin,
        )
        assert_available_count(0)
