import tempfile
from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.datastructures import MultiValueDict
from PIL import Image

from apps.providers.models import ProviderProfile

from .models import Category, Service, ServiceImage
from .provider_forms import ServiceForm

User = get_user_model()
PASSWORD = "Pass12345!x"
Verification = ProviderProfile.Verification


def make_provider(username, approved=True):
    user = User.objects.create_user(
        username=username, password=PASSWORD, role=User.Role.PROVIDER
    )
    profile = ProviderProfile.objects.create(
        user=user,
        business_name=f"نشاط {username}",
        verification_status=(
            Verification.APPROVED if approved else Verification.PENDING
        ),
    )
    return user, profile


def png(name="a.png"):
    buffer = BytesIO()
    Image.new("RGB", (10, 10), "white").save(buffer, "PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


def post_data(category="wedding-halls", **extra):
    data = {
        "name": "قاعة الياسمين",
        "category": category,
        "description": "قاعة مناسبات فاخرة",
        "base_price": "5000",
        "pricing_unit": "per_event",
        "status": "draft",
        "wedding-halls__max_guests": "300",
    }
    data.update(extra)
    return data


def add_service(profile, name="خدمة", category="wedding-halls", **extra):
    data = {
        "description": "وصف",
        "base_price": Decimal("100"),
        "pricing_unit": Service.PricingUnit.PER_EVENT,
        "details": {"max_guests": 100},
    }
    data.update(extra)
    return Service.objects.create(
        provider=profile,
        category=Category.objects.get(slug=category),
        name=name,
        **data,
    )


class TempMediaMixin:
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


class ServiceFormTests(TempMediaMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        _, cls.profile = make_provider("form_owner")
        _, cls.pending = make_provider("form_pending", approved=False)

    def build(self, data, files=None, profile=None, instance=None):
        return ServiceForm(
            data, files, provider=profile or self.profile, instance=instance
        )

    def test_valid_draft_saves_details(self):
        form = self.build(post_data())
        self.assertTrue(form.is_valid(), form.errors)
        service = form.save()
        self.assertEqual(service.provider, self.profile)
        self.assertEqual(service.status, Service.Status.DRAFT)
        self.assertEqual(service.details["max_guests"], 300)

    def test_draft_may_skip_required_details(self):
        form = self.build(post_data(category="photography"))
        self.assertTrue(form.is_valid(), form.errors)

    def test_publish_requires_category_details(self):
        form = self.build(post_data(category="photography", status="published"))
        self.assertFalse(form.is_valid())
        for key in ("duration_hours", "photographers_count", "deliverables"):
            self.assertIn(f"photography__{key}", form.errors)

    def test_unapproved_provider_cannot_publish(self):
        form = self.build(post_data(status="published"), profile=self.pending)
        self.assertFalse(form.is_valid())
        self.assertIn("status", form.errors)

    def test_approved_provider_can_publish(self):
        form = self.build(post_data(status="published"))
        self.assertTrue(form.is_valid(), form.errors)
        service = form.save()
        self.assertTrue(Service.objects.public().filter(pk=service.pk).exists())

    def test_other_category_fields_are_ignored(self):
        form = self.build(post_data(**{"photography__duration_hours": "-5"}))
        self.assertTrue(form.is_valid(), form.errors)
        service = form.save()
        self.assertNotIn("duration_hours", service.details)

    def test_decimal_detail_is_stored_as_number(self):
        data = post_data(
            category="photography",
            **{
                "photography__duration_hours": "2.5",
                "photography__photographers_count": "2",
                "photography__deliverables": "300 صورة",
            },
        )
        form = self.build(data)
        self.assertTrue(form.is_valid(), form.errors)
        service = form.save()
        service.refresh_from_db()
        self.assertEqual(service.details["duration_hours"], 2.5)
        self.assertIsInstance(service.details["duration_hours"], float)

    def test_duplicate_name_rejected_per_provider_only(self):
        add_service(self.profile, name="قاعة الياسمين")
        self.assertIn("name", self.build(post_data()).errors)
        self.assertTrue(self.build(post_data(), profile=self.pending).is_valid())

    def test_invalid_price_and_category(self):
        self.assertIn("base_price", self.build(post_data(base_price="-1")).errors)
        self.assertIn("category", self.build(post_data(category="hack")).errors)

    def test_inactive_category_rejected(self):
        Category.objects.filter(slug="catering").update(is_active=False)
        self.assertIn("category", self.build(post_data(category="catering")).errors)

    def test_features_are_cleaned_and_limited(self):
        form = self.build(post_data(features="موقف\n\n  مكيف  \n"))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["features"], ["موقف", "مكيف"])
        many = self.build(post_data(features="\n".join(f"م{i}" for i in range(11))))
        self.assertIn("features", many.errors)

    def test_fake_image_rejected(self):
        fake = SimpleUploadedFile("x.png", b"not an image", content_type="image/png")
        form = self.build(post_data(), MultiValueDict({"images": [fake]}))
        self.assertIn("images", form.errors)

    def test_images_saved_and_first_is_cover(self):
        files = MultiValueDict({"images": [png("a.png"), png("b.png")]})
        form = self.build(post_data(), files)
        self.assertTrue(form.is_valid(), form.errors)
        service = form.save()
        self.assertEqual(service.images.count(), 2)
        self.assertEqual(service.images.filter(is_cover=True).count(), 1)

    def test_image_limit_counts_existing_images(self):
        service = add_service(self.profile)
        for index in range(5):
            ServiceImage.objects.create(
                service=service, image=f"services/images/{index}.png"
            )
        files = MultiValueDict({"images": [png("x.png"), png("y.png")]})
        form = self.build(post_data(), files, instance=service)
        self.assertIn("images", form.errors)

    def test_edit_form_is_prefilled(self):
        service = add_service(self.profile, name="خدمتي")
        form = self.build(None, instance=service)
        self.assertEqual(form["name"].value(), "خدمتي")
        self.assertEqual(form["wedding-halls__max_guests"].value(), 100)


class ServiceViewsTests(TempMediaMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner, cls.owner_profile = make_provider("view_owner")
        cls.other, cls.other_profile = make_provider("view_other")
        cls.pending, cls.pending_profile = make_provider("view_pending", approved=False)
        cls.customer = User.objects.create_user(
            username="view_customer", password=PASSWORD, role=User.Role.CUSTOMER
        )
        cls.no_profile = User.objects.create_user(
            username="view_noprofile", password=PASSWORD, role=User.Role.PROVIDER
        )
        cls.list_url = reverse("providers:services")
        cls.create_url = reverse("providers:service_create")

    def names(self, **params):
        response = self.client.get(self.list_url, params)
        self.assertEqual(response.status_code, 200)
        return [service.name for service in response.context["page_obj"]]

    def test_access_rules(self):
        urls = [
            self.list_url,
            self.create_url,
            reverse("providers:service_edit", args=[1]),
        ]
        for url in urls:
            with self.subTest(url=url, who="anonymous"):
                self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.customer)
        for url in urls:
            with self.subTest(url=url, who="customer"):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_provider_without_profile_is_sent_to_create_profile(self):
        self.client.force_login(self.no_profile)
        response = self.client.get(self.create_url)
        self.assertRedirects(response, reverse("providers:profile_edit"))

    def test_create_form_lists_categories_from_database(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.create_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["form"].category_sections), 9)
        self.assertContains(response, "قاعات الأفراح")

    def test_create_saves_draft_and_redirects(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.create_url, post_data())
        self.assertRedirects(response, self.list_url)
        service = Service.objects.get(name="قاعة الياسمين")
        self.assertEqual(service.provider, self.owner_profile)
        self.assertEqual(service.status, Service.Status.DRAFT)

    def test_cannot_assign_service_to_another_provider(self):
        self.client.force_login(self.owner)
        self.client.post(self.create_url, post_data(provider=self.other_profile.pk))
        service = Service.objects.get(name="قاعة الياسمين")
        self.assertEqual(service.provider, self.owner_profile)

    def test_unapproved_provider_cannot_publish(self):
        self.client.force_login(self.pending)
        response = self.client.post(self.create_url, post_data(status="published"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("status", response.context["form"].errors)
        self.assertEqual(Service.objects.count(), 0)

    def test_invalid_post_shows_errors(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.create_url, {})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)

    def test_list_shows_only_own_services(self):
        add_service(self.owner_profile, "خدمتي")
        add_service(self.other_profile, "خدمة غيري")
        self.client.force_login(self.owner)
        response = self.client.get(self.list_url)
        self.assertContains(response, "خدمتي")
        self.assertNotContains(response, "خدمة غيري")

    def test_empty_state(self):
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(self.list_url), "لا توجد خدمات بعد")

    def test_edit_other_providers_service_is_404(self):
        service = add_service(self.other_profile, "خدمة غيري")
        url = reverse("providers:service_edit", args=[service.pk])
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, post_data(name="تعديل")).status_code, 404)
        service.refresh_from_db()
        self.assertEqual(service.name, "خدمة غيري")

    def test_edit_updates_own_service(self):
        service = add_service(self.owner_profile, "قديمة")
        url = reverse("providers:service_edit", args=[service.pk])
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(url), "قديمة")
        response = self.client.post(url, post_data(name="جديدة"))
        self.assertRedirects(response, self.list_url)
        service.refresh_from_db()
        self.assertEqual(service.name, "جديدة")
        self.assertEqual(service.provider, self.owner_profile)

    def test_list_filters_and_sorting(self):
        add_service(self.owner_profile, "قاعة ألف", base_price=Decimal("100"))
        add_service(
            self.owner_profile, "تصوير باء", category="photography",
            base_price=Decimal("300"), status=Service.Status.PUBLISHED, details={},
        )
        self.client.force_login(self.owner)
        self.assertEqual(self.names(q="باء"), ["تصوير باء"])
        self.assertEqual(self.names(category="photography"), ["تصوير باء"])
        self.assertEqual(self.names(status="published"), ["تصوير باء"])
        self.assertEqual(self.names(sort="price_desc"), ["تصوير باء", "قاعة ألف"])
        self.assertEqual(self.names(sort="price_asc"), ["قاعة ألف", "تصوير باء"])
        response = self.client.get(self.list_url, {"q": "لا يوجد"})
        self.assertContains(response, "لا توجد نتائج مطابقة")

    def test_pagination(self):
        for index in range(13):
            add_service(self.owner_profile, f"خدمة {index}")
        self.client.force_login(self.owner)
        first = self.client.get(self.list_url)
        self.assertEqual(len(first.context["page_obj"]), 12)
        self.assertEqual(first.context["paginator"].num_pages, 2)
        self.assertEqual(len(self.client.get(self.list_url, {"page": 2}).context["page_obj"]), 1)
        self.assertEqual(self.client.get(self.list_url, {"page": "abc"}).context["page_obj"].number, 1)

    def test_invalid_filters_are_ignored(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.list_url, {"category": "hack", "sort": "zzz"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "غير صالحة")
