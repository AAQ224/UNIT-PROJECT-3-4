from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase

from apps.providers.models import ProviderProfile

from .models import (
    MAX_IMAGES_PER_SERVICE,
    Category,
    Service,
    ServiceAvailability,
    ServiceImage,
)
from .validators import validate_details

User = get_user_model()

VENUE_SCHEMA = [
    {"name": "max_guests", "label": "الحد الأقصى للضيوف", "kind": "int", "required": True},
    {"name": "parking", "label": "مواقف", "kind": "bool"},
]


def make_provider(username, approved=True, status=ProviderProfile.Status.ACTIVE):
    user = User.objects.create_user(
        username=username, password="Pass12345!x", role=User.Role.PROVIDER
    )
    verification = (
        ProviderProfile.Verification.APPROVED
        if approved
        else ProviderProfile.Verification.PENDING
    )
    return ProviderProfile.objects.create(
        user=user,
        business_name=f"نشاط {username}",
        status=status,
        verification_status=verification,
    )


def make_category(slug="venues", schema=None, **extra):
    return Category.objects.create(
        name=slug,
        slug=slug,
        fields_schema=VENUE_SCHEMA if schema is None else schema,
        **extra,
    )


def make_service(provider, category, **extra):
    data = {
        "name": "قاعة الياسمين",
        "description": "وصف الخدمة",
        "base_price": Decimal("5000"),
        "pricing_unit": Service.PricingUnit.PER_EVENT,
        "details": {"max_guests": 300},
    }
    data.update(extra)
    return Service.objects.create(provider=provider, category=category, **data)


class ServiceModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.provider = make_provider("svc_model_provider")
        cls.category = make_category()

    def test_defaults(self):
        service = make_service(self.provider, self.category)
        self.assertEqual(service.status, Service.Status.DRAFT)
        self.assertEqual(service.features, [])
        self.assertEqual(str(service), "قاعة الياسمين")

    def test_price_is_decimal(self):
        service = make_service(
            self.provider, self.category, base_price=Decimal("1234.50")
        )
        service.refresh_from_db()
        self.assertIsInstance(service.base_price, Decimal)
        self.assertEqual(service.base_price, Decimal("1234.50"))

    def test_unique_name_per_provider(self):
        make_service(self.provider, self.category)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                make_service(self.provider, self.category)
        other = make_provider("svc_other_provider")
        make_service(other, self.category)  # نفس الاسم لمزوّد آخر مسموح

    def test_negative_price_rejected(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                make_service(self.provider, self.category, base_price=Decimal("-1"))
        service = Service(
            provider=self.provider,
            category=self.category,
            name="س",
            description="د",
            base_price=Decimal("-1"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
        )
        with self.assertRaises(ValidationError):
            service.full_clean()

    def test_category_is_protected(self):
        make_service(self.provider, self.category)
        with self.assertRaises(ProtectedError):
            self.category.delete()

    def test_draft_may_miss_required_details(self):
        service = make_service(self.provider, self.category, details={})
        service.full_clean()

    def test_published_requires_required_details(self):
        service = make_service(
            self.provider,
            self.category,
            details={},
            status=Service.Status.PUBLISHED,
        )
        with self.assertRaises(ValidationError) as ctx:
            service.full_clean()
        self.assertIn("details", ctx.exception.message_dict)

    def test_unknown_and_wrong_type_details_rejected(self):
        bad_details = [
            {"max_guests": 10, "hack": 1},
            {"max_guests": "abc"},
            {"max_guests": True},
            {"max_guests": 0},
            {"max_guests": 10, "parking": "yes"},
        ]
        for index, details in enumerate(bad_details):
            with self.subTest(details=details):
                service = make_service(
                    self.provider,
                    self.category,
                    details=details,
                    name=f"خدمة رقم {index}",
                )
                with self.assertRaises(ValidationError):
                    service.full_clean()

    def test_valid_published_service(self):
        service = make_service(
            self.provider,
            self.category,
            status=Service.Status.PUBLISHED,
            details={"max_guests": 300, "parking": True},
        )
        service.full_clean()

    def test_features_validation(self):
        too_many = make_service(
            self.provider,
            self.category,
            name="أ",
            features=[f"م{i}" for i in range(11)],
        )
        with self.assertRaises(ValidationError):
            too_many.full_clean()
        not_list = make_service(
            self.provider, self.category, name="ب", features="نص"
        )
        with self.assertRaises(ValidationError):
            not_list.full_clean()


class ValidateDetailsTests(TestCase):
    def test_required_only_enforced_when_complete(self):
        validate_details(VENUE_SCHEMA, {})
        with self.assertRaises(ValidationError):
            validate_details(VENUE_SCHEMA, {}, require_complete=True)

    def test_numbers_and_text_limits(self):
        schema = [
            {"name": "hours", "label": "الساعات", "kind": "decimal"},
            {"name": "menu", "label": "القائمة", "kind": "text"},
        ]
        validate_details(schema, {"hours": 2.5, "menu": "وجبات"})
        with self.assertRaises(ValidationError):
            validate_details(schema, {"hours": -1})
        with self.assertRaises(ValidationError):
            validate_details(schema, {"menu": "ن" * 301})


class ServiceVisibilityTests(TestCase):
    def test_only_public_services_are_listed(self):
        category = make_category()
        approved = make_provider("vis_approved")
        pending = make_provider("vis_pending", approved=False)
        suspended = make_provider(
            "vis_suspended", status=ProviderProfile.Status.SUSPENDED
        )
        hidden_category = make_category("hidden", is_active=False)
        published = Service.Status.PUBLISHED

        make_service(approved, category, name="ظاهرة", status=published)
        make_service(approved, category, name="مسودة")
        make_service(approved, category, name="مؤرشفة", status=Service.Status.ARCHIVED)
        make_service(pending, category, name="مزوّد غير معتمد", status=published)
        make_service(suspended, category, name="مزوّد موقوف", status=published)
        make_service(
            approved, hidden_category, name="فئة معطّلة", status=published, details={}
        )

        self.assertEqual(
            list(Service.objects.public().values_list("name", flat=True)),
            ["ظاهرة"],
        )

    def test_for_provider_isolation(self):
        category = make_category()
        first = make_provider("iso_first")
        second = make_provider("iso_second")
        make_service(first, category, name="خاصة بالأول")
        make_service(second, category, name="خاصة بالثاني")
        self.assertEqual(
            list(Service.objects.for_provider(first).values_list("name", flat=True)),
            ["خاصة بالأول"],
        )


class ServiceImageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        provider = make_provider("img_provider")
        category = make_category()
        cls.service = make_service(provider, category)
        cls.other = make_service(provider, category, name="خدمة ثانية")

    def test_one_cover_per_service(self):
        ServiceImage.objects.create(
            service=self.service, image="services/images/a.png", is_cover=True
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ServiceImage.objects.create(
                    service=self.service, image="services/images/b.png", is_cover=True
                )

    def test_cover_allowed_on_other_service_and_many_non_covers(self):
        ServiceImage.objects.create(
            service=self.service, image="services/images/a.png", is_cover=True
        )
        ServiceImage.objects.create(
            service=self.other, image="services/images/b.png", is_cover=True
        )
        ServiceImage.objects.create(service=self.service, image="services/images/c.png")
        ServiceImage.objects.create(service=self.service, image="services/images/d.png")
        self.assertEqual(self.service.images.count(), 3)

    def test_max_images(self):
        for index in range(MAX_IMAGES_PER_SERVICE):
            ServiceImage.objects.create(
                service=self.service, image=f"services/images/{index}.png"
            )
        extra = ServiceImage(service=self.service, image="services/images/extra.png")
        with self.assertRaises(ValidationError):
            extra.full_clean()

    def test_cover_image_property(self):
        self.assertIsNone(self.service.cover_image)
        first = ServiceImage.objects.create(
            service=self.service, image="services/images/a.png"
        )
        self.assertEqual(self.service.cover_image, first)
        cover = ServiceImage.objects.create(
            service=self.service, image="services/images/b.png", is_cover=True
        )
        self.assertEqual(self.service.cover_image, cover)


class ServiceAvailabilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        provider = make_provider("av_provider")
        category = make_category()
        cls.service = make_service(provider, category)
        cls.other = make_service(provider, category, name="خدمة ثانية")

    def test_unique_per_service_and_date(self):
        day = date(2026, 12, 20)
        ServiceAvailability.objects.create(
            service=self.service, date=day, state=ServiceAvailability.State.BLOCKED
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ServiceAvailability.objects.create(
                    service=self.service,
                    date=day,
                    state=ServiceAvailability.State.AVAILABLE,
                )
        ServiceAvailability.objects.create(
            service=self.other, date=day, state=ServiceAvailability.State.BLOCKED
        )

    def test_invalid_state_rejected(self):
        row = ServiceAvailability(
            service=self.service, date=date(2026, 12, 21), state="booked"
        )
        with self.assertRaises(ValidationError):
            row.full_clean()
