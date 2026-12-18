from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.storage import default_storage
from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse

from .models import Service, ServiceAvailability, ServiceImage
from .test_provider_services import (
    PASSWORD,
    TempMediaMixin,
    add_service,
    make_provider,
    png,
)

User = get_user_model()


def url(name, *args):
    return reverse(f"providers:{name}", args=args)


class ServiceLifecycleTests(TempMediaMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner, cls.profile = make_provider("lc_owner")
        cls.other, cls.other_profile = make_provider("lc_other")
        cls.customer = User.objects.create_user(
            username="lc_customer", password=PASSWORD, role=User.Role.CUSTOMER
        )

    def setUp(self):
        self.service = add_service(self.profile, "قاعة الياسمين", address="حي سري 123")
        self.client.force_login(self.owner)
        self.pk = self.service.pk

    def status(self):
        return Service.objects.get(pk=self.pk).status

    def test_access_rules(self):
        names = ["service_preview", "service_archive", "service_restore", "service_delete"]
        self.client.logout()
        for name in names:
            with self.subTest(name=name, who="anonymous"):
                self.assertEqual(self.client.post(url(name, self.pk)).status_code, 302)
        self.client.force_login(self.customer)
        for name in names:
            with self.subTest(name=name, who="customer"):
                self.assertEqual(self.client.post(url(name, self.pk)).status_code, 403)

    def test_other_providers_cannot_touch_the_service(self):
        self.client.force_login(self.other)
        for name in ["service_preview", "service_archive", "service_restore", "service_delete"]:
            with self.subTest(name=name):
                self.assertEqual(self.client.post(url(name, self.pk)).status_code, 404)
        self.assertEqual(self.client.get(url("service_delete", self.pk)).status_code, 404)
        self.assertTrue(Service.objects.filter(pk=self.pk).exists())
        self.assertEqual(self.status(), Service.Status.DRAFT)

    def test_archive_hides_from_customers(self):
        Service.objects.filter(pk=self.pk).update(status=Service.Status.PUBLISHED)
        self.assertTrue(Service.objects.public().filter(pk=self.pk).exists())
        response = self.client.post(url("service_archive", self.pk))
        self.assertRedirects(response, reverse("providers:services"))
        self.assertEqual(self.status(), Service.Status.ARCHIVED)
        self.assertFalse(Service.objects.public().filter(pk=self.pk).exists())

    def test_archive_and_restore_require_post(self):
        self.assertEqual(self.client.get(url("service_archive", self.pk)).status_code, 405)
        self.assertEqual(self.client.get(url("service_restore", self.pk)).status_code, 405)

    def test_restore_returns_a_draft(self):
        Service.objects.filter(pk=self.pk).update(status=Service.Status.ARCHIVED)
        self.client.post(url("service_restore", self.pk))
        self.assertEqual(self.status(), Service.Status.DRAFT)

    def test_archived_service_cannot_be_edited(self):
        Service.objects.filter(pk=self.pk).update(status=Service.Status.ARCHIVED)
        response = self.client.get(url("service_edit", self.pk))
        self.assertRedirects(response, reverse("providers:services"))
        self.assertEqual(self.status(), Service.Status.ARCHIVED)

    def test_list_shows_archive_and_restore_actions(self):
        response = self.client.get(reverse("providers:services"))
        self.assertContains(response, url("service_archive", self.pk))
        Service.objects.filter(pk=self.pk).update(status=Service.Status.ARCHIVED)
        response = self.client.get(reverse("providers:services"))
        self.assertContains(response, url("service_restore", self.pk))
        self.assertNotContains(response, url("service_edit", self.pk))

    def test_delete_asks_for_confirmation_first(self):
        response = self.client.get(url("service_delete", self.pk))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "قاعة الياسمين")
        self.assertTrue(Service.objects.filter(pk=self.pk).exists())

    def test_delete_removes_service_and_image_files(self):
        image = ServiceImage.objects.create(service=self.service, image=png("d.png"))
        path = image.image.name
        self.assertTrue(default_storage.exists(path))

        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            response = self.client.post(url("service_delete", self.pk))
            self.assertRedirects(response, reverse("providers:services"))
            self.assertFalse(Service.objects.filter(pk=self.pk).exists())
            self.assertFalse(ServiceImage.objects.filter(pk=image.pk).exists())

            # Physical files must survive until the transaction commits.
            self.assertTrue(default_storage.exists(path))

        self.assertGreaterEqual(len(callbacks), 1)
        self.assertFalse(default_storage.exists(path))

    def test_delete_is_blocked_when_service_has_bookings(self):
        with mock.patch.object(Service, "has_bookings", return_value=True):
            page = self.client.get(url("service_delete", self.pk))
            self.assertContains(page, "لأن عليها حجوزات")
            self.client.post(url("service_delete", self.pk))
        self.assertTrue(Service.objects.filter(pk=self.pk).exists())

    def test_delete_handles_protected_error(self):
        with mock.patch.object(Service, "delete", side_effect=ProtectedError("x", [])):
            response = self.client.post(url("service_delete", self.pk))
        self.assertRedirects(response, reverse("providers:services"))
        self.assertTrue(Service.objects.filter(pk=self.pk).exists())

    def test_has_bookings_ignores_images_and_availability(self):
        ServiceImage.objects.create(service=self.service, image=png("x.png"))
        ServiceAvailability.objects.create(
            service=self.service, date="2026-12-20",
            state=ServiceAvailability.State.BLOCKED,
        )
        self.assertFalse(self.service.has_bookings())

    def test_preview_shows_details_without_private_address(self):
        response = self.client.get(url("service_preview", self.pk))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "قاعة الياسمين")
        self.assertContains(response, "الحد الأقصى للضيوف")
        self.assertNotContains(response, "حي سري 123")
        self.assertIn("مسودة", response.context["note"])

    def test_preview_note_is_empty_for_visible_service(self):
        Service.objects.filter(pk=self.pk).update(status=Service.Status.PUBLISHED)
        response = self.client.get(url("service_preview", self.pk))
        self.assertEqual(response.context["note"], "")

    def test_preview_note_for_unapproved_provider(self):
        user, profile = make_provider("lc_pending", approved=False)
        service = add_service(profile, "خدمة", status=Service.Status.PUBLISHED)
        self.client.force_login(user)
        response = self.client.get(url("service_preview", service.pk))
        self.assertIn("غير معتمد", response.context["note"])


