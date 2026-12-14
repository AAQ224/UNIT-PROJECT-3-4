from django.test import TestCase, Client
from django.urls import reverse

from .models import User


class AuthenticationTests(TestCase):

    def setUp(self):

        self.password = "Yemnak-Test-2026!"

        self.customer = User.objects.create_user(
            username="customer_test",
            password=self.password,
            role=User.Role.CUSTOMER,
        )

        self.provider = User.objects.create_user(
            username="provider_test",
            password=self.password,
            role=User.Role.PROVIDER,
        )

        self.admin_user = User.objects.create_superuser(
            username="admin_test",
            password=self.password,
        )

    def test_customer_role(self):

        self.assertTrue(self.customer.is_customer)
        self.assertFalse(self.customer.is_provider)
        self.assertFalse(self.customer.is_platform_admin)

    def test_provider_role(self):

        self.assertTrue(self.provider.is_provider)
        self.assertFalse(self.provider.is_customer)

    def test_admin_role(self):

        self.assertTrue(self.admin_user.is_platform_admin)
        self.assertFalse(self.admin_user.is_customer)
        self.assertFalse(self.admin_user.is_provider)

    def test_login_page(self):

        response = self.client.get(
            reverse("accounts:login")
        )

        self.assertEqual(response.status_code, 200)

    def test_register_page(self):

        response = self.client.get(
            reverse("accounts:register")
        )

        self.assertEqual(response.status_code, 200)

    def test_customer_registration(self):

        response = self.client.post(
            reverse("accounts:register"),
            {
                "first_name": "Test",
                "last_name": "Customer",
                "username": "new_customer",
                "email": "customer@example.com",
                "role": "customer",
                "password1": self.password,
                "password2": self.password,
            },
        )

        self.assertEqual(response.status_code, 302)

        user = User.objects.get(
            username="new_customer"
        )

        self.assertTrue(user.is_customer)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.check_password(self.password))

    def test_admin_registration_not_allowed(self):

        response = self.client.post(
            reverse("accounts:register"),
            {
                "first_name": "Test",
                "last_name": "Admin",
                "username": "fake_admin",
                "email": "admin@example.com",
                "role": "admin",
                "password1": self.password,
                "password2": self.password,
            },
        )

        self.assertEqual(response.status_code, 200)

        self.assertFalse(
            User.objects.filter(
                username="fake_admin"
            ).exists()
        )

    def test_login(self):

        response = self.client.post(
            reverse("accounts:login"),
            {
                "username": self.customer.username,
                "password": self.password,
            },
        )

        self.assertRedirects(
            response,
            reverse("accounts:redirect"),
            fetch_redirect_response=False,
        )

    def test_external_redirect_blocked(self):

        response = self.client.post(
            reverse("accounts:login"),
            {
                "username": self.customer.username,
                "password": self.password,
                "next": "https://example.com",
            },
        )

        self.assertEqual(
            response.url,
            reverse("accounts:redirect"),
        )

    def test_logout_requires_post(self):

        self.client.force_login(self.customer)

        response = self.client.get(
            reverse("accounts:logout")
        )

        self.assertEqual(response.status_code, 405)

    def test_logout(self):

        self.client.force_login(self.customer)

        response = self.client.post(
            reverse("accounts:logout")
        )

        self.assertRedirects(
            response,
            reverse("main:index"),
        )

        self.assertNotIn(
            "_auth_user_id",
            self.client.session,
        )

    def test_logout_csrf_protection(self):

        client = Client(enforce_csrf_checks=True)

        client.force_login(self.customer)

        response = client.post(
            reverse("accounts:logout")
        )

        self.assertEqual(response.status_code, 403)

    def test_anonymous_dashboard_redirect(self):

        response = self.client.get(
            reverse("accounts:redirect")
        )

        self.assertEqual(response.status_code, 302)

        self.assertTrue(
            response.url.startswith(
                reverse("accounts:login")
            )
        )