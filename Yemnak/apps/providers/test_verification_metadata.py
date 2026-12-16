from django.contrib.auth import get_user_model
from django.test import TestCase

from .forms import BusinessProfileForm
from .models import ProviderProfile

User = get_user_model()
Verification = ProviderProfile.Verification


class VerificationMetadataTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="meta_provider", password="Pass12345!x", role=User.Role.PROVIDER
        )
        cls.admin = User.objects.create_user(
            username="meta_admin", password="Pass12345!x", is_superuser=True
        )

    def make(self, **extra):
        return ProviderProfile.objects.create(
            user=self.user, business_name="قاعة الريان", **extra
        )

    def test_new_fields_default_to_empty(self):
        profile = self.make()
        self.assertIsNone(profile.verification_submitted_at)
        self.assertIsNone(profile.verification_updated_at)
        self.assertIsNone(profile.verification_updated_by)
        self.assertIsNone(profile.status_updated_at)
        self.assertIsNone(profile.status_updated_by)
        self.assertEqual(profile.rejection_reason, "")
        self.assertEqual(profile.suspension_reason, "")
        self.assertEqual(profile.verification_status, Verification.PENDING)

    def test_existing_decisions_are_not_touched(self):
        profile = self.make(verification_status=Verification.APPROVED)
        profile.refresh_from_db()
        self.assertTrue(profile.is_approved)
        self.assertIsNone(profile.verification_submitted_at)

    def test_related_names_point_to_the_deciding_user(self):
        profile = self.make()
        profile.verification_updated_by = self.admin
        profile.status_updated_by = self.admin
        profile.save()
        self.assertEqual(list(self.admin.processed_provider_verifications.all()), [profile])
        self.assertEqual(list(self.admin.processed_provider_statuses.all()), [profile])

    def test_deleting_the_decider_keeps_the_profile(self):
        profile = self.make()
        profile.verification_updated_by = self.admin
        profile.status_updated_by = self.admin
        profile.save()
        self.admin.delete()
        profile.refresh_from_db()
        self.assertIsNone(profile.verification_updated_by)
        self.assertIsNone(profile.status_updated_by)

    def test_provider_form_cannot_touch_decision_fields(self):
        protected = {
            "status", "verification_status", "verification_submitted_at",
            "rejection_reason", "verification_updated_at", "verification_updated_by",
            "suspension_reason", "status_updated_at", "status_updated_by", "user",
        }
        self.assertFalse(protected & set(BusinessProfileForm().fields))
