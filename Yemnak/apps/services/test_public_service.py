from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.providers.models import ProviderProfile

from .models import Category, Service, ServiceAvailability, ServiceImage
from .test_provider_services import add_service, make_provider

Published = Service.Status.PUBLISHED


def detail_url(pk):
    return reverse("services:detail", args=[pk])


class PublicServiceDetailTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        _, cls.profile = make_provider("pd_owner")

    def make(self, name="قاعة الياسمين", **extra):
        extra.setdefault("status", Published)
        return add_service(self.profile, name, **extra)

    def test_url_name_and_path(self):
        self.assertEqual(detail_url(7), "/services/7/")

    def test_anonymous_sees_published_service(self):
        service = self.make(base_price=Decimal("5000"))
        response = self.client.get(detail_url(service.pk))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "قاعة الياسمين")
        self.assertContains(response, "5000")
        self.assertContains(response, self.profile.business_name)
        self.assertContains(
            response, reverse("providers:public_profile", args=[self.profile.pk])
        )

    def test_draft_and_archived_are_404(self):
        for status in (Service.Status.DRAFT, Service.Status.ARCHIVED):
            with self.subTest(status=status):
                service = self.make(f"خدمة {status}", status=status)
                self.assertEqual(self.client.get(detail_url(service.pk)).status_code, 404)

    def test_unapproved_or_suspended_provider_is_404(self):
        _, pending = make_provider("pd_pending", approved=False)
        _, suspended = make_provider("pd_suspended")
        ProviderProfile.objects.filter(pk=suspended.pk).update(
            status=ProviderProfile.Status.SUSPENDED
        )
        for profile in (pending, suspended):
            with self.subTest(profile=profile.business_name):
                service = add_service(profile, "خدمة مخفية", status=Published)
                self.assertEqual(self.client.get(detail_url(service.pk)).status_code, 404)

    def test_inactive_category_is_404(self):
        service = self.make("خدمة التصوير", category="photography", details={})
        Category.objects.filter(slug="photography").update(is_active=False)
        self.assertEqual(self.client.get(detail_url(service.pk)).status_code, 404)

    def test_unknown_service_is_404(self):
        self.assertEqual(self.client.get(detail_url(999999)).status_code, 404)

    def test_private_location_is_not_exposed(self):
        # Non-venue categories keep their exact place private.
        service = self.make(
            category="photography", details={},
            address="حي سري 123", city="الرياض",
            latitude=Decimal("24.713600"), longitude=Decimal("46.675300"),
        )
        response = self.client.get(detail_url(service.pk))
        self.assertContains(response, "الرياض")
        self.assertNotContains(response, "حي سري 123")
        self.assertNotContains(response, "24.7136")
        self.assertNotContains(response, "46.6753")

    def test_shows_details_features_and_terms(self):
        service = self.make(
            features=["موقف سيارات", "تكييف"],
            booking_terms="عربون 30%",
            cancellation_terms="إلغاء مجاني قبل 7 أيام",
            details={"max_guests": 250, "parking": True},
        )
        response = self.client.get(detail_url(service.pk))
        for text in ("الحد الأقصى للضيوف", "250", "مواقف سيارات متوفرة", "نعم",
                     "موقف سيارات", "عربون 30%", "إلغاء مجاني قبل 7 أيام"):
            with self.subTest(text=text):
                self.assertContains(response, text)

    def test_shows_images(self):
        service = self.make()
        ServiceImage.objects.create(
            service=service, image="services/images/a.png",
            alt_text="واجهة القاعة", is_cover=True,
        )
        response = self.client.get(detail_url(service.pk))
        self.assertContains(response, "services/images/a.png")
        self.assertContains(response, "واجهة القاعة")


class DetailAvailabilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        _, profile = make_provider("pd_avail")
        cls.service = add_service(profile, "خدمة التوفر", status=Published)
        cls.future = date.today() + timedelta(days=30)

    def get(self, value=None):
        params = {} if value is None else {"date": value}
        return self.client.get(detail_url(self.service.pk), params)

    def test_free_day(self):
        response = self.get(self.future.isoformat())
        self.assertContains(response, "هذا التاريخ متاح")
        self.assertNotContains(response, "هذا التاريخ غير متاح")

    def test_blocked_day(self):
        ServiceAvailability.objects.create(
            service=self.service, date=self.future,
            state=ServiceAvailability.State.BLOCKED,
        )
        response = self.get(self.future.isoformat())
        self.assertContains(response, "هذا التاريخ غير متاح")

    def test_past_date(self):
        past = date.today() - timedelta(days=1)
        self.assertContains(self.get(past.isoformat()), "اختر تاريخاً قادماً")

    def test_invalid_date_is_ignored(self):
        response = self.get("zzz")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "هذا التاريخ")

    def test_no_date_shows_no_result(self):
        self.assertNotContains(self.get(), "هذا التاريخ")
