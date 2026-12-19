from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.test import Client, TestCase
from django.urls import reverse

from apps.bookings.models import Booking
from apps.bookings.tests import BookingTestMixin
from apps.notifications.models import Notification
from apps.reviews.models import Review
from apps.reviews.services import create_review


class AdminReviewModerationTests(BookingTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.admin = get_user_model().objects.create_user(
            username="review_dashboard_admin", password="test123",
            is_staff=True, is_superuser=True,
        )
        booking = self.submit()[0]
        Booking.objects.filter(pk=booking.pk).update(status=Booking.Status.COMPLETED)
        self.review = create_review(
            actor=self.customer, booking_id=booking.pk, rating=4, comment="اختبار التقييم",
        )
        self.list_url = reverse("dashboard:reviews_list")
        self.detail_url = reverse("dashboard:review_detail", args=[self.review.pk])
        self.client.force_login(self.admin)

    def logs(self):
        return LogEntry.objects.filter(
            content_type=ContentType.objects.get_for_model(Review),
            object_id=str(self.review.pk),
        )

    def test_list_filters_and_statistics(self):
        response = self.client.get(self.list_url, {"q": "اختبار", "rating": "4", "status": "visible"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["page_obj"]), [self.review])
        self.assertEqual(response.context["statistics"]["visible"], 1)
        self.assertEqual(self.client.get(self.list_url, {"rating": "1"}).context["page_obj"].paginator.count, 0)
        self.assertEqual(self.client.get(self.list_url, {"status": "hidden"}).context["page_obj"].paginator.count, 0)

    def test_detail_displays_review(self):
        response = self.client.get(self.detail_url)
        self.assertContains(response, self.review.comment)
        self.assertEqual(response.context["review"], self.review)
        self.assertEqual(self.client.get(reverse("dashboard:review_detail", args=[999999])).status_code, 404)

    def test_hide_restore_audit_and_notifications(self):
        count = Notification.objects.filter(notification_type=Notification.Type.REVIEW).count()
        for action, visible in (("hide", False), ("restore", True)):
            response = self.client.post(self.detail_url, {"action": action, "reason": "سبب الاختبار"})
            self.assertRedirects(response, self.detail_url)
            self.review.refresh_from_db()
            self.assertEqual(self.review.is_visible, visible)
            self.assertEqual(self.review.moderated_by, self.admin)
            self.assertEqual(self.review.moderation_reason, "سبب الاختبار")
        self.assertEqual(self.logs().count(), 2)
        self.assertGreater(Notification.objects.filter(notification_type=Notification.Type.REVIEW).count(), count)
        self.assertContains(self.client.get(self.detail_url), "سبب الاختبار")

    def test_blank_or_oversized_reason_rejected(self):
        for reason in ("", "   ", "x" * 501):
            response = self.client.post(self.detail_url, {"action": "hide", "reason": reason})
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.context["form"].errors)
        self.review.refresh_from_db()
        self.assertTrue(self.review.is_visible)
        self.assertFalse(self.logs().exists())

    def test_invalid_action_and_duplicate_hide(self):
        response = self.client.post(self.detail_url, {"action": "delete", "reason": "test"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.client.post(self.detail_url, {"action": "hide", "reason": "first"})
        response = self.client.post(self.detail_url, {"action": "hide", "reason": "duplicate"})
        self.assertTrue(response.context["form"].errors)
        self.assertEqual(self.logs().count(), 1)

    def test_customer_and_provider_have_no_access(self):
        for user in (self.customer, self.provider_user):
            self.client.force_login(user)
            for response in (
                self.client.get(self.list_url),
                self.client.get(self.detail_url),
                self.client.post(self.detail_url, {"action": "hide", "reason": "unauthorized"}),
            ):
                self.assertIn(response.status_code, (302, 403))
        self.review.refresh_from_db()
        self.assertTrue(self.review.is_visible)
        self.assertFalse(self.logs().exists())

    def test_anonymous_cannot_moderate(self):
        self.client.logout()
        self.assertIn(self.client.post(self.detail_url, {"action": "hide", "reason": "test"}).status_code, (302, 403))
        self.review.refresh_from_db()
        self.assertTrue(self.review.is_visible)

    def test_get_and_missing_csrf_do_not_change_review(self):
        self.client.get(self.detail_url, {"action": "hide", "reason": "test"})
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.admin)
        self.assertEqual(csrf_client.post(self.detail_url, {"action": "hide", "reason": "test"}).status_code, 403)
        self.review.refresh_from_db()
        self.assertTrue(self.review.is_visible)
        self.assertFalse(self.logs().exists())
