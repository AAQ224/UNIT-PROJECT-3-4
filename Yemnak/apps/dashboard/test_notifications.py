from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse

from apps.notifications.models import (
    Notification,
    NotificationBroadcast,
)

from apps.notifications.services import (
    create_notification,
    mark_as_read,
)


User = get_user_model()


# ==========================================
# ADMIN NOTIFICATION TEST DATA
# ==========================================

class AdminNotificationTestBase(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.admin = User.objects.create_superuser(
            username="admin",
            email="admin@example.com",
            password="TestPassword123!",
        )

        cls.customer1 = User.objects.create_user(
            username="customer1",
            first_name="محمد",
            last_name="القحطاني",
            email="customer1@example.com",
            role="customer",
        )

        cls.customer2 = User.objects.create_user(
            username="customer2",
            first_name="أحمد",
            last_name="الشهري",
            email="customer2@example.com",
            role="customer",
        )

        cls.provider = User.objects.create_user(
            username="provider1",
            first_name="عبدالله",
            last_name="الحربي",
            email="provider1@example.com",
            role="provider",
        )

        cls.inactive_user = User.objects.create_user(
            username="inactive_customer",
            email="inactive@example.com",
            role="customer",
            is_active=False,
        )

        cls.staff = User.objects.create_user(
            username="staff",
            email="staff@example.com",
            role="customer",
            is_staff=True,
        )

    def setUp(self):

        self.client.force_login(self.admin)

        self.send_url = reverse(
            "dashboard:notification_send"
        )

        self.search_url = reverse(
            "dashboard:search_notification_users"
        )

    def broadcast_data(self, **kwargs):

        data = {
            "audience": "all",
            "notification_type": "system",
            "title": "Platform update",
            "message": "New platform features.",
            "action": "preview",
        }

        data.update(kwargs)

        return data

    def preview_broadcast(self, **kwargs):

        data = self.broadcast_data(**kwargs)

        response = self.client.post(
            self.send_url,
            data,
        )

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            response.context["confirmation_token"]
        )

        data["confirmation_token"] = (
            response.context["confirmation_token"]
        )

        data["action"] = "send"

        return response, data

    def send_broadcast(self, **kwargs):

        _, data = self.preview_broadcast(**kwargs)

        response = self.client.post(
            self.send_url,
            data,
        )

        self.assertEqual(
            response.status_code,
            302,
        )

        return NotificationBroadcast.objects.first()


# ==========================================
# ADMIN ACCESS TESTS
# ==========================================

class AdminNotificationAccessTests(
    AdminNotificationTestBase
):

    def test_admin_can_access_send_page(self):

        response = self.client.get(
            self.send_url
        )

        self.assertEqual(
            response.status_code,
            200,
        )

    def test_guest_cannot_access_send_page(self):

        self.client.logout()

        response = self.client.get(
            self.send_url
        )

        self.assertEqual(
            response.status_code,
            302,
        )

    def test_customer_cannot_access_send_page(self):

        self.client.force_login(
            self.customer1
        )

        response = self.client.get(
            self.send_url
        )

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_provider_cannot_access_send_page(self):

        self.client.force_login(
            self.provider
        )

        response = self.client.get(
            self.send_url
        )

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_staff_cannot_access_send_page(self):

        self.client.force_login(
            self.staff
        )

        response = self.client.get(
            self.send_url
        )

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_customer_cannot_submit_broadcast(self):

        self.client.force_login(
            self.customer1
        )

        response = self.client.post(
            self.send_url,
            self.broadcast_data(),
        )

        self.assertEqual(response.status_code, 403)

        self.assertEqual(
            NotificationBroadcast.objects.count(),
            0,
        )


# ==========================================
# AJAX USER SEARCH TESTS
# ==========================================

