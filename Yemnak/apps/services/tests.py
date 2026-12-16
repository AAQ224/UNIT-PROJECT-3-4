from django.test import TestCase

# Create your tests here.


from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class ProviderServiceListTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.provider = User.objects.create_user(
            username="svc_provider", password="Pass12345!x",
            role=User.Role.PROVIDER,
        )
        cls.customer = User.objects.create_user(
            username="svc_customer", password="Pass12345!x",
            role=User.Role.CUSTOMER,
        )
        cls.url = reverse("providers:services")

    def test_anonymous_is_redirected(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_customer_is_forbidden(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_provider_sees_empty_state(self):
        self.client.force_login(self.provider)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "لا توجد خدمات بعد")

    def test_search_with_no_results(self):
        self.client.force_login(self.provider)
        response = self.client.get(self.url, {"q": "قاعة"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "لا توجد نتائج مطابقة")

    def test_invalid_filter_is_ignored(self):
        self.client.force_login(self.provider)
        response = self.client.get(self.url, {"category": "hack", "page": "abc"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "غير صالحة")


from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils.datastructures import MultiValueDict
from PIL import Image

from .provider_forms import ServiceForm


def _image(name="a.png"):
    buffer = BytesIO()
    Image.new("RGB", (10, 10), "white").save(buffer, "PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


def _service_data(**extra):
    data = {
        "name": "قاعة الياسمين",
        "category": "venues",
        "description": "قاعة مناسبات فاخرة",
        "base_price": "5000",
        "pricing_unit": "per_event",
        "status": "draft",
        "venues__max_guests": "300",
    }
    data.update(extra)
    return data


class ServiceFormTests(TestCase):
    def test_valid_venue(self):
        form = ServiceForm(_service_data())
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.get_details()["max_guests"], 300)

    def test_selected_category_required_field(self):
        data = _service_data()
        del data["venues__max_guests"]
        form = ServiceForm(data)
        self.assertFalse(form.is_valid())
        self.assertIn("venues__max_guests", form.errors)

    def test_other_category_fields_are_ignored(self):
        form = ServiceForm(_service_data(photography__duration_hours="-5"))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(
            set(form.get_details()), {"max_guests", "parking", "facilities"}
        )

    def test_photography_requires_its_own_fields(self):
        form = ServiceForm(_service_data(category="photography"))
        self.assertFalse(form.is_valid())
        for key in ("duration_hours", "photographers_count", "deliverables"):
            self.assertIn(f"photography__{key}", form.errors)

    def test_negative_price_rejected(self):
        form = ServiceForm(_service_data(base_price="-1"))
        self.assertIn("base_price", form.errors)

    def test_invalid_category_rejected(self):
        form = ServiceForm(_service_data(category="hack"))
        self.assertIn("category", form.errors)

    def test_features_are_cleaned(self):
        form = ServiceForm(_service_data(features="موقف\n\n  مكيف  \n"))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["features"], ["موقف", "مكيف"])

    def test_too_many_features(self):
        form = ServiceForm(_service_data(features="\n".join(f"م{i}" for i in range(11))))
        self.assertIn("features", form.errors)

    def test_images_valid_and_limits(self):
        ok = ServiceForm(_service_data(), MultiValueDict({"images": [_image("a.png"), _image("b.png")]}))
        self.assertTrue(ok.is_valid(), ok.errors)
        many = ServiceForm(
            _service_data(),
            MultiValueDict({"images": [_image(f"{i}.png") for i in range(7)]}),
        )
        self.assertIn("images", many.errors)

    def test_fake_image_rejected(self):
        fake = SimpleUploadedFile("x.png", b"not an image", content_type="image/png")
        form = ServiceForm(_service_data(), MultiValueDict({"images": [fake]}))
        self.assertIn("images", form.errors)


class ServiceFormViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.provider = User.objects.create_user(
            username="form_provider", password="Pass12345!x", role=User.Role.PROVIDER
        )
        cls.customer = User.objects.create_user(
            username="form_customer", password="Pass12345!x", role=User.Role.CUSTOMER
        )
        cls.create_url = reverse("providers:service_create")
        cls.edit_url = reverse("providers:service_edit", args=[1])

    def test_anonymous_redirected(self):
        for url in (self.create_url, self.edit_url):
            self.assertEqual(self.client.get(url).status_code, 302)

    def test_customer_forbidden(self):
        self.client.force_login(self.customer)
        for url in (self.create_url, self.edit_url):
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_provider_opens_form(self):
        self.client.force_login(self.provider)
        response = self.client.get(self.create_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "تفاصيل: القاعات والأماكن")

    def test_invalid_post_shows_errors(self):
        self.client.force_login(self.provider)
        response = self.client.post(self.create_url, {})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)

    def test_valid_post_does_not_claim_saved(self):
        self.client.force_login(self.provider)
        response = self.client.post(self.create_url, _service_data(), follow=True)
        texts = [str(m) for m in response.context["messages"]]
        self.assertTrue(any("سيتم تفعيل الحفظ" in t for t in texts))

    def test_edit_is_404_until_models_exist(self):
        self.client.force_login(self.provider)
        self.assertEqual(self.client.get(self.edit_url).status_code, 404)


from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from .models import Category
from .validators import validate_fields_schema


class CategoryModelTests(TestCase):
    def test_defaults_and_str(self):
        category = Category.objects.create(name="القاعات", slug="venues")
        self.assertTrue(category.is_active)
        self.assertEqual(category.fields_schema, [])
        self.assertEqual(str(category), "القاعات")

    def test_slug_is_unique(self):
        Category.objects.create(name="القاعات", slug="venues")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Category.objects.create(name="قاعات أخرى", slug="venues")

    def test_ordering(self):
        Category.objects.create(name="ب", slug="b", order=2)
        Category.objects.create(name="أ", slug="a", order=1)
        self.assertEqual(
            list(Category.objects.filter(slug__in=["a", "b"]).values_list("slug", flat=True)), ["a", "b"]
        )

    def test_valid_schema(self):
        validate_fields_schema([
            {"name": "max_guests", "label": "الحد الأقصى", "kind": "int", "required": True},
            {"name": "parking", "label": "مواقف", "kind": "bool"},
        ])

    def test_invalid_schemas(self):
        bad = [
            "not a list",
            ["not a dict"],
            [{"name": "Max Guests", "label": "x", "kind": "int"}],
            [{"name": "a", "label": "", "kind": "int"}],
            [{"name": "a", "label": "x", "kind": "file"}],
            [{"name": "a", "label": "x", "kind": "int", "required": "yes"}],
            [
                {"name": "a", "label": "x", "kind": "int"},
                {"name": "a", "label": "y", "kind": "text"},
            ],
        ]
        for schema in bad:
            with self.subTest(schema=schema):
                with self.assertRaises(ValidationError):
                    validate_fields_schema(schema)

    def test_model_full_clean_rejects_bad_schema(self):
        category = Category(name="س", slug="s", fields_schema=[{"name": "a"}])
        with self.assertRaises(ValidationError):
            category.full_clean()
