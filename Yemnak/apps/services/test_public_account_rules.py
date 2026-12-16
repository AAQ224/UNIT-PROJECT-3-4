from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User

from .models import Service
from .test_provider_services import add_service, make_provider

Published = Service.Status.PUBLISHED


class PublicAccountRulesTests(TestCase):
    def setUp(self):
        self.user, self.profile = make_provider("acc_rules")
        self.service = add_service(self.profile, "خدمة اختبار", status=Published)

    def public_ids(self):
        return list(Service.objects.public().values_list("pk", flat=True))

    def pages(self):
        return [
            reverse("services:detail", args=[self.service.pk]),
            reverse("providers:public_profile", args=[self.profile.pk]),
        ]

    def test_normal_provider_is_visible(self):
        self.assertIn(self.service.pk, self.public_ids())
        for url in self.pages():
            self.assertEqual(self.client.get(url).status_code, 200)

    def assert_hidden(self):
        self.assertNotIn(self.service.pk, self.public_ids())
        for url in self.pages():
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_inactive_user_hidden(self):
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.assert_hidden()

    def test_staff_user_hidden(self):
        User.objects.filter(pk=self.user.pk).update(is_staff=True)
        self.assert_hidden()

    def test_superuser_hidden(self):
        User.objects.filter(pk=self.user.pk).update(is_superuser=True)
        self.assert_hidden()

    def test_non_provider_role_hidden(self):
        User.objects.filter(pk=self.user.pk).update(role="customer")
        self.assert_hidden()