class NotificationUserSearchTests(
    AdminNotificationTestBase
):

    def search(self, query, **kwargs):

        response = self.client.get(
            self.search_url,
            {
                "q": query,
                **kwargs,
            },
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        return response.json()

    def test_search_by_username(self):

        data = self.search("customer1")

        self.assertEqual(
            len(data["results"]),
            1,
        )

        self.assertEqual(
            data["results"][0]["username"],
            "customer1",
        )

    def test_search_by_full_name(self):

        data = self.search("محمد القحطاني")

        self.assertEqual(
            len(data["results"]),
            1,
        )

        self.assertEqual(
            str(data["results"][0]["id"]),
            str(self.customer1.pk),
        )

    def test_search_by_email(self):

        data = self.search(
            "customer2@example.com"
        )

        self.assertEqual(
            len(data["results"]),
            1,
        )

        self.assertEqual(
            data["results"][0]["username"],
            "customer2",
        )

    def test_search_by_exact_account_id(self):

        data = self.search(
            f"#{self.customer1.pk}"
        )

        self.assertEqual(
            len(data["results"]),
            1,
        )

        self.assertEqual(
            str(data["results"][0]["id"]),
            str(self.customer1.pk),
        )

    def test_search_by_numeric_account_id(self):

        data = self.search(
            str(self.customer1.pk)
        )

        ids = {
            str(user["id"])
            for user in data["results"]
        }

        self.assertIn(
            str(self.customer1.pk),
            ids,
        )

    def test_search_normalizes_whitespace(self):

        data = self.search(
            "  محمد   القحطاني  "
        )

        self.assertEqual(
            len(data["results"]),
            1,
        )

    def test_search_filters_customers(self):

        data = self.search(
            "example.com",
            role="customer",
        )

        self.assertEqual(
            len(data["results"]),
            2,
        )

        for user in data["results"]:

            self.assertEqual(
                user["role"],
                "customer",
            )

    def test_search_filters_providers(self):

        data = self.search(
            "example.com",
            role="provider",
        )

        self.assertEqual(
            len(data["results"]),
            1,
        )

        self.assertEqual(
            data["results"][0]["role"],
            "provider",
        )

    def test_search_excludes_inactive_users(self):

        data = self.search(
            "inactive_customer"
        )

        self.assertEqual(
            data["results"],
            [],
        )

    def test_search_excludes_admin(self):

        data = self.search("admin")

        self.assertEqual(
            data["results"],
            [],
        )

    def test_search_excludes_staff(self):

        data = self.search("staff")

        self.assertEqual(
            data["results"],
            [],
        )

    def test_short_text_search_returns_empty_results(self):

        data = self.search("a")

        self.assertEqual(
            data["results"],
            [],
        )

    def test_search_pagination(self):

        for number in range(12):

            User.objects.create_user(
                username=f"searchtest{number:02}",
                email=f"searchtest{number}@example.com",
                role="customer",
            )

        first_page = self.search(
            "searchtest",
            page=1,
        )

        second_page = self.search(
            "searchtest",
            page=2,
        )

        self.assertEqual(
            len(first_page["results"]),
            10,
        )

        self.assertTrue(
            first_page["has_more"]
        )

        self.assertEqual(
            len(second_page["results"]),
            2,
        )

        self.assertFalse(
            second_page["has_more"]
        )

        first_ids = {
            user["id"]
            for user in first_page["results"]
        }

        second_ids = {
            user["id"]
            for user in second_page["results"]
        }

        self.assertFalse(
            first_ids.intersection(second_ids)
        )

    def test_customer_cannot_use_search_api(self):

        self.client.force_login(
            self.customer1
        )

        response = self.client.get(
            self.search_url,
            {"q": "customer"},
        )

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_search_api_requires_get(self):

        response = self.client.post(
            self.search_url,
            {"q": "customer"},
        )

        self.assertEqual(
            response.status_code,
            405,
        )


# ==========================================
# BROADCAST CONFIRMATION TESTS
# ==========================================

class BroadcastConfirmationTests(
    AdminNotificationTestBase
):

    def test_preview_does_not_create_notifications(self):

        response, _ = self.preview_broadcast()

        self.assertEqual(
            response.context["preview_count"],
            3,
        )

        self.assertEqual(
            NotificationBroadcast.objects.count(),
            0,
        )

        self.assertEqual(
            Notification.objects.count(),
            0,
        )

    def test_preview_multiple_selected_users(self):

        response, _ = self.preview_broadcast(
            audience="individual",
            target_users=[
                self.customer1.pk,
                self.provider.pk,
            ],
        )

        self.assertEqual(
            response.context["preview_count"],
            2,
        )

        self.assertEqual(
            set(response.context["preview_users"]),
            {
                self.customer1,
                self.provider,
            },
        )

    def test_confirm_broadcast_to_all_users(self):

        broadcast = self.send_broadcast()

        self.assertEqual(
            broadcast.recipients_count,
            3,
        )

        self.assertEqual(
            broadcast.notifications.count(),
            3,
        )

    def test_confirm_multiple_selected_users(self):

        broadcast = self.send_broadcast(
            audience="individual",
            target_users=[
                self.customer1.pk,
                self.customer2.pk,
            ],
        )

        actual_ids = set(
            broadcast.notifications.values_list(
                "recipient_id",
                flat=True,
            )
        )

        self.assertEqual(
            actual_ids,
            {
                self.customer1.pk,
                self.customer2.pk,
            },
        )

        self.assertFalse(
            Notification.objects.filter(
                recipient=self.provider
            ).exists()
        )

    def test_confirm_customers_only(self):

        broadcast = self.send_broadcast(
            audience="customers"
        )

        self.assertEqual(
            broadcast.notifications.count(),
            2,
        )

    def test_confirm_providers_only(self):

        broadcast = self.send_broadcast(
            audience="providers"
        )

        self.assertEqual(
            broadcast.notifications.count(),
            1,
        )

        self.assertEqual(
            broadcast.notifications.first().recipient,
            self.provider,
        )

    def test_individual_requires_selected_users(self):

        response = self.client.post(
            self.send_url,
            self.broadcast_data(
                audience="individual",
                target_users=[],
            ),
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIn(
            "target_users",
            response.context["form"].errors,
        )

    def test_inactive_user_selection_is_rejected(self):

        response = self.client.post(
            self.send_url,
            self.broadcast_data(
                audience="individual",
                target_users=[
                    self.inactive_user.pk
                ],
            ),
        )

        self.assertIn(
            "target_users",
            response.context["form"].errors,
        )

        self.assertEqual(
            NotificationBroadcast.objects.count(),
            0,
        )

    def test_admin_selection_is_rejected(self):

        response = self.client.post(
            self.send_url,
            self.broadcast_data(
                audience="individual",
                target_users=[
                    self.admin.pk
                ],
            ),
        )

        self.assertIn(
            "target_users",
            response.context["form"].errors,
        )

    def test_cannot_send_without_confirmation_token(self):

        response = self.client.post(
            self.send_url,
            self.broadcast_data(
                action="send"
            ),
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertTrue(
            response.context["form"].non_field_errors()
        )

        self.assertEqual(
            NotificationBroadcast.objects.count(),
            0,
        )

    def test_invalid_confirmation_token_is_rejected(self):

        response = self.client.post(
            self.send_url,
            self.broadcast_data(
                action="send",
                confirmation_token="invalid-token",
            ),
        )

        self.assertTrue(
            response.context["form"].non_field_errors()
        )

        self.assertEqual(
            NotificationBroadcast.objects.count(),
            0,
        )

    def test_changed_title_requires_new_preview(self):

        _, data = self.preview_broadcast()

        data["title"] = "Changed title"

        response = self.client.post(
            self.send_url,
            data,
        )

        self.assertTrue(
            response.context["form"].non_field_errors()
        )

        self.assertEqual(
            NotificationBroadcast.objects.count(),
            0,
        )

    def test_changed_message_requires_new_preview(self):

        _, data = self.preview_broadcast()

        data["message"] = "Changed message"

        response = self.client.post(
            self.send_url,
            data,
        )

        self.assertTrue(
            response.context["form"].non_field_errors()
        )

        self.assertEqual(
            NotificationBroadcast.objects.count(),
            0,
        )

    def test_changed_recipients_with_same_count_are_rejected(self):

        _, data = self.preview_broadcast(
            audience="individual",
            target_users=[
                self.customer1.pk,
                self.customer2.pk,
            ],
        )

        # Same number of recipients, different users.

        data["target_users"] = [
            self.customer1.pk,
            self.provider.pk,
        ]

        response = self.client.post(
            self.send_url,
            data,
        )

        self.assertTrue(
            response.context["form"].non_field_errors()
        )

        self.assertEqual(
            NotificationBroadcast.objects.count(),
            0,
        )

    def test_recipient_deactivation_after_preview(self):

        _, data = self.preview_broadcast(
            audience="all"
        )

        self.customer1.is_active = False

        self.customer1.save(
            update_fields=["is_active"]
        )

        response = self.client.post(
            self.send_url,
            data,
        )

        self.assertTrue(
            response.context["form"].non_field_errors()
        )

        self.assertEqual(
            NotificationBroadcast.objects.count(),
            0,
        )

    def test_repeated_confirmation_does_not_duplicate_broadcast(self):

        _, data = self.preview_broadcast()

        first_response = self.client.post(
            self.send_url,
            data,
        )

        second_response = self.client.post(
            self.send_url,
            data,
        )

        self.assertEqual(
            first_response.status_code,
            302,
        )

        self.assertEqual(
            second_response.status_code,
            302,
        )

        self.assertEqual(
            NotificationBroadcast.objects.count(),
            1,
        )

        self.assertEqual(
            Notification.objects.count(),
            3,
        )

    def test_broadcast_requires_csrf_token(self):

        csrf_client = Client(
            enforce_csrf_checks=True
        )

        csrf_client.force_login(self.admin)

        response = csrf_client.post(
            self.send_url,
            self.broadcast_data(),
        )

        self.assertEqual(
            response.status_code,
            403,
        )


# ==========================================
# ADMIN NOTIFICATION INBOX TESTS
# ==========================================

class AdminNotificationInboxTests(
    AdminNotificationTestBase
):

    def test_admin_only_sees_own_notifications(self):

        create_notification(
            recipient=self.admin,
            title="Admin notification",
            message="Admin message",
        )

        create_notification(
            recipient=self.customer1,
            title="Customer private notification",
            message="Private message",
        )

        response = self.client.get(
            reverse("dashboard:notifications_list")
        )

        self.assertContains(
            response,
            "Admin notification",
        )

        self.assertNotContains(
            response,
            "Customer private notification",
        )

    def test_admin_cannot_read_customer_notification(self):

        notification = create_notification(
            recipient=self.customer1,
            title="Customer notification",
            message="Private message",
        )

        response = self.client.post(
            reverse(
                "dashboard:notification_read",
                kwargs={"pk": notification.pk},
            )
        )

        self.assertEqual(
            response.status_code,
            404,
        )

        notification.refresh_from_db()

        self.assertFalse(notification.is_read)

    def test_admin_can_mark_own_notification_as_read(self):

        notification = create_notification(
            recipient=self.admin,
            title="Admin notification",
            message="Admin message",
        )

        response = self.client.post(
            reverse(
                "dashboard:notification_read",
                kwargs={"pk": notification.pk},
            )
        )

        self.assertEqual(
            response.status_code,
            302,
        )

        notification.refresh_from_db()

        self.assertTrue(notification.is_read)


# ==========================================
# BROADCAST HISTORY TESTS
# ==========================================

class BroadcastHistoryTests(
    AdminNotificationTestBase
):

    def test_broadcast_appears_in_history(self):

        broadcast = self.send_broadcast()

        response = self.client.get(
            reverse("dashboard:broadcasts_list")
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertContains(
            response,
            broadcast.title,
        )

    def test_broadcast_detail_displays_recipients(self):

        broadcast = self.send_broadcast()

        response = self.client.get(
            reverse(
                "dashboard:broadcast_detail",
                kwargs={"pk": broadcast.pk},
            )
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            len(response.context["page_obj"]),
            3,
        )

    def test_broadcast_read_statistics(self):

        broadcast = self.send_broadcast()

        notification = broadcast.notifications.get(
            recipient=self.customer1
        )

        mark_as_read(notification)

        response = self.client.get(
            reverse(
                "dashboard:broadcast_detail",
                kwargs={"pk": broadcast.pk},
            )
        )

        statistics = response.context["statistics"]

        self.assertEqual(
            statistics["read_count"],
            1,
        )

        self.assertEqual(
            statistics["unread_count"],
            2,
        )

        self.assertEqual(
            response.context["read_percentage"],
            33.3,
        )

    def test_all_recipients_read_percentage(self):

        broadcast = self.send_broadcast()

        for notification in broadcast.notifications.all():

            mark_as_read(notification)

        response = self.client.get(
            reverse(
                "dashboard:broadcast_detail",
                kwargs={"pk": broadcast.pk},
            )
        )

        self.assertEqual(
            response.context["read_percentage"],
            100,
        )

    def test_customer_cannot_view_broadcast_history(self):

        self.client.force_login(
            self.customer1
        )

        response = self.client.get(
            reverse("dashboard:broadcasts_list")
        )

        self.assertEqual(
            response.status_code,
            403,
        )