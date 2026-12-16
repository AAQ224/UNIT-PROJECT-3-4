from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Event, EventNeed


class JourneyNeedsTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(
            username="customer_a",
            password="Pass12345!",
            role="customer",
        )
        self.client.login(username="customer_a", password="Pass12345!")
        self.event = Event.objects.create(
            owner=self.user,
            title="زواج",
            event_type="wedding",
            date=timezone.localdate() + timedelta(days=10),
            city="الرياض",
            guests_count=50,
        )
        self.url = reverse("events:journey_needs", args=[self.event.pk])

    def test_get_does_not_create_needs(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(EventNeed.objects.count(), 0)

    def test_post_creates_needs_without_duplicates(self):
        self.client.post(self.url)
        self.client.post(self.url)
        self.assertEqual(EventNeed.objects.filter(event=self.event).count(), 8)