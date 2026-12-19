from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse


class PlatformSettingsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_user(username="platform_settings_admin", password="test", is_staff=True, is_superuser=True)
        cls.customer = User.objects.create_user(username="platform_settings_customer", password="test")
        cls.provider = User.objects.create_user(username="platform_settings_provider", password="test", role=User.Role.PROVIDER)
        cls.staff = User.objects.create_user(username="platform_settings_staff", password="test", is_staff=True)

    def setUp(self):
        self.url = reverse("dashboard:settings")
        self.client.force_login(self.admin)

    @patch("apps.dashboard.settings_views.configured", return_value=False)
    def test_admin_page_and_integrations(self, configured):
        response = self.client.get(self.url)
        self.assertContains(response, "إعدادات المنصة")
        self.assertContains(response, "للقراءة فقط")
        self.assertContains(response, "لم يربط بعد", count=2)
        self.assertContains(response, reverse("dashboard:notifications_list"))

    @patch("apps.dashboard.settings_views.configured", return_value=True)
    def test_gemini_configured_status(self, configured):
        response = self.client.get(self.url)
        self.assertContains(response, "المفتاح مضبوط")
        self.assertContains(response, "لم يربط بعد", count=1)

    @override_settings(DEBUG=False, SECRET_KEY="settings-test-secret-never-display", SESSION_COOKIE_SECURE=True)
    def test_show_safe_configuration_only(self):
        self.client.force_login(self.admin)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "settings-test-secret-never-display")
        rows = {label: enabled for label, enabled, _, _ in response.context["security"]}
        self.assertFalse(rows["وضع التصحيح (DEBUG)"])
        self.assertTrue(rows["كوكي الجلسة عبر HTTPS فقط"])

    def test_non_admin_access_denied(self):
        for user in (self.customer, self.provider, self.staff, None):
            self.client.logout()
            if user is not None:
                self.client.force_login(user)
            self.assertIn(self.client.get(self.url).status_code, (302, 403))

    def test_post_is_not_supported(self):
        self.assertEqual(self.client.post(self.url, {"DEBUG": "true"}).status_code, 405)
