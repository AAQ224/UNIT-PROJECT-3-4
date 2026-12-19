from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.bookings.tests import BookingTestMixin
from apps.main.home_services import (
    HOME_CITIES,
    get_featured_services,
    get_nearby_venues,
)
from apps.providers.forms import CITIES
from apps.services.models import Category, Service


class HomeServicesTestBase(BookingTestMixin, TestCase):
    def make_service(self, slug, name, city="", status=None):
        return Service.objects.create(
            provider=self.provider,
            category=Category.objects.get(slug=slug),
            name=name,
            description="وصف الخدمة",
            base_price=Decimal("5000.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            details={},
            city=city,
            status=status or Service.Status.PUBLISHED,
        )


class HomeServicesTests(HomeServicesTestBase):
    def test_home_cities_are_official_cities(self):
        for city in HOME_CITIES:
            self.assertIn(city, CITIES)

    def test_featured_includes_published_service(self):
        self.assertIn(self.service, get_featured_services())

    def test_featured_excludes_draft_service(self):
        draft = self.make_service(
            "photography", "خدمة مسودة", status=Service.Status.DRAFT
        )

        self.assertNotIn(draft, get_featured_services())

    def test_featured_respects_limit(self):
        for i in range(8):
            self.make_service("photography", f"خدمة {i}")

        self.assertEqual(len(get_featured_services(limit=6)), 6)

    def test_nearby_venues_only_venue_categories(self):
        venue = self.make_service("wedding-halls", "قاعة الرياض الكبرى", "الرياض")
        other = self.make_service("photography", "تصوير الرياض", "الرياض")

        result = get_nearby_venues("الرياض")

        self.assertIn(venue, result)
        self.assertNotIn(other, result)

    def test_nearby_venues_filters_by_city(self):
        riyadh = self.make_service("wedding-halls", "قاعة الرياض الكبرى", "الرياض")
        jeddah = self.make_service("wedding-halls", "قاعة جدة الفاخرة", "جدة")

        result = get_nearby_venues("جدة")

        self.assertIn(jeddah, result)
        self.assertNotIn(riyadh, result)

    def test_unknown_city_is_ignored(self):
        riyadh = self.make_service("wedding-halls", "قاعة الرياض الكبرى", "الرياض")
        jeddah = self.make_service("wedding-halls", "قاعة جدة الفاخرة", "جدة")

        result = get_nearby_venues("Nowhere")

        self.assertIn(riyadh, result)
        self.assertIn(jeddah, result)


class HomePageTests(HomeServicesTestBase):
    def setUp(self):
        self.make_service("wedding-halls", "قاعة الرياض الكبرى", "الرياض")
        self.make_service("wedding-halls", "قاعة جدة الفاخرة", "جدة")

    def test_home_shows_featured_service(self):
        response = self.client.get(reverse("main:index"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "تصوير احترافي")

    def test_home_shows_all_venues_without_city(self):
        response = self.client.get(reverse("main:index"))

        self.assertContains(response, "قاعة الرياض الكبرى")
        self.assertContains(response, "قاعة جدة الفاخرة")

    def test_home_filters_venues_by_city(self):
        response = self.client.get(reverse("main:index"), {"city": "جدة"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["selected_city"], "جدة")
        venue_names = [v.name for v in response.context["nearby_venues"]]
        self.assertEqual(venue_names, ["قاعة جدة الفاخرة"])

    def test_home_ignores_invalid_city(self):
        response = self.client.get(reverse("main:index"), {"city": "xyz"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["selected_city"], "")



class HomeServiceImprovementTests(HomeServicesTestBase):

    def suspend_test_service(self, service):

        from django.contrib.auth import get_user_model
        from django.utils import timezone

        User = get_user_model()

        admin = User.objects.create_user(
            username="home_moderation_admin",
            password="TestPassword123!",
            is_staff=True,
            is_superuser=True,
        )

        self.assertTrue(
            Service.objects.public().filter(
                pk=service.pk
            ).exists()
        )

        Service.objects.filter(
            pk=service.pk
        ).update(
            moderation_status="suspended",
            moderation_reason="Administrative test decision",
            moderated_by=admin,
            moderated_at=timezone.now(),
        )

        service.refresh_from_db()

        self.assertEqual(
            service.moderation_status,
            "suspended",
        )


    def test_suspended_service_never_appears_in_featured(self):

        self.suspend_test_service(self.service)

        self.assertNotIn(
            self.service,
            get_featured_services(),
        )


    def test_suspended_venue_never_appears_in_nearby_venues(self):

        venue = self.make_service(
            "wedding-halls",
            "Suspended venue",
            "الرياض",
        )

        self.suspend_test_service(venue)

        self.assertNotIn(
            venue,
            get_nearby_venues("الرياض"),
        )


    def test_confirmed_booking_increases_featured_service_demand(self):

        from apps.bookings.services import confirm_booking

        newer_service = self.make_service(
            "photography",
            "New service without bookings",
        )

        booking = self.submit()[0]

        confirm_booking(
            actor=self.provider_user,
            booking_id=booking.pk,
        )

        result = get_featured_services()

        self.assertIn(
            newer_service,
            result,
        )

        self.assertEqual(
            result[0].pk,
            self.service.pk,
        )

        self.assertEqual(
            result[0].demand,
            1,
        )


    def test_pending_booking_is_not_counted_as_confirmed_demand(self):

        newer_service = self.make_service(
            "photography",
            "New service",
        )

        self.submit()

        result = get_featured_services()

        self.assertEqual(
            result[0].pk,
            newer_service.pk,
        )

        original_service = next(
            service
            for service in result
            if service.pk == self.service.pk
        )

        self.assertEqual(
            original_service.demand,
            0,
        )


class HomeCardIntegrationTests(HomeServicesTestBase):

    def test_cover_image_has_priority(self):

        from apps.services.models import ServiceImage
        from apps.main.home_services import prepare_home_cards

        ServiceImage.objects.create(
            service=self.service,
            image="services/images/ordinary.jpg",
            order=0,
            is_cover=False,
        )

        cover = ServiceImage.objects.create(
            service=self.service,
            image="services/images/cover.jpg",
            order=1,
            is_cover=True,
        )

        service = Service.objects.get(
            pk=self.service.pk
        )

        prepare_home_cards([service])

        self.assertEqual(
            service.home_card_image.pk,
            cover.pk,
        )


    def test_service_without_images_has_safe_fallback(self):

        from apps.main.home_services import prepare_home_cards

        service = Service.objects.get(
            pk=self.service.pk
        )

        prepare_home_cards([service])

        self.assertIsNone(
            service.home_card_image
        )

        self.assertEqual(
            service.rating_summary.count,
            0,
        )


    def test_card_data_for_multiple_services_uses_two_queries(self):

        from apps.main.home_services import prepare_home_cards

        second = self.make_service(
            "photography",
            "Second photography service",
        )

        service = Service.objects.get(
            pk=self.service.pk
        )

        with self.assertNumQueries(2):

            prepare_home_cards(
                [service],
                [second],
            )

            for item in (service, second):

                self.assertIsNone(
                    item.home_card_image
                )

                self.assertEqual(
                    item.rating_summary.count,
                    0,
                )


    def test_home_card_displays_visible_review_summary(self):

        from django.utils import timezone

        from apps.bookings.models import Booking
        from apps.bookings.services import (
            confirm_booking,
            complete_booking,
        )

        from apps.reviews.services import create_review

        booking = self.submit()[0]

        confirm_booking(
            actor=self.provider_user,
            booking_id=booking.pk,
        )

        Booking.objects.filter(
            pk=booking.pk
        ).update(
            event_date=timezone.localdate()
        )

        complete_booking(
            actor=self.provider_user,
            booking_id=booking.pk,
        )

        create_review(
            actor=self.customer,
            booking_id=booking.pk,
            rating=5,
            comment="Homepage rating test",
        )

        response = self.client.get(
            reverse("main:index")
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        service = next(
            item
            for item in response.context["featured_services"]
            if item.pk == self.service.pk
        )

        self.assertEqual(
            service.rating_summary.average,
            5.0,
        )

        self.assertEqual(
            service.rating_summary.count,
            1,
        )
