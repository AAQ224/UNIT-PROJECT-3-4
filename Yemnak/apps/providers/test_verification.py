from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.notifications.models import Notification

from . import verification
from .models import ProviderProfile
from .verification import (
    APPROVED, DRAFT, REJECTED, SUBMITTED,
    get_verification_state, submit_provider_for_verification,
)

User = get_user_model()
PASSWORD = "Pass12345!x"
Verification = ProviderProfile.Verification


def make_profile(username, **extra):
    user = User.objects.create_user(
        username=username, password=PASSWORD, role=User.Role.PROVIDER
    )
    data = {
        "business_name": "قاعة الريان",
        "description": "قاعة مناسبات",
        "city": "الرياض",
        "address": "حي النخيل",
        "coverage_radius_km": 25,
        "phone": "0512345678",
    }
    data.update(extra)
    return ProviderProfile.objects.create(user=user, **data)


class SubmitProviderTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="v_admin", password=PASSWORD, is_superuser=True
        )

    def setUp(self):
        self.profile = make_profile("v_provider")
        self.user = self.profile.user

    def submit(self, **kwargs):
        kwargs.setdefault("actor", self.user)
        kwargs.setdefault("provider", self.profile)
        return submit_provider_for_verification(**kwargs)

    def notes(self):
        return Notification.objects.filter(recipient=self.admin).count()

    def fresh(self):
        self.profile.refresh_from_db()
        return self.profile

    def test_states(self):
        self.assertEqual(get_verification_state(self.profile), DRAFT)
        self.profile.verification_submitted_at = timezone.now()
        self.assertEqual(get_verification_state(self.profile), SUBMITTED)
        self.profile.verification_status = Verification.REJECTED
        self.assertEqual(get_verification_state(self.profile), REJECTED)
        self.profile.verification_status = Verification.APPROVED
        self.assertEqual(get_verification_state(self.profile), APPROVED)

    def test_draft_is_submitted_without_images(self):
        self.assertFalse(self.profile.logo)
        self.assertFalse(self.profile.cover)
        result = self.submit()
        profile = self.fresh()
        self.assertEqual(result.pk, profile.pk)
        self.assertEqual(profile.verification_status, Verification.PENDING)
        self.assertIsNotNone(profile.verification_submitted_at)
        self.assertEqual(self.notes(), 1)

    def test_decision_fields_are_not_touched(self):
        self.submit()
        profile = self.fresh()
        self.assertIsNone(profile.verification_updated_by)
        self.assertIsNone(profile.verification_updated_at)
        self.assertEqual(profile.status, ProviderProfile.Status.ACTIVE)

    def test_repeating_the_same_submission_changes_nothing(self):
        self.submit()
        first = self.fresh().verification_submitted_at
        self.submit()
        self.assertEqual(self.fresh().verification_submitted_at, first)
        self.assertEqual(self.notes(), 1)

    def test_missing_required_fields_are_rejected(self):
        for field in ("business_name", "description", "city", "address", "phone"):
            with self.subTest(field=field):
                profile = make_profile(f"v_missing_{field}", **{field: ""})
                with self.assertRaises(ValidationError):
                    submit_provider_for_verification(actor=profile.user, provider=profile)
                profile.refresh_from_db()
                self.assertIsNone(profile.verification_submitted_at)
        missing_radius = make_profile("v_missing_radius", coverage_radius_km=None)
        with self.assertRaises(ValidationError):
            submit_provider_for_verification(actor=missing_radius.user, provider=missing_radius)
        self.assertEqual(self.notes(), 0)

    def test_invalid_values_are_rejected(self):
        cases = {
            "phone": {"phone": "123"},
            "radius": {"coverage_radius_km": 501},
            "instagram": {"instagram": "https://example.com/x"},
            "latitude": {"latitude": 95, "longitude": 46},
            "longitude": {"latitude": 24, "longitude": 190},
            "lonely_latitude": {"latitude": 24},
        }
        for name, extra in cases.items():
            with self.subTest(case=name):
                profile = make_profile(f"v_bad_{name}", **extra)
                with self.assertRaises(ValidationError):
                    submit_provider_for_verification(actor=profile.user, provider=profile)
                profile.refresh_from_db()
                self.assertIsNone(profile.verification_submitted_at)
        self.assertEqual(self.notes(), 0)

    def test_valid_coordinates_are_accepted(self):
        profile = make_profile("v_coords", latitude=24.7136, longitude=46.6753)
        submit_provider_for_verification(actor=profile.user, provider=profile)
        profile.refresh_from_db()
        self.assertIsNotNone(profile.verification_submitted_at)

    def test_rejected_provider_can_resubmit_in_a_new_cycle(self):
        old = timezone.now() - timedelta(days=2)
        ProviderProfile.objects.filter(pk=self.profile.pk).update(
            verification_status=Verification.REJECTED,
            verification_submitted_at=old,
            rejection_reason="بيانات ناقصة",
        )
        self.submit()
        profile = self.fresh()
        self.assertEqual(profile.verification_status, Verification.PENDING)
        self.assertGreater(profile.verification_submitted_at, old)
        self.assertEqual(profile.rejection_reason, "بيانات ناقصة")
        self.assertEqual(self.notes(), 1)

    def test_approved_provider_cannot_submit(self):
        ProviderProfile.objects.filter(pk=self.profile.pk).update(
            verification_status=Verification.APPROVED
        )
        with self.assertRaises(ValidationError):
            self.submit()
        self.assertIsNone(self.fresh().verification_submitted_at)
        self.assertEqual(self.notes(), 0)

    def test_only_the_owner_can_submit(self):
        other = make_profile("v_other")
        with self.assertRaises(PermissionDenied):
            self.submit(actor=other.user)
        customer = User.objects.create_user(
            username="v_customer_actor", password=PASSWORD, role=User.Role.CUSTOMER
        )
        with self.assertRaises(PermissionDenied):
            self.submit(actor=customer)
        with self.assertRaises(PermissionDenied):
            self.submit(actor=None)
        self.assertIsNone(self.fresh().verification_submitted_at)

    def test_notification_failure_rolls_everything_back(self):
        with mock.patch.object(
            verification, "notify_provider_submitted", side_effect=RuntimeError("boom")
        ):
            with self.assertRaises(RuntimeError):
                self.submit()
        self.assertIsNone(self.fresh().verification_submitted_at)
        self.assertEqual(self.fresh().verification_status, Verification.PENDING)
        self.assertEqual(self.notes(), 0)


class SubmitViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="vv_admin", password=PASSWORD, is_superuser=True
        )
        cls.customer = User.objects.create_user(
            username="vv_customer", password=PASSWORD, role=User.Role.CUSTOMER
        )
        cls.url = reverse("providers:profile_submit")
        cls.profile_url = reverse("providers:profile")

    def setUp(self):
        self.profile = make_profile("vv_provider")
        self.client.force_login(self.profile.user)

    def messages(self, response):
        return [str(m) for m in response.context["messages"]]

    def test_access_rules(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.client.logout()
        self.assertEqual(self.client.post(self.url).status_code, 302)
        self.client.force_login(self.customer)
        self.assertEqual(self.client.post(self.url).status_code, 403)

    def test_provider_without_profile_is_sent_to_create_one(self):
        user = User.objects.create_user(
            username="vv_noprofile", password=PASSWORD, role=User.Role.PROVIDER
        )
        self.client.force_login(user)
        response = self.client.post(self.url)
        self.assertRedirects(response, reverse("providers:profile_edit"))

    def test_successful_submission(self):
        response = self.client.post(self.url, follow=True)
        self.assertRedirects(response, self.profile_url)
        self.assertTrue(any("تم تقديم ملفك" in m for m in self.messages(response)))
        self.profile.refresh_from_db()
        self.assertIsNotNone(self.profile.verification_submitted_at)
        self.assertContains(response, "قيد المراجعة")

    def test_repeated_submission_says_under_review(self):
        self.client.post(self.url)
        response = self.client.post(self.url, follow=True)
        self.assertTrue(any("قيد المراجعة بالفعل" in m for m in self.messages(response)))
        self.assertEqual(Notification.objects.filter(recipient=self.admin).count(), 1)

    def test_incomplete_profile_shows_errors_and_changes_nothing(self):
        ProviderProfile.objects.filter(pk=self.profile.pk).update(description="")
        response = self.client.post(self.url, follow=True)
        self.assertTrue(any("وصف النشاط" in m for m in self.messages(response)))
        self.profile.refresh_from_db()
        self.assertIsNone(self.profile.verification_submitted_at)

    def test_profile_page_per_state(self):
        draft = self.client.get(self.profile_url)
        self.assertContains(draft, "تقديم الملف للاعتماد")
        self.assertNotContains(draft, "قيد المراجعة")

        ProviderProfile.objects.filter(pk=self.profile.pk).update(
            verification_submitted_at=timezone.now()
        )
        submitted = self.client.get(self.profile_url)
        self.assertContains(submitted, "قيد المراجعة")
        self.assertNotContains(submitted, "تقديم الملف للاعتماد")

        ProviderProfile.objects.filter(pk=self.profile.pk).update(
            verification_status=Verification.REJECTED, rejection_reason="الوصف غير واضح"
        )
        rejected = self.client.get(self.profile_url)
        self.assertContains(rejected, "الوصف غير واضح")
        self.assertContains(rejected, "إعادة التقديم للاعتماد")

        ProviderProfile.objects.filter(pk=self.profile.pk).update(
            verification_status=Verification.APPROVED
        )
        approved = self.client.get(self.profile_url)
        self.assertContains(approved, "ملفك معتمد")
        self.assertNotContains(approved, "التقديم للاعتماد")
