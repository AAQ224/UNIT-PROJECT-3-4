
import uuid
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from .models import Notification, NotificationBroadcast

from .services import (
    create_notification,
    get_unread_count,
    mark_as_read,
    mark_all_as_read,
    is_safe_notification_url,
    get_eligible_users,
    get_broadcast_recipients,
    recipients_fingerprint,
    create_broadcast,
    normalize_deduplication_key,
)


User = get_user_model()


# ==========================================
# NOTIFICATION TEST DATA
# ==========================================

class NotificationTestBase(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.admin = User.objects.create_superuser(
            username="notification_admin",
            email="admin@example.com",
            password="TestPassword123!",
        )

        cls.customer1 = User.objects.create_user(
            username="customer1",
            email="customer1@example.com",
            role="customer",
        )

        cls.customer2 = User.objects.create_user(
            username="customer2",
            email="customer2@example.com",
            role="customer",
        )

        cls.provider = User.objects.create_user(
            username="provider1",
            email="provider1@example.com",
            role="provider",
        )

        cls.inactive_user = User.objects.create_user(
            username="inactive1",
            email="inactive1@example.com",
            role="customer",
            is_active=False,
        )

        cls.staff = User.objects.create_user(
            username="staff1",
            email="staff1@example.com",
            role="customer",
            is_staff=True,
        )

    def make_notification(self, recipient=None, **kwargs):

        data = {
            "recipient": recipient or self.customer1,
            "title": "Test notification",
            "message": "Notification content",
            "notification_type": Notification.Type.GENERAL,
        }

        data.update(kwargs)

        return create_notification(**data)

    def make_broadcast(
        self,
        audience="all",
        target_users=None,
        **kwargs,
    ):

        recipients = get_broadcast_recipients(
            audience=audience,
            target_users=target_users,
        )

        recipient_ids = list(
            recipients.values_list("pk", flat=True)
        )

        data = {
            "sender": self.admin,
            "audience": audience,
            "title": "Test broadcast",
            "message": "Broadcast content",
            "notification_type": Notification.Type.SYSTEM,
            "confirmation_id": uuid.uuid4(),
            "expected_fingerprint": recipients_fingerprint(
                recipient_ids
            ),
            "target_users": target_users,
        }

        data.update(kwargs)

        return create_broadcast(**data)


# ==========================================
# NOTIFICATION SERVICE TESTS
# ==========================================

class NotificationServiceTests(NotificationTestBase):

    def test_create_notification(self):

        notification = self.make_notification()

        self.assertEqual(
            notification.recipient,
            self.customer1,
        )

        self.assertEqual(
            notification.title,
            "Test notification",
        )

        self.assertFalse(notification.is_read)

        self.assertIsNone(notification.read_at)

    def test_notification_with_sender(self):

        notification = self.make_notification(
            sender=self.admin
        )

        self.assertEqual(
            notification.sender,
            self.admin,
        )

    def test_notification_with_named_url(self):

        notification = self.make_notification(
            url_name="main:index"
        )

        self.assertEqual(
            notification.target_url,
            reverse("main:index"),
        )

    def test_invalid_notification_type(self):

        with self.assertRaises(ValidationError):

            self.make_notification(
                notification_type="invalid_type"
            )

    def test_empty_notification_title(self):

        with self.assertRaises(ValidationError):

            self.make_notification(title="")

    def test_notification_title_max_length(self):

        with self.assertRaises(ValidationError):

            self.make_notification(
                title="A" * 151
            )

    def test_unread_count(self):

        self.make_notification()
        self.make_notification()

        self.assertEqual(
            get_unread_count(self.customer1),
            2,
        )

    def test_unread_count_is_user_specific(self):

        self.make_notification(
            recipient=self.customer1
        )

        self.make_notification(
            recipient=self.customer2
        )

        self.assertEqual(
            get_unread_count(self.customer1),
            1,
        )

        self.assertEqual(
            get_unread_count(self.provider),
            0,
        )

    def test_mark_notification_as_read(self):

        notification = self.make_notification()

        mark_as_read(notification)

        notification.refresh_from_db()

        self.assertTrue(notification.is_read)

        self.assertIsNotNone(notification.read_at)

    def test_read_timestamp_does_not_change(self):

        notification = self.make_notification()

        mark_as_read(notification)

        first_read_at = notification.read_at

        mark_as_read(notification)

        notification.refresh_from_db()

        self.assertEqual(
            notification.read_at,
            first_read_at,
        )

    def test_mark_all_notifications_as_read(self):

        self.make_notification()
        self.make_notification()
        self.make_notification()

        updated_count = mark_all_as_read(
            self.customer1
        )

        self.assertEqual(updated_count, 3)

        self.assertEqual(
            get_unread_count(self.customer1),
            0,
        )

    def test_mark_all_only_affects_current_user(self):

        self.make_notification(
            recipient=self.customer1
        )

        other_notification = self.make_notification(
            recipient=self.customer2
        )

        mark_all_as_read(self.customer1)

        other_notification.refresh_from_db()

        self.assertFalse(
            other_notification.is_read
        )

    def test_read_notification_excluded_from_count(self):

        notification = self.make_notification()

        self.make_notification()

        mark_as_read(notification)

        self.assertEqual(
            get_unread_count(self.customer1),
            1,
        )


# ==========================================
# NOTIFICATION URL SECURITY
# ==========================================

class NotificationURLTests(TestCase):

    def test_internal_url_is_allowed(self):

        self.assertTrue(
            is_safe_notification_url(
                "/dashboard/"
            )
        )

    def test_external_url_is_rejected(self):

        self.assertFalse(
            is_safe_notification_url(
                "https://example.com/"
            )
        )

    def test_protocol_relative_url_is_rejected(self):

        self.assertFalse(
            is_safe_notification_url(
                "//example.com/"
            )
        )

    def test_backslash_url_is_rejected(self):

        self.assertFalse(
            is_safe_notification_url(
                "/\\example.com/"
            )
        )

    def test_javascript_url_is_rejected(self):

        self.assertFalse(
            is_safe_notification_url(
                "javascript:alert(1)"
            )
        )

    def test_empty_url_is_rejected(self):

        self.assertFalse(
            is_safe_notification_url("")
        )


# ==========================================
# NOTIFICATION VIEW TESTS
# ==========================================

class NotificationViewTests(NotificationTestBase):

    def test_guest_cannot_access_notifications(self):

        response = self.client.get(
            reverse("notifications:list")
        )

        self.assertEqual(
            response.status_code,
            302,
        )

    def test_customer_can_access_notifications(self):

        self.client.force_login(self.customer1)

        response = self.client.get(
            reverse("notifications:list")
        )

        self.assertEqual(
            response.status_code,
            200,
        )

    def test_provider_can_access_notifications(self):

        self.client.force_login(self.provider)

        response = self.client.get(
            reverse("notifications:list")
        )

        self.assertEqual(
            response.status_code,
            200,
        )

    def test_user_only_sees_own_notifications(self):

        self.make_notification(
            recipient=self.customer1,
            title="My private notification",
        )

        self.make_notification(
            recipient=self.customer2,
            title="Other private notification",
        )

        self.client.force_login(self.customer1)

        response = self.client.get(
            reverse("notifications:list")
        )

        self.assertContains(
            response,
            "My private notification",
        )

        self.assertNotContains(
            response,
            "Other private notification",
        )

    def test_user_can_read_own_notification(self):

        notification = self.make_notification()

        self.client.force_login(self.customer1)

        response = self.client.post(
            reverse(
                "notifications:read",
                kwargs={"pk": notification.pk},
            )
        )

        notification.refresh_from_db()

        self.assertEqual(response.status_code, 302)

        self.assertTrue(notification.is_read)

    def test_user_cannot_read_other_users_notification(self):

        notification = self.make_notification(
            recipient=self.customer2
        )

        self.client.force_login(self.customer1)

        response = self.client.post(
            reverse(
                "notifications:read",
                kwargs={"pk": notification.pk},
            )
        )

        notification.refresh_from_db()

        self.assertEqual(response.status_code, 404)

        self.assertFalse(notification.is_read)

    def test_get_cannot_mark_notification_as_read(self):

        notification = self.make_notification()

        self.client.force_login(self.customer1)

        response = self.client.get(
            reverse(
                "notifications:read",
                kwargs={"pk": notification.pk},
            )
        )

        notification.refresh_from_db()

        self.assertEqual(response.status_code, 405)

        self.assertFalse(notification.is_read)

    def test_mark_all_requires_post(self):

        self.client.force_login(self.customer1)

        response = self.client.get(
            reverse("notifications:read_all")
        )

        self.assertEqual(response.status_code, 405)

    def test_mark_all_view(self):

        self.make_notification()
        self.make_notification()

        self.client.force_login(self.customer1)

        response = self.client.post(
            reverse("notifications:read_all")
        )

        self.assertEqual(response.status_code, 302)

        self.assertEqual(
            get_unread_count(self.customer1),
            0,
        )

    def test_unread_filter(self):

        unread = self.make_notification(
            title="Unread notification"
        )

        read = self.make_notification(
            title="Read notification"
        )

        mark_as_read(read)

        self.client.force_login(self.customer1)

        response = self.client.get(
            reverse("notifications:list"),
            {"status": "unread"},
        )

        notifications = list(
            response.context["page_obj"]
        )

        self.assertEqual(
            notifications,
            [unread],
        )

    def test_read_filter(self):

        read = self.make_notification()

        mark_as_read(read)

        self.make_notification()

        self.client.force_login(self.customer1)

        response = self.client.get(
            reverse("notifications:list"),
            {"status": "read"},
        )

        self.assertEqual(
            list(response.context["page_obj"]),
            [read],
        )

    def test_external_redirect_is_blocked(self):

        notification = self.make_notification()

        notification.target_url = (
            "https://example.com/"
        )

        notification.save(
            update_fields=["target_url"]
        )

        self.client.force_login(self.customer1)

        response = self.client.post(
            reverse(
                "notifications:read",
                kwargs={"pk": notification.pk},
            )
        )

        self.assertRedirects(
            response,
            reverse("notifications:list"),
            fetch_redirect_response=False,
        )


# ==========================================
# BROADCAST SERVICE TESTS
# ==========================================

class BroadcastServiceTests(NotificationTestBase):

    def test_eligible_users(self):

        users = get_eligible_users()

        self.assertEqual(
            set(users),
            {
                self.customer1,
                self.customer2,
                self.provider,
            },
        )

    def test_broadcast_to_all_users(self):

        broadcast = self.make_broadcast()

        self.assertEqual(
            broadcast.recipients_count,
            3,
        )

        self.assertEqual(
            broadcast.notifications.count(),
            3,
        )

    def test_broadcast_to_customers_only(self):

        broadcast = self.make_broadcast(
            audience="customers"
        )

        recipient_ids = set(
            broadcast.notifications.values_list(
                "recipient_id",
                flat=True,
            )
        )

        self.assertEqual(
            recipient_ids,
            {
                self.customer1.pk,
                self.customer2.pk,
            },
        )

    def test_broadcast_to_providers_only(self):

        broadcast = self.make_broadcast(
            audience="providers"
        )

        self.assertEqual(
            broadcast.recipients_count,
            1,
        )

        self.assertEqual(
            broadcast.notifications.first().recipient,
            self.provider,
        )

    def test_broadcast_to_single_user(self):

        broadcast = self.make_broadcast(
            audience="individual",
            target_users=[self.customer1],
        )

        self.assertEqual(
            broadcast.recipients_count,
            1,
        )

        self.assertEqual(
            broadcast.target_user,
            self.customer1,
        )

    def test_broadcast_to_multiple_users(self):

        broadcast = self.make_broadcast(
            audience="individual",
            target_users=[
                self.customer1,
                self.customer2,
            ],
        )

        self.assertEqual(
            broadcast.recipients_count,
            2,
        )

        self.assertEqual(
            set(
                broadcast.notifications.values_list(
                    "recipient_id",
                    flat=True,
                )
            ),
            {
                self.customer1.pk,
                self.customer2.pk,
            },
        )

    def test_broadcast_to_mixed_roles(self):

        broadcast = self.make_broadcast(
            audience="individual",
            target_users=[
                self.customer1,
                self.provider,
            ],
        )

        self.assertEqual(
            set(
                broadcast.notifications.values_list(
                    "recipient_id",
                    flat=True,
                )
            ),
            {
                self.customer1.pk,
                self.provider.pk,
            },
        )

    def test_duplicate_recipients_are_removed(self):

        broadcast = self.make_broadcast(
            audience="individual",
            target_users=[
                self.customer1,
                self.customer1,
                self.customer2,
            ],
        )

        self.assertEqual(
            broadcast.recipients_count,
            2,
        )

        self.assertEqual(
            broadcast.notifications.count(),
            2,
        )

    def test_inactive_user_cannot_receive_broadcast(self):

        with self.assertRaises(ValidationError):

            self.make_broadcast(
                audience="individual",
                target_users=[
                    self.customer1,
                    self.inactive_user,
                ],
            )

        self.assertEqual(
            NotificationBroadcast.objects.count(),
            0,
        )

    def test_customer_cannot_create_broadcast(self):

        with self.assertRaises(PermissionDenied):

            self.make_broadcast(
                sender=self.customer1
            )

    def test_provider_cannot_create_broadcast(self):

        with self.assertRaises(PermissionDenied):

            self.make_broadcast(
                sender=self.provider
            )

    def test_staff_cannot_create_broadcast(self):

        with self.assertRaises(PermissionDenied):

            self.make_broadcast(
                sender=self.staff
            )

    def test_empty_recipient_selection(self):

        with self.assertRaises(ValidationError):

            self.make_broadcast(
                audience="individual",
                target_users=[],
            )

    def test_invalid_audience(self):

        with self.assertRaises(ValidationError):

            self.make_broadcast(
                audience="invalid"
            )

    def test_invalid_broadcast_type(self):

        with self.assertRaises(ValidationError):

            self.make_broadcast(
                notification_type="invalid"
            )

    def test_empty_broadcast_message(self):

        with self.assertRaises(ValidationError):

            self.make_broadcast(message=" ")

    def test_changed_recipients_are_rejected(self):

        with self.assertRaises(ValidationError):

            self.make_broadcast(
                audience="individual",
                target_users=[self.customer2],
                expected_fingerprint=recipients_fingerprint(
                    [self.customer1.pk]
                ),
            )

        self.assertEqual(
            NotificationBroadcast.objects.count(),
            0,
        )

    def test_fingerprint_ignores_order_and_duplicates(self):

        first = recipients_fingerprint(
            [1, 2, 3]
        )

        second = recipients_fingerprint(
            [3, 1, 2, 2]
        )

        self.assertEqual(first, second)

    def test_different_recipients_have_different_fingerprints(self):

        self.assertNotEqual(
            recipients_fingerprint([1, 2]),
            recipients_fingerprint([1, 3]),
        )

    def test_duplicate_confirmation_does_not_resend(self):

        confirmation_id = uuid.uuid4()

        first = self.make_broadcast(
            confirmation_id=confirmation_id
        )

        second = self.make_broadcast(
            confirmation_id=confirmation_id
        )

        self.assertEqual(
            first.pk,
            second.pk,
        )

        self.assertEqual(
            NotificationBroadcast.objects.count(),
            1,
        )

        self.assertEqual(
            Notification.objects.count(),
            3,
        )


# ==========================================
# NOTIFICATION DEDUPLICATION TESTS
# ==========================================

class NotificationDeduplicationTests(NotificationTestBase):

    def test_notification_with_deduplication_key(self):

        notification = self.make_notification(
            deduplication_key="booking:101:created",
        )

        notification.refresh_from_db()

        self.assertEqual(
            notification.deduplication_key,
            "booking:101:created",
        )

    def test_duplicate_key_returns_existing_notification(self):

        first = self.make_notification(
            deduplication_key="booking:101:confirmed",
        )

        second = self.make_notification(
            deduplication_key="booking:101:confirmed",
        )

        self.assertEqual(first.pk, second.pk)

        self.assertEqual(
            Notification.objects.count(),
            1,
        )

    def test_same_key_is_allowed_for_different_recipients(self):

        first = self.make_notification(
            recipient=self.customer1,
            deduplication_key="booking:101:cancelled",
        )

        second = self.make_notification(
            recipient=self.provider,
            deduplication_key="booking:101:cancelled",
        )

        self.assertNotEqual(first.pk, second.pk)

        self.assertEqual(
            Notification.objects.count(),
            2,
        )

    def test_different_keys_are_allowed_for_same_recipient(self):

        first = self.make_notification(
            deduplication_key="booking:101:created",
        )

        second = self.make_notification(
            deduplication_key="booking:101:confirmed",
        )

        self.assertNotEqual(first.pk, second.pk)

        self.assertEqual(
            Notification.objects.count(),
            2,
        )

    def test_notifications_without_keys_are_not_deduplicated(self):

        first = self.make_notification()

        second = self.make_notification()

        self.assertNotEqual(first.pk, second.pk)

        self.assertIsNone(first.deduplication_key)

        self.assertIsNone(second.deduplication_key)

        self.assertEqual(
            Notification.objects.count(),
            2,
        )

    def test_empty_keys_are_normalized_to_none(self):

        for key in (None, "", " ", "   "):

            with self.subTest(key=key):

                self.assertIsNone(
                    normalize_deduplication_key(key)
                )

                notification = self.make_notification(
                    deduplication_key=key,
                )

                self.assertIsNone(
                    notification.deduplication_key
                )

        self.assertEqual(
            Notification.objects.count(),
            4,
        )

    def test_key_whitespace_is_normalized(self):

        first = self.make_notification(
            deduplication_key="  booking:101:confirmed  ",
        )

        second = self.make_notification(
            deduplication_key="booking:101:confirmed",
        )

        self.assertEqual(
            first.deduplication_key,
            "booking:101:confirmed",
        )

        self.assertEqual(first.pk, second.pk)

        self.assertEqual(
            Notification.objects.count(),
            1,
        )

    def test_key_maximum_length_is_allowed(self):

        key = "a" * 180

        notification = self.make_notification(
            deduplication_key=key,
        )

        self.assertEqual(
            notification.deduplication_key,
            key,
        )

    def test_key_exceeding_maximum_length_is_rejected(self):

        with self.assertRaises(ValidationError):

            self.make_notification(
                deduplication_key="a" * 181,
            )

        self.assertEqual(
            Notification.objects.count(),
            0,
        )

    def test_non_string_keys_are_rejected(self):

        for key in (123, True, [], {}):

            with self.subTest(key=key):

                with self.assertRaises(ValidationError):

                    self.make_notification(
                        deduplication_key=key,
                    )

        self.assertEqual(
            Notification.objects.count(),
            0,
        )

    def test_duplicate_preserves_original_content(self):

        first = self.make_notification(
            title="Original title",
            message="Original message",
            deduplication_key="booking:101:confirmed",
        )

        second = self.make_notification(
            title="Different title",
            message="Different message",
            deduplication_key="booking:101:confirmed",
        )

        self.assertEqual(first.pk, second.pk)

        self.assertEqual(
            second.title,
            "Original title",
        )

        self.assertEqual(
            second.message,
            "Original message",
        )

        self.assertEqual(
            first.created_at,
            second.created_at,
        )

    def test_duplicate_preserves_read_status(self):

        first = self.make_notification(
            deduplication_key="booking:101:confirmed",
        )

        mark_as_read(first)

        original_read_at = first.read_at

        second = self.make_notification(
            deduplication_key="booking:101:confirmed",
        )

        self.assertEqual(first.pk, second.pk)

        self.assertTrue(second.is_read)

        self.assertEqual(
            second.read_at,
            original_read_at,
        )

        self.assertEqual(
            get_unread_count(self.customer1),
            0,
        )

    def test_invalid_content_is_not_hidden_by_existing_key(self):

        self.make_notification(
            deduplication_key="booking:101:confirmed",
        )

        with self.assertRaises(ValidationError):

            self.make_notification(
                title="",
                deduplication_key="booking:101:confirmed",
            )

        self.assertEqual(
            Notification.objects.count(),
            1,
        )

    def test_database_constraint_prevents_duplicate_keys(self):

        self.make_notification(
            deduplication_key="booking:101:confirmed",
        )

        with self.assertRaises(IntegrityError):

            with transaction.atomic():

                Notification.objects.create(
                    recipient=self.customer1,
                    title="Duplicate notification",
                    message="Duplicate content",
                    deduplication_key="booking:101:confirmed",
                )

        self.assertEqual(
            Notification.objects.count(),
            1,
        )

    def test_notification_rolls_back_with_outer_transaction(self):

        with self.assertRaises(RuntimeError):

            with transaction.atomic():

                self.make_notification(
                    deduplication_key="booking:101:confirmed",
                )

                raise RuntimeError(
                    "Simulated business operation failure"
                )

        self.assertFalse(
            Notification.objects.filter(
                deduplication_key="booking:101:confirmed",
            ).exists()
        )

    # ==========================================
    # INTEGRITY ERROR RECOVERY
    # ==========================================

    def test_integrity_error_recovers_existing_notification(self):

        key = "booking:101:confirmed"

        existing = self.make_notification(
            deduplication_key=key,
        )

        original_filter = Notification.objects.filter

        lookup_count = 0

        def simulated_filter(*args, **kwargs):

            nonlocal lookup_count

            if kwargs.get("deduplication_key") == key:

                lookup_count += 1

                if lookup_count == 1:

                    return Notification.objects.none()

            return original_filter(*args, **kwargs)

        with patch.object(
            Notification.objects,
            "filter",
            side_effect=simulated_filter,
        ):

            result = self.make_notification(
                deduplication_key=key,
            )

        self.assertEqual(
            result.pk,
            existing.pk,
        )

        self.assertGreaterEqual(
            lookup_count,
            2,
        )

        self.assertEqual(
            Notification.objects.count(),
            1,
        )

    def test_unrelated_integrity_error_is_not_suppressed(self):

        with patch.object(
            Notification,
            "save",
            side_effect=IntegrityError(
                "Simulated unrelated database error"
            ),
        ):

            with self.assertRaises(IntegrityError):

                self.make_notification(
                    deduplication_key="booking:102:created",
                )

        self.assertEqual(
            Notification.objects.count(),
            0,
        )
