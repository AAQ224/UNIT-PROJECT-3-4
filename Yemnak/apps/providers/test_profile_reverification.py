from decimal import Decimal
from unittest import mock

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.notifications.models import Notification

from .forms import BusinessProfileForm
from .models import ProviderProfile
from .test_profile_saving import form_data, make_user
from .verification import (
    material_snapshot,
    save_profile,
    submit_provider_for_verification,
)

V = ProviderProfile.Verification


class ReverificationTests(TestCase):
    def setUp(self):
        self.user = make_user("rv_provider")
        self.client.force_login(self.user)
        self.url = reverse("providers:profile_edit")
        self.client.post(self.url, form_data(business_name="Alpha Hall"))

    def profile(self):
        return ProviderProfile.objects.get(user=self.user)

    def set_state(self, status, submitted=True, reason=""):
        ProviderProfile.objects.filter(user=self.user).update(
            verification_status=status,
            verification_submitted_at=timezone.now() if submitted else None,
            rejection_reason=reason,
        )

    def post(self, **over):
        data = {"business_name": "Alpha Hall"}
        data.update(over)
        return self.client.post(self.url, form_data(**data))

    def notifications(self):
        return Notification.objects.filter(recipient=self.user).count()

    def test_formatting_only_changes_do_not_reset(self):
        self.set_state(V.APPROVED)
        for over in (
            {"phone": "051-234-5678"},
            {"phone": "+966512345678"},
            {"business_name": "Alpha  Hall"},
        ):
            with self.subTest(over=over):
                self.post(**over)
                profile = self.profile()
                self.assertEqual(profile.verification_status, V.APPROVED)
                self.assertIsNotNone(profile.verification_submitted_at)

    def test_approved_without_submitted_at_resets_on_material_change(self):
        self.set_state(V.APPROVED, submitted=False)
        self.post(phone="0598765432")
        profile = self.profile()
        self.assertEqual(profile.verification_status, V.PENDING)
        self.assertIsNone(profile.verification_submitted_at)

    def test_rejected_profile_material_change_starts_new_cycle(self):
        self.set_state(V.REJECTED, reason="bad data")
        self.post(phone="0598765432")
        profile = self.profile()
        self.assertEqual(profile.verification_status, V.PENDING)
        self.assertEqual(profile.rejection_reason, "")

    def test_rejected_profile_non_material_change_keeps_decision(self):
        self.set_state(V.REJECTED, reason="bad data")
        self.post(description="New description")
        profile = self.profile()
        self.assertEqual(profile.verification_status, V.REJECTED)
        self.assertEqual(profile.rejection_reason, "bad data")

    def test_last_decision_metadata_is_preserved(self):
        self.set_state(V.APPROVED)
        stamp = timezone.now()
        ProviderProfile.objects.filter(user=self.user).update(
            verification_updated_at=stamp, verification_updated_by=self.user
        )
        self.post(phone="0598765432")
        profile = self.profile()
        self.assertEqual(profile.verification_updated_at, stamp)
        self.assertEqual(profile.verification_updated_by_id, self.user.pk)

    def test_repeated_saves_do_not_duplicate_notifications(self):
        self.set_state(V.APPROVED)
        start = self.notifications()
        self.post(phone="0598765432")
        after_first = self.notifications()
        self.assertEqual(after_first, start + 1)
        self.post(phone="0598765432")
        self.post(phone="0577777777")
        self.assertEqual(self.notifications(), after_first)

    def test_notification_failure_rolls_everything_back(self):
        self.set_state(V.APPROVED)
        with mock.patch(
            "apps.providers.verification.notify_provider_verification_changed",
            side_effect=RuntimeError("boom"),
        ):
            with self.assertRaises(RuntimeError):
                self.post(phone="0598765432")
        profile = self.profile()
        self.assertEqual(profile.phone, "0512345678")
        self.assertEqual(profile.verification_status, V.APPROVED)

    def test_save_does_not_overwrite_concurrent_admin_decision(self):
        self.set_state(V.APPROVED)
        profile = self.profile()
        before = material_snapshot(profile)
        form = BusinessProfileForm(
            form_data(business_name="Alpha Hall", description="New description"),
            instance=profile,
        )
        self.assertTrue(form.is_valid(), form.errors)
        ProviderProfile.objects.filter(pk=profile.pk).update(
            verification_status=V.REJECTED, rejection_reason="bad"
        )
        save_profile(actor=self.user, form=form, before=before)
        current = self.profile()
        self.assertEqual(current.description, "New description")
        self.assertEqual(current.verification_status, V.REJECTED)
        self.assertEqual(current.rejection_reason, "bad")

    def test_submission_validates_coordinates(self):
        ProviderProfile.objects.filter(user=self.user).update(
            latitude=Decimal("24.7")
        )
        with self.assertRaises(ValidationError):
            submit_provider_for_verification(actor=self.user, provider=self.profile())
        ProviderProfile.objects.filter(user=self.user).update(
            longitude=Decimal("46.6")
        )
        done = submit_provider_for_verification(
            actor=self.user, provider=self.profile()
        )
        self.assertIsNotNone(done.verification_submitted_at)
