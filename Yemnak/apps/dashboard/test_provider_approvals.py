
from unittest.mock import patch

from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.notifications.models import Notification
from apps.providers.models import ProviderProfile
from apps.providers.verification import get_verification_state

from .provider_services import (
    approve_provider,
    reject_provider,
    suspend_provider,
    reactivate_provider,
    request_provider_reverification,
    create_provider_review_token,
)


class ProviderApprovalServicesTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        User = get_user_model()

        # ======================================
        # ADMIN ACCOUNTS
        # ======================================

        cls.admin = User.objects.create_superuser(
            username="approval_admin",
            email="approval_admin@example.com",
            password="TestPassword123!",
        )

        cls.inactive_admin = User.objects.create_superuser(
            username="inactive_approval_admin",
            email="inactive_admin@example.com",
            password="TestPassword123!",
            is_active=False,
        )

        cls.staff_user = User.objects.create_user(
            username="approval_staff",
            email="approval_staff@example.com",
            password="TestPassword123!",
            is_staff=True,
        )

        # ======================================
        # CUSTOMER ACCOUNT
        # ======================================

        cls.customer = User.objects.create_user(
            username="approval_customer",
            email="approval_customer@example.com",
            password="TestPassword123!",
            role=User.Role.CUSTOMER,
        )

        # ======================================
        # PROVIDER ACCOUNTS
        # ======================================

        cls.provider_user = User.objects.create_user(
            username="approval_provider",
            email="approval_provider@example.com",
            password="TestPassword123!",
            role=User.Role.PROVIDER,
        )

        cls.other_provider_user = User.objects.create_user(
            username="other_approval_provider",
            email="other_provider@example.com",
            password="TestPassword123!",
            role=User.Role.PROVIDER,
        )

        # ======================================
        # SUBMITTED PROVIDER
        # ======================================

        cls.provider = ProviderProfile.objects.create(
            user=cls.provider_user,
            business_name="ضيافة الاختبار",
            description="مزود خدمات تجريبي للاختبارات.",
            city="الرياض",
            address="حي الياسمين",
            coverage_radius_km=50,
            phone="0501234567",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=(
                ProviderProfile.Verification.PENDING
            ),
            verification_submitted_at=timezone.now(),
        )

        # ======================================
        # DRAFT PROVIDER
        # ======================================

        cls.other_provider = ProviderProfile.objects.create(
            user=cls.other_provider_user,
            business_name="مزود الاختبار الثاني",
            description="ملف تجريبي لم يقدم للاعتماد.",
            city="الدمام",
            address="حي الشاطئ",
            coverage_radius_km=30,
            phone="0512345678",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=(
                ProviderProfile.Verification.PENDING
            ),
            verification_submitted_at=None,
        )

    # ==========================================
    # SHARED HELPERS
    # ==========================================

    def get_provider_logs(self, provider=None):

        provider = provider or self.provider

        content_type = ContentType.objects.get_for_model(
            ProviderProfile
        )

        return LogEntry.objects.filter(
            content_type=content_type,
            object_id=str(provider.pk),
        )

    def get_provider_notifications(self):

        return Notification.objects.filter(
            recipient=self.provider_user,
            notification_type=Notification.Type.PROVIDER,
        )

    def approve_current_provider(self):

        return approve_provider(
            actor=self.admin,
            provider_id=self.provider.pk,
        )

    # ==========================================
    # APPROVE PROVIDER
    # ==========================================

    def test_approve_submitted_provider(self):

        result = self.approve_current_provider()

        self.provider.refresh_from_db()

        self.assertEqual(
            result.pk,
            self.provider.pk,
        )

        self.assertEqual(
            self.provider.verification_status,
            ProviderProfile.Verification.APPROVED,
        )

        self.assertEqual(
            self.provider.verification_updated_by_id,
            self.admin.pk,
        )

        self.assertIsNotNone(
            self.provider.verification_updated_at
        )

        self.assertEqual(
            self.provider.rejection_reason,
            "",
        )

        self.assertEqual(
            self.provider.status,
            ProviderProfile.Status.ACTIVE,
        )

    def test_cannot_approve_draft_provider(self):

        with self.assertRaises(ValidationError):

            approve_provider(
                actor=self.admin,
                provider_id=self.other_provider.pk,
            )

        self.other_provider.refresh_from_db()

        self.assertEqual(
            get_verification_state(self.other_provider),
            "draft",
        )

    def test_cannot_approve_already_approved_provider(self):

        self.approve_current_provider()

        with self.assertRaises(ValidationError):

            self.approve_current_provider()

        self.assertEqual(
            self.get_provider_notifications().count(),
            1,
        )

        self.assertEqual(
            self.get_provider_logs().count(),
            1,
        )

    def test_cannot_approve_ineligible_account(self):

        self.provider_user.is_active = False

        self.provider_user.save(
            update_fields=["is_active"]
        )

        with self.assertRaises(ValidationError):

            self.approve_current_provider()

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.verification_status,
            ProviderProfile.Verification.PENDING,
        )

    def test_approval_revalidates_required_data(self):

        ProviderProfile.objects.filter(
            pk=self.provider.pk,
        ).update(
            description="",
        )

        with self.assertRaises(ValidationError):

            self.approve_current_provider()

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.verification_status,
            ProviderProfile.Verification.PENDING,
        )

        self.assertEqual(
            self.get_provider_notifications().count(),
            0,
        )

    # ==========================================
    # REJECT PROVIDER
    # ==========================================

    def test_reject_submitted_provider(self):

        reject_provider(
            actor=self.admin,
            provider_id=self.provider.pk,
            reason="يرجى تحديث البيانات التجارية.",
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.verification_status,
            ProviderProfile.Verification.REJECTED,
        )

        self.assertEqual(
            self.provider.rejection_reason,
            "يرجى تحديث البيانات التجارية.",
        )

        self.assertEqual(
            self.provider.verification_updated_by_id,
            self.admin.pk,
        )

        self.assertEqual(
            self.provider.status,
            ProviderProfile.Status.ACTIVE,
        )

    def test_rejection_requires_reason(self):

        for reason in ("", "   ", None):

            with self.subTest(reason=reason):

                with self.assertRaises(ValidationError):

                    reject_provider(
                        actor=self.admin,
                        provider_id=self.provider.pk,
                        reason=reason,
                    )

        self.assertEqual(
            self.get_provider_notifications().count(),
            0,
        )

    def test_cannot_reject_draft_provider(self):

        with self.assertRaises(ValidationError):

            reject_provider(
                actor=self.admin,
                provider_id=self.other_provider.pk,
                reason="سبب تجريبي.",
            )

    def test_reason_length_is_limited(self):

        with self.assertRaises(ValidationError):

            reject_provider(
                actor=self.admin,
                provider_id=self.provider.pk,
                reason="a" * 1001,
            )

    # ==========================================
    # SUSPEND PROVIDER
    # ==========================================

    def test_suspend_provider(self):

        suspend_provider(
            actor=self.admin,
            provider_id=self.provider.pk,
            reason="مخالفة شروط المنصة.",
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.status,
            ProviderProfile.Status.SUSPENDED,
        )

        self.assertEqual(
            self.provider.suspension_reason,
            "مخالفة شروط المنصة.",
        )

        self.assertEqual(
            self.provider.status_updated_by_id,
            self.admin.pk,
        )

        self.assertIsNotNone(
            self.provider.status_updated_at
        )

    def test_suspension_preserves_verification(self):

        self.approve_current_provider()

        suspend_provider(
            actor=self.admin,
            provider_id=self.provider.pk,
            reason="مراجعة نشاط الحساب.",
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.verification_status,
            ProviderProfile.Verification.APPROVED,
        )

        self.assertEqual(
            self.provider.status,
            ProviderProfile.Status.SUSPENDED,
        )

        self.assertFalse(
            self.provider.is_approved
        )

    def test_suspension_requires_reason(self):

        with self.assertRaises(ValidationError):

            suspend_provider(
                actor=self.admin,
                provider_id=self.provider.pk,
                reason=" ",
            )

    def test_cannot_suspend_twice(self):

        suspend_provider(
            actor=self.admin,
            provider_id=self.provider.pk,
            reason="سبب الإيقاف.",
        )

        with self.assertRaises(ValidationError):

            suspend_provider(
                actor=self.admin,
                provider_id=self.provider.pk,
                reason="سبب جديد.",
            )

        self.assertEqual(
            self.get_provider_notifications().count(),
            1,
        )

    # ==========================================
    # REACTIVATE PROVIDER
    # ==========================================

    def test_reactivate_suspended_provider(self):

        suspend_provider(
            actor=self.admin,
            provider_id=self.provider.pk,
            reason="إيقاف مؤقت.",
        )

        reactivate_provider(
            actor=self.admin,
            provider_id=self.provider.pk,
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.status,
            ProviderProfile.Status.ACTIVE,
        )

        self.assertEqual(
            self.provider.suspension_reason,
            "",
        )

        self.assertEqual(
            self.provider.verification_status,
            ProviderProfile.Verification.PENDING,
        )

    def test_cannot_reactivate_active_provider(self):

        with self.assertRaises(ValidationError):

            reactivate_provider(
                actor=self.admin,
                provider_id=self.provider.pk,
            )

    # ==========================================
    # REVERIFICATION
    # ==========================================

    def test_request_provider_reverification(self):

        self.approve_current_provider()

        request_provider_reverification(
            actor=self.admin,
            provider_id=self.provider.pk,
            reason="مطلوب تحديث الوثائق والبيانات.",
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.verification_status,
            ProviderProfile.Verification.PENDING,
        )

        self.assertIsNone(
            self.provider.verification_submitted_at
        )

        self.assertEqual(
            get_verification_state(self.provider),
            "draft",
        )

        self.assertEqual(
            self.provider.status,
            ProviderProfile.Status.ACTIVE,
        )

    def test_reverification_requires_approved_provider(self):

        with self.assertRaises(ValidationError):

            request_provider_reverification(
                actor=self.admin,
                provider_id=self.provider.pk,
                reason="سبب تجريبي.",
            )

    def test_reverification_requires_reason(self):

        self.approve_current_provider()

        with self.assertRaises(ValidationError):

            request_provider_reverification(
                actor=self.admin,
                provider_id=self.provider.pk,
                reason=" ",
            )

    def test_reverification_preserves_suspension(self):

        self.approve_current_provider()

        suspend_provider(
            actor=self.admin,
            provider_id=self.provider.pk,
            reason="إيقاف إداري.",
        )

        request_provider_reverification(
            actor=self.admin,
            provider_id=self.provider.pk,
            reason="مراجعة الملف التجاري.",
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.status,
            ProviderProfile.Status.SUSPENDED,
        )

        self.assertEqual(
            self.provider.verification_status,
            ProviderProfile.Verification.PENDING,
        )

    # ==========================================
    # PERMISSIONS
    # ==========================================

    def test_customer_cannot_approve_provider(self):

        with self.assertRaises(PermissionDenied):

            approve_provider(
                actor=self.customer,
                provider_id=self.provider.pk,
            )

    def test_provider_cannot_approve_own_profile(self):

        with self.assertRaises(PermissionDenied):

            approve_provider(
                actor=self.provider_user,
                provider_id=self.provider.pk,
            )

    def test_inactive_admin_cannot_approve(self):

        with self.assertRaises(PermissionDenied):

            approve_provider(
                actor=self.inactive_admin,
                provider_id=self.provider.pk,
            )

    def test_staff_cannot_approve_provider(self):

        with self.assertRaises(PermissionDenied):

            approve_provider(
                actor=self.staff_user,
                provider_id=self.provider.pk,
            )

    def test_missing_actor_is_rejected(self):

        with self.assertRaises(PermissionDenied):

            approve_provider(
                actor=None,
                provider_id=self.provider.pk,
            )

    def test_revoked_admin_permissions_are_detected(self):

        User = get_user_model()

        User.objects.filter(
            pk=self.admin.pk,
        ).update(
            is_superuser=False,
        )

        # The original Python object still has
        # the old permissions.

        self.assertTrue(
            self.admin.is_platform_admin
        )

        with self.assertRaises(PermissionDenied):

            self.approve_current_provider()

    # ==========================================
    # REVIEW TOKEN
    # ==========================================

    def test_valid_review_token_allows_approval(self):

        token = create_provider_review_token(
            self.provider
        )

        approve_provider(
            actor=self.admin,
            provider_id=self.provider.pk,
            review_token=token,
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.verification_status,
            ProviderProfile.Verification.APPROVED,
        )

    def test_tampered_review_token_is_rejected(self):

        token = create_provider_review_token(
            self.provider
        )

        with self.assertRaises(ValidationError):

            approve_provider(
                actor=self.admin,
                provider_id=self.provider.pk,
                review_token=token + "tampered",
            )

        self.assertEqual(
            self.get_provider_notifications().count(),
            0,
        )

    def test_token_for_different_provider_is_rejected(self):

        token = create_provider_review_token(
            self.other_provider
        )

        with self.assertRaises(ValidationError):

            approve_provider(
                actor=self.admin,
                provider_id=self.provider.pk,
                review_token=token,
            )

    def test_empty_review_token_is_rejected(self):

        with self.assertRaises(ValidationError):

            approve_provider(
                actor=self.admin,
                provider_id=self.provider.pk,
                review_token="",
            )

    def test_stale_provider_review_token_is_rejected(self):

        token = create_provider_review_token(
            self.provider
        )

        self.provider.business_name = "اسم تجاري محدث"

        self.provider.save()

        with self.assertRaises(ValidationError):

            approve_provider(
                actor=self.admin,
                provider_id=self.provider.pk,
                review_token=token,
            )

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.verification_status,
            ProviderProfile.Verification.PENDING,
        )

    def test_account_change_invalidates_review_token(self):

        token = create_provider_review_token(
            self.provider
        )

        self.provider_user.email = "changed@example.com"

        self.provider_user.save(
            update_fields=["email"],
        )

        with self.assertRaises(ValidationError):

            approve_provider(
                actor=self.admin,
                provider_id=self.provider.pk,
                review_token=token,
            )

    def test_review_token_cannot_be_reused_after_decision(self):

        token = create_provider_review_token(
            self.provider
        )

        approve_provider(
            actor=self.admin,
            provider_id=self.provider.pk,
            review_token=token,
        )

        with self.assertRaises(ValidationError):

            suspend_provider(
                actor=self.admin,
                provider_id=self.provider.pk,
                reason="سبب تجريبي.",
                review_token=token,
            )

    # ==========================================
    # NOTIFICATIONS
    # ==========================================

    def test_approval_creates_correct_notification(self):

        self.approve_current_provider()

        notification = (
            self.get_provider_notifications().get()
        )

        self.assertEqual(
            notification.recipient_id,
            self.provider_user.pk,
        )

        self.assertEqual(
            notification.sender_id,
            self.admin.pk,
        )

        self.assertTrue(
            notification.deduplication_key.startswith(
                f"provider:{self.provider.pk}:approved:"
            )
        )

        self.assertIn(
            "اعتماد",
            notification.title,
        )

    def test_rejection_creates_notification(self):

        reject_provider(
            actor=self.admin,
            provider_id=self.provider.pk,
            reason="تحديث البيانات المطلوبة.",
        )

        notification = (
            self.get_provider_notifications().get()
        )

        self.assertTrue(
            notification.deduplication_key.startswith(
                f"provider:{self.provider.pk}:rejected:"
            )
        )

    def test_suspension_and_reactivation_create_notifications(self):

        suspend_provider(
            actor=self.admin,
            provider_id=self.provider.pk,
            reason="إيقاف مؤقت.",
        )

        reactivate_provider(
            actor=self.admin,
            provider_id=self.provider.pk,
        )

        notifications = self.get_provider_notifications()

        self.assertEqual(
            notifications.count(),
            2,
        )

        self.assertTrue(
            notifications.filter(
                deduplication_key__startswith=(
                    f"provider:{self.provider.pk}:suspended:"
                )
            ).exists()
        )

        self.assertTrue(
            notifications.filter(
                deduplication_key__startswith=(
                    f"provider:{self.provider.pk}:reactivated:"
                )
            ).exists()
        )

    # ==========================================
    # AUDIT LOG
    # ==========================================

    def test_approval_creates_audit_log(self):

        self.approve_current_provider()

        log = self.get_provider_logs().get()

        self.assertEqual(
            log.user_id,
            self.admin.pk,
        )

        self.assertEqual(
            log.action_flag,
            CHANGE,
        )

        self.assertIn(
            "اعتماد مزود الخدمة",
            log.change_message,
        )

        self.assertIn(
            "معرف العملية",
            log.change_message,
        )

    def test_rejection_reason_is_recorded_in_audit_log(self):

        reason = "بيانات النشاط تحتاج إلى تحديث."

        reject_provider(
            actor=self.admin,
            provider_id=self.provider.pk,
            reason=reason,
        )

        log = self.get_provider_logs().get()

        self.assertIn(
            reason,
            log.change_message,
        )

    def test_reverification_reason_is_recorded(self):

        self.approve_current_provider()

        reason = "مراجعة البيانات التجارية."

        request_provider_reverification(
            actor=self.admin,
            provider_id=self.provider.pk,
            reason=reason,
        )

        self.assertTrue(
            self.get_provider_logs().filter(
                change_message__contains=reason,
            ).exists()
        )

    # ==========================================
    # TRANSACTION ROLLBACK
    # ==========================================

    def test_notification_failure_rolls_back_approval(self):

        with patch(
            "apps.dashboard.provider_services."
            "notify_provider_verification_changed",
            side_effect=RuntimeError(
                "Simulated notification failure"
            ),
        ):

            with self.assertRaises(RuntimeError):

                self.approve_current_provider()

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.verification_status,
            ProviderProfile.Verification.PENDING,
        )

        self.assertEqual(
            self.get_provider_notifications().count(),
            0,
        )

        self.assertEqual(
            self.get_provider_logs().count(),
            0,
        )

    def test_audit_failure_rolls_back_approval_and_notification(self):

        with patch(
            "apps.dashboard.provider_services."
            "create_provider_audit_log",
            side_effect=RuntimeError(
                "Simulated audit failure"
            ),
        ):

            with self.assertRaises(RuntimeError):

                self.approve_current_provider()

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.verification_status,
            ProviderProfile.Verification.PENDING,
        )

        self.assertEqual(
            self.get_provider_notifications().count(),
            0,
        )

        self.assertEqual(
            self.get_provider_logs().count(),
            0,
        )

    def test_audit_failure_rolls_back_suspension(self):

        with patch(
            "apps.dashboard.provider_services."
            "create_provider_audit_log",
            side_effect=RuntimeError(
                "Simulated audit failure"
            ),
        ):

            with self.assertRaises(RuntimeError):

                suspend_provider(
                    actor=self.admin,
                    provider_id=self.provider.pk,
                    reason="إيقاف تجريبي.",
                )

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.status,
            ProviderProfile.Status.ACTIVE,
        )

        self.assertEqual(
            self.provider.suspension_reason,
            "",
        )

        self.assertEqual(
            self.get_provider_notifications().count(),
            0,
        )