class ServiceImageManagementTests(TempMediaMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner, cls.profile = make_provider("im_owner")
        cls.other, cls.other_profile = make_provider("im_other")

    def setUp(self):
        self.service = add_service(self.profile, "خدمة الصور")
        self.first = ServiceImage.objects.create(
            service=self.service, image=png("a.png"), is_cover=True
        )
        self.second = ServiceImage.objects.create(service=self.service, image=png("b.png"))
        self.client.force_login(self.owner)

    def covers(self):
        return list(self.service.images.filter(is_cover=True).values_list("pk", flat=True))

    def test_set_cover_switches_the_cover(self):
        response = self.client.post(
            url("service_image_cover", self.service.pk, self.second.pk)
        )
        self.assertRedirects(response, url("service_edit", self.service.pk))
        self.assertEqual(self.covers(), [self.second.pk])

    def test_delete_non_cover_image(self):
        path = self.second.image.name
        self.assertTrue(default_storage.exists(path))

        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            response = self.client.post(
                url("service_image_delete", self.service.pk, self.second.pk)
            )

            self.assertRedirects(
                response,
                url("service_edit", self.service.pk),
            )

            self.assertFalse(
                ServiceImage.objects.filter(pk=self.second.pk).exists()
            )

            # Storage deletion must wait until the transaction commits.
            self.assertTrue(default_storage.exists(path))

        self.assertGreaterEqual(len(callbacks), 1)
        self.assertFalse(default_storage.exists(path))
        self.assertEqual(self.covers(), [self.first.pk])
        self.assertTrue(default_storage.exists(self.first.image.name))

    def test_deleting_the_cover_promotes_another_image(self):
        self.client.post(url("service_image_delete", self.service.pk, self.first.pk))
        self.assertEqual(self.covers(), [self.second.pk])

    def test_actions_require_post(self):
        self.assertEqual(
            self.client.get(url("service_image_cover", self.service.pk, self.second.pk)).status_code, 405
        )
        self.assertEqual(
            self.client.get(url("service_image_delete", self.service.pk, self.second.pk)).status_code, 405
        )

    def test_other_provider_cannot_manage_images(self):
        self.client.force_login(self.other)
        for name in ["service_image_cover", "service_image_delete"]:
            with self.subTest(name=name):
                response = self.client.post(url(name, self.service.pk, self.second.pk))
                self.assertEqual(response.status_code, 404)
        self.assertTrue(ServiceImage.objects.filter(pk=self.second.pk).exists())

    def test_image_must_belong_to_the_given_service(self):
        another = add_service(self.profile, "خدمة ثانية")
        response = self.client.post(url("service_image_delete", another.pk, self.first.pk))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(ServiceImage.objects.filter(pk=self.first.pk).exists())

    def test_edit_page_shows_image_manager(self):
        response = self.client.get(url("service_edit", self.service.pk))
        self.assertContains(response, "تعيين كغلاف")
        self.assertContains(response, url("service_image_delete", self.service.pk, self.first.pk))

    def test_create_page_has_no_image_manager(self):
        response = self.client.get(url("service_create"))
        self.assertNotContains(response, "تعيين كغلاف")
