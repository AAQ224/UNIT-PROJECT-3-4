from django.test import TestCase

# Create your tests here.


from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class ProviderServiceListTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.provider = User.objects.create_user(
            username="svc_provider", password="Pass12345!x",
            role=User.Role.PROVIDER,
        )
        cls.customer = User.objects.create_user(
            username="svc_customer", password="Pass12345!x",
            role=User.Role.CUSTOMER,
        )
        cls.url = reverse("providers:services")

    def test_anonymous_is_redirected(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_customer_is_forbidden(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_provider_sees_empty_state(self):
        self.client.force_login(self.provider)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "لا توجد خدمات بعد")

    def test_search_with_no_results(self):
        self.client.force_login(self.provider)
        response = self.client.get(self.url, {"q": "قاعة"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "لا توجد نتائج مطابقة")

    def test_invalid_filter_is_ignored(self):
        self.client.force_login(self.provider)
        response = self.client.get(self.url, {"category": "hack", "page": "abc"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "غير صالحة")
