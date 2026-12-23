from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, Client, override_settings
from django.urls import reverse

User = get_user_model()


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PasswordResetTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username="reset_customer", email="customer@example.com",
                                             password="Old-Password-2026!")
        self.admin = User.objects.create_superuser(username="reset_admin", password="Old-Password-2026!")

    @patch("apps.accounts.password_reset.email_delivery._deliver")
    def test_reset_link_changes_password_and_cannot_be_reused(self, send):
        response = self.client.post(reverse("accounts:password_reset"), {"email": self.user.email})
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        send.assert_called_once()
        link = send.call_args.kwargs["target_url"]
        confirm = self.client.get(link)
        self.assertEqual(confirm.status_code, 302)
        form_url = confirm.url
        response = self.client.post(form_url, {
            "new_password1": "Fresh-Safe-Password-2026!",
            "new_password2": "Fresh-Safe-Password-2026!",
        })
        self.assertRedirects(response, reverse("accounts:password_reset_complete"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Fresh-Safe-Password-2026!"))
        self.assertFalse(self.client.get(link, follow=True).context["validlink"])

    @patch("apps.accounts.password_reset.email_delivery._deliver")
    def test_unknown_email_same_response_and_no_email(self, send):
        response = self.client.post(reverse("accounts:password_reset"), {"email": "unknown@example.com"})
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        send.assert_not_called()

    @patch("apps.accounts.password_reset.email_delivery._deliver")
    def test_resend_throttle(self, send):
        for _ in range(2):
            self.client.post(reverse("accounts:password_reset"), {"email": self.user.email})
        send.assert_called_once()

    def test_admin_get_fallback_and_post_still_forbidden(self):
        self.client.force_login(self.admin)
        for url in (reverse("events:start", args=["wedding"]), reverse("main:ai_planner")):
            self.assertContains(self.client.get(url), "هذه الخدمة مخصصة للعملاء", status_code=403)
            self.assertEqual(self.client.post(url).status_code, 403)
        home = self.client.get(reverse("main:index"))
        self.assertContains(home, 'id="ym-customer-required"')
        self.assertContains(home, 'data-ym-customer-only')

    def test_switch_account_post_only_and_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        url = reverse("accounts:switch_account")
        self.assertEqual(client.get(url).status_code, 405)
        self.assertEqual(client.post(url).status_code, 403)
        client.get(reverse("main:index"))
        token = client.cookies["csrftoken"].value
        self.assertRedirects(client.post(url, {"csrfmiddlewaretoken": token}), reverse("accounts:login"))
        self.assertNotIn("_auth_user_id", client.session)

    @patch("apps.notifications.gmail_transport.send")
    def test_actual_email_transport_uses_gmail(self, send):
        import os
        with patch.dict(os.environ, {
            "YEMNAK_EMAIL_TRANSPORT": "gmail_api",
            "EMAIL_HOST_USER": "sender@example.com",
            "GMAIL_CLIENT_ID": "test-id",
            "GMAIL_CLIENT_SECRET": "test-secret",
            "GMAIL_REFRESH_TOKEN": "test-token",
            "YEMNAK_EMAIL_ALLOWED_RECIPIENTS": "*",
            "YEMNAK_PUBLIC_BASE_URL": "https://yemnak.example.com",
        }):
            self.client.post(reverse("accounts:password_reset"), {"email": self.user.email})
        send.assert_called_once()
        mail, sender = send.call_args.args
        self.assertEqual(sender, "sender@example.com")
        self.assertEqual(mail["To"], self.user.email)
        self.assertIn("https://yemnak.example.com/accounts/reset/", mail.get_body(preferencelist=("plain",)).get_content())

    @patch("apps.accounts.password_reset.email_delivery._deliver")
    def test_expired_token_invalid(self, send):
        from datetime import timedelta
        from django.contrib.auth.tokens import default_token_generator
        self.client.post(reverse("accounts:password_reset"), {"email": self.user.email})
        link = send.call_args.kwargs["target_url"]
        future = default_token_generator._now() + timedelta(minutes=31)
        with patch.object(default_token_generator, "_now", return_value=future):
            response = self.client.get(link, follow=True)
        self.assertFalse(response.context["validlink"])
