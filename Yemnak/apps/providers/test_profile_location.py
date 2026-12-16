from django.test import TestCase
from django.urls import reverse

from .models import ProviderProfile
from .test_profile_saving import form_data, make_user


class ProfileLocationTests(TestCase):
    def setUp(self):
        self.user = make_user("loc_provider")
        self.client.force_login(self.user)
        self.url = reverse("providers:profile_edit")

    def profile(self):
        return ProviderProfile.objects.get(user=self.user)

    def test_valid_coordinates_saved(self):
        self.client.post(self.url, form_data(latitude="24.713552", longitude="46.675297"))
        p = self.profile()
        self.assertEqual(str(p.latitude), "24.713552")
        self.assertEqual(str(p.longitude), "46.675297")

    def test_coordinates_are_optional(self):
        self.client.post(self.url, form_data())
        p = self.profile()
        self.assertIsNone(p.latitude)
        self.assertIsNone(p.longitude)

    def test_out_of_range_rejected(self):
        for data in (
            {"latitude": "91", "longitude": "46"},
            {"latitude": "-91", "longitude": "46"},
            {"latitude": "24", "longitude": "181"},
            {"latitude": "24", "longitude": "-181"},
        ):
            with self.subTest(data=data):
                response = self.client.post(self.url, form_data(**data))
                self.assertEqual(response.status_code, 200)
                self.assertFalse(ProviderProfile.objects.filter(user=self.user).exists())

    def test_one_without_the_other_rejected(self):
        for data in ({"latitude": "24.7"}, {"longitude": "46.6"}):
            with self.subTest(data=data):
                response = self.client.post(self.url, form_data(**data))
                self.assertEqual(response.status_code, 200)
                self.assertFalse(ProviderProfile.objects.filter(user=self.user).exists())

    def test_coordinate_change_resets_approval(self):
        from django.utils import timezone

        self.client.post(self.url, form_data(latitude="24.7", longitude="46.6"))
        ProviderProfile.objects.filter(user=self.user).update(
            verification_status=ProviderProfile.Verification.APPROVED,
            verification_submitted_at=timezone.now(),
        )
        self.client.post(self.url, form_data(latitude="21.5", longitude="39.2"))
        p = self.profile()
        self.assertEqual(p.verification_status, ProviderProfile.Verification.PENDING)
        self.assertIsNone(p.verification_submitted_at)
