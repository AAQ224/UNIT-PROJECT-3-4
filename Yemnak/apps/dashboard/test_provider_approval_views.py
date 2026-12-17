
from unittest.mock import patch

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.notifications.models import Notification
from apps.providers.models import ProviderProfile
from apps.providers.verification import (
    DRAFT,
    SUBMITTED,
    APPROVED,
    REJECTED,
    get_verification_state,
)

from .provider_services import (
    create_provider_review_token,
)


User = get_user_model()


class ProviderApprovalViewsTests(TestCase):

    ACTIONS = (
        "approve",
        "reject",
        "suspend",
        "reactivate",
        "reverify",
    )

    # ==========================================
    # TEST DATA
    # ==========================================

    @classmethod
    def setUpTestData(cls):

        cls.admin = User.objects.create_superuser(
            username="approval_admin",
            email="admin@example.com",
            password="TestPass123!",
        )

        cls.staff = User.objects.create_user(
            username="approval_staff",
            password="TestPass123!",
            is_staff=True,
            is_superuser=False,
        )

        cls.customer = User.objects.create_user(
            username="approval_customer",
            password="TestPass123!",
            role="customer",
        )

        cls.provider_user = User.objects.create_user(
            username="approval_provider",
            password="TestPass123!",
            role="provider",
        )

        cls.other_provider_user = User.objects.create_user(
            username="approval_provider_other",
            password="TestPass123!",
            role="provider",
        )

        cls.provider = ProviderProfile.objects.create(
            user=cls.provider_user,
            business_name="ضيافة الاختبار",
            description="خدمات الضيافة للمناسبات",
            city="الرياض",
            address="حي الياسمين",
            coverage_radius_km=50,
            phone="0500000001",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=(
                ProviderProfile.Verification.PENDING
            ),
            verification_submitted_at=timezone.now(),
        )

        cls.other_provider = ProviderProfile.objects.create(
            user=cls.other_provider_user,
            business_name="تصوير الاختبار",
            description="خدمات التصوير للمناسبات",
            city="الرياض",
            address="حي النرجس",
            coverage_radius_km=40,
            phone="0500000002",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=(
                ProviderProfile.Verification.PENDING
            ),
        )

    def setUp(self):

        self.client.force_login(self.admin)

    # ==========================================
    # HELPERS
    # ==========================================

    def list_url(self):

        return reverse(
            "dashboard:provider_approvals"
        )

    def detail_url(self, provider=None):

        provider = provider or self.provider

        return reverse(
            "dashboard:provider_approval_detail",
            kwargs={"pk": provider.pk},
        )

    def action_url(self, action, provider=None):

        provider = provider or self.provider

        return reverse(
            f"dashboard:provider_{action}",
            kwargs={"pk": provider.pk},
        )

    def get_review_token(self, provider=None):

        provider = provider or self.provider

        provider.refresh_from_db()

        return create_provider_review_token(
            provider
        )

    def post_decision(
        self,
        action,
        *,
        provider=None,
        token=None,
        reason=None,
        follow=False,
    ):

        provider = provider or self.provider

        if token is None:

            token = self.get_review_token(provider)

        data = {
            "review_token": token,
        }

        if reason is not None:

            data["reason"] = reason

        return self.client.post(
            self.action_url(action, provider),
            data,
            follow=follow,
        )

    def set_approved(self):

        ProviderProfile.objects.filter(
            pk=self.provider.pk
        ).update(
            verification_status=(
                ProviderProfile.Verification.APPROVED
            )
        )

        self.provider.refresh_from_db()

    def set_suspended(self):

        ProviderProfile.objects.filter(
            pk=self.provider.pk
        ).update(
            status=ProviderProfile.Status.SUSPENDED,
            suspension_reason="سبب تعليق سابق",
        )

        self.provider.refresh_from_db()

    def audit_logs(self, provider=None):

        provider = provider or self.provider

        content_type = ContentType.objects.get_for_model(
            ProviderProfile
        )

        return LogEntry.objects.filter(
            content_type=content_type,
            object_id=str(provider.pk),
        )

    def provider_notifications(self):

        return Notification.objects.filter(
            recipient=self.provider_user
        )

    def assert_submitted(self):

        self.provider.refresh_from_db()

        self.assertEqual(
            get_verification_state(self.provider),
            SUBMITTED,
        )

    # ==========================================
    # AUTHENTICATION
    # ==========================================

    def test_guest_cannot_open_approval_list(self):

        self.client.logout()

        response = self.client.get(
            self.list_url()
        )

        self.assertEqual(response.status_code, 302)

    def test_guest_cannot_open_approval_detail(self):

        self.client.logout()

        response = self.client.get(
            self.detail_url()
        )

        self.assertEqual(response.status_code, 302)

    def test_guest_cannot_execute_decisions(self):

        token = self.get_review_token()

        self.client.logout()

        for action in self.ACTIONS:

            with self.subTest(action=action):

                response = self.client.post(
                    self.action_url(action),
                    {
                        "review_token": token,
                        "reason": "سبب تجريبي",
                    },
                )

                self.assertEqual(
                    response.status_code,
                    302,
                )

        self.assert_submitted()

        self.assertEqual(
            self.audit_logs().count(),
            0,
        )

    # ==========================================
    # AUTHORIZATION
    # ==========================================

    def test_non_admin_cannot_open_approval_list(self):

        users = (
            self.customer,
            self.provider_user,
            self.staff,
        )

        for user in users:

            with self.subTest(user=user.username):

                self.client.force_login(user)

                response = self.client.get(
                    self.list_url()
                )

                self.assertEqual(
                    response.status_code,
                    403,
                )

    def test_non_admin_cannot_open_approval_detail(self):

        users = (
            self.customer,
            self.provider_user,
            self.staff,
        )

        for user in users:

            with self.subTest(user=user.username):

                self.client.force_login(user)

                response = self.client.get(
                    self.detail_url()
                )

                self.assertEqual(
                    response.status_code,
                    403,
                )

    def test_non_admin_cannot_execute_decisions(self):

        users = (
            self.customer,
            self.provider_user,
            self.staff,
        )

        token = self.get_review_token()

        for user in users:

            self.client.force_login(user)

            for action in self.ACTIONS:

                with self.subTest(
                    user=user.username,
                    action=action,
                ):

                    response = self.client.post(
                        self.action_url(action),
                        {
                            "review_token": token,
                            "reason": "سبب تجريبي",
                        },
                    )

                    self.assertEqual(
                        response.status_code,
                        403,
                    )

        self.assert_submitted()

        self.assertEqual(
            self.audit_logs().count(),
            0,
        )

        self.assertEqual(
            self.provider_notifications().count(),
            0,
        )

    # ==========================================
    # HTTP METHODS
    # ==========================================

    def test_decision_endpoints_reject_get(self):

        for action in self.ACTIONS:

            with self.subTest(action=action):

                response = self.client.get(
                    self.action_url(action)
                )

                self.assertEqual(
                    response.status_code,
                    405,
                )

        self.assert_submitted()

    def test_approval_pages_reject_post(self):

        for url in (
            self.list_url(),
            self.detail_url(),
        ):

            with self.subTest(url=url):

                response = self.client.post(url)

                self.assertEqual(
                    response.status_code,
                    405,
                )

    # ==========================================
    # CSRF PROTECTION
    # ==========================================

    def test_decisions_require_csrf_token(self):

        csrf_client = Client(
            enforce_csrf_checks=True
        )

        csrf_client.force_login(self.admin)

        token = self.get_review_token()

        for action in self.ACTIONS:

            with self.subTest(action=action):

                response = csrf_client.post(
                    self.action_url(action),
                    {
                        "review_token": token,
                        "reason": "سبب تجريبي",
                    },
                )

                self.assertEqual(
                    response.status_code,
                    403,
                )

        self.assert_submitted()

        self.assertEqual(
            self.audit_logs().count(),
            0,
        )

    def test_valid_csrf_token_allows_approval(self):

        csrf_client = Client(
            enforce_csrf_checks=True
        )

        csrf_client.force_login(self.admin)

        page = csrf_client.get(
            self.detail_url()
        )

        self.assertEqual(page.status_code, 200)

        csrf_token = csrf_client.cookies[
            "csrftoken"
        ].value

        response = csrf_client.post(
            self.action_url("approve"),
            {
                "review_token": page.context[
                    "review_token"
                ],
                "csrfmiddlewaretoken": csrf_token,
            },
        )

        self.assertRedirects(
            response,
            self.detail_url(),
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            get_verification_state(self.provider),
            APPROVED,
        )

    # ==========================================
    # APPROVAL LIST
    # ==========================================

    def test_admin_can_open_approval_list(self):

        response = self.client.get(
            self.list_url()
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertTemplateUsed(
            response,
            "dashboard/approvals/list.html",
        )

    def test_default_list_contains_submitted_only(self):

        response = self.client.get(
            self.list_url()
        )

        providers = list(
            response.context["page_obj"]
        )

        self.assertIn(
            self.provider,
            providers,
        )

        self.assertNotIn(
            self.other_provider,
            providers,
        )

    def test_all_state_includes_all_providers(self):

        response = self.client.get(
            self.list_url(),
            {"state": "all"},
        )

        providers = list(
            response.context["page_obj"]
        )

        self.assertIn(
            self.provider,
            providers,
        )

        self.assertIn(
            self.other_provider,
            providers,
        )

    def test_draft_filter(self):

        response = self.client.get(
            self.list_url(),
            {"state": "draft"},
        )

        providers = list(
            response.context["page_obj"]
        )

        self.assertIn(
            self.other_provider,
            providers,
        )

        self.assertNotIn(
            self.provider,
            providers,
        )

    def test_search_by_business_name(self):

        response = self.client.get(
            self.list_url(),
            {
                "state": "all",
                "q": "تصوير الاختبار",
            },
        )

        providers = list(
            response.context["page_obj"]
        )

        self.assertEqual(
            providers,
            [self.other_provider],
        )

    def test_search_by_phone(self):

        response = self.client.get(
            self.list_url(),
            {
                "state": "all",
                "q": self.provider.phone,
            },
        )

        self.assertEqual(
            list(response.context["page_obj"]),
            [self.provider],
        )

    def test_approval_list_links_to_review_page(self):

        response = self.client.get(
            self.list_url(),
            {"state": "all"},
        )

        self.assertContains(
            response,
            self.detail_url(),
        )

        self.assertContains(
            response,
            "مراجعة الملف",
        )

    # ==========================================
    # APPROVAL DETAIL
    # ==========================================

    def test_admin_can_open_approval_detail(self):

        response = self.client.get(
            self.detail_url()
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertTemplateUsed(
            response,
            "dashboard/approvals/detail.html",
        )

        self.assertEqual(
            response.context["provider"],
            self.provider,
        )

    def test_detail_contains_review_token(self):

        response = self.client.get(
            self.detail_url()
        )

        token = response.context["review_token"]

        self.assertTrue(token)

        self.assertContains(
            response,
            'name="review_token"',
        )

        self.assertContains(
            response,
            token,
        )

    def test_detail_contains_decision_modal(self):

        response = self.client.get(
            self.detail_url()
        )

        self.assertContains(
            response,
            'id="provider-decision-modal"',
        )

        self.assertContains(
            response,
            "provider-approval-review.js",
        )

    def test_detail_get_does_not_change_provider(self):

        previous_updated_at = (
            self.provider.updated_at
        )

        response = self.client.get(
            self.detail_url()
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assert_submitted()

        self.assertEqual(
            self.provider.updated_at,
            previous_updated_at,
        )

        self.assertEqual(
            self.audit_logs().count(),
            0,
        )

        self.assertEqual(
            self.provider_notifications().count(),
            0,
        )

    def test_unknown_provider_detail_returns_404(self):

        response = self.client.get(
            reverse(
                "dashboard:provider_approval_detail",
                kwargs={"pk": 999999},
            )
        )

        self.assertEqual(
            response.status_code,
            404,
        )

    def test_unknown_provider_decision_returns_404(self):

        response = self.client.post(
            reverse(
                "dashboard:provider_approve",
                kwargs={"pk": 999999},
            ),
            {
                "review_token": self.get_review_token(),
            },
        )

        self.assertEqual(
            response.status_code,
            404,
        )

    # ==========================================
    # DECISION ELIGIBILITY
    # ==========================================

    def test_submitted_provider_decisions(self):

        response = self.client.get(
            self.detail_url()
        )

        decisions = response.context["decisions"]

        self.assertTrue(decisions["can_approve"])
        self.assertTrue(decisions["can_reject"])
        self.assertTrue(decisions["can_suspend"])
        self.assertFalse(decisions["can_reactivate"])
        self.assertFalse(decisions["can_reverify"])

    def test_draft_provider_decisions(self):

        response = self.client.get(
            self.detail_url(self.other_provider)
        )

        decisions = response.context["decisions"]

        self.assertFalse(decisions["can_approve"])
        self.assertFalse(decisions["can_reject"])
        self.assertTrue(decisions["can_suspend"])
        self.assertFalse(decisions["can_reactivate"])
        self.assertFalse(decisions["can_reverify"])

    def test_approved_provider_decisions(self):

        self.set_approved()

        response = self.client.get(
            self.detail_url()
        )

        decisions = response.context["decisions"]

        self.assertFalse(decisions["can_approve"])
        self.assertFalse(decisions["can_reject"])
        self.assertTrue(decisions["can_suspend"])
        self.assertFalse(decisions["can_reactivate"])
        self.assertTrue(decisions["can_reverify"])

    def test_suspended_provider_decisions(self):

        self.set_suspended()

        response = self.client.get(
            self.detail_url()
        )

        decisions = response.context["decisions"]

        self.assertFalse(decisions["can_suspend"])
        self.assertTrue(decisions["can_reactivate"])

    def test_ineligible_account_cannot_be_approved(self):

        User.objects.filter(
            pk=self.provider_user.pk
        ).update(
            is_active=False
        )

        response = self.client.get(
            self.detail_url()
        )

        self.assertFalse(
            response.context["decisions"][
                "can_approve"
            ]
        )

    # ==========================================
    # REVIEW TOKEN VALIDATION
    # ==========================================

    def test_missing_review_token_prevents_approval(self):

        response = self.client.post(
            self.action_url("approve"),
            {},
        )

        self.assertRedirects(
            response,
            self.detail_url(),
        )

        self.assert_submitted()

        self.assertEqual(
            self.audit_logs().count(),
            0,
        )

    def test_tampered_review_token_prevents_approval(self):

        token = (
            self.get_review_token() + "tampered"
        )

        response = self.post_decision(
            "approve",
            token=token,
        )

        self.assertRedirects(
            response,
            self.detail_url(),
        )

        self.assert_submitted()

        self.assertEqual(
            self.provider_notifications().count(),
            0,
        )

    def test_wrong_provider_token_prevents_approval(self):

        token = self.get_review_token(
            self.other_provider
        )

        response = self.post_decision(
            "approve",
            token=token,
        )

        self.assertRedirects(
            response,
            self.detail_url(),
        )

        self.assert_submitted()

    def test_expired_review_token_prevents_approval(self):

        token = self.get_review_token()

        import time

        future = time.time() + 1801

        with patch(
            "django.core.signing.time.time",
            return_value=future,
        ):

            response = self.post_decision(
                "approve",
                token=token,
            )

        self.assertEqual(
            response.status_code,
            302,
        )

        self.assert_submitted()

        self.assertEqual(
            self.audit_logs().count(),
            0,
        )

    def test_stale_review_token_prevents_approval(self):

        token = self.get_review_token()

        ProviderProfile.objects.filter(
            pk=self.provider.pk
        ).update(
            business_name="اسم تجاري معدل",
            updated_at=timezone.now(),
        )

        response = self.post_decision(
            "approve",
            token=token,
        )

        self.assertRedirects(
            response,
            self.detail_url(),
        )

        self.assert_submitted()

    def test_reused_token_does_not_duplicate_approval(self):

        token = self.get_review_token()

        self.post_decision(
            "approve",
            token=token,
        )

        self.post_decision(
            "approve",
            token=token,
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            get_verification_state(self.provider),
            APPROVED,
        )

        self.assertEqual(
            self.audit_logs().count(),
            1,
        )

        self.assertEqual(
            self.provider_notifications().count(),
            1,
        )

    # ==========================================
    # FORM VALIDATION
    # ==========================================

    def test_reject_requires_reason(self):

        response = self.post_decision(
            "reject",
            reason="   ",
        )

        self.assertRedirects(
            response,
            self.detail_url(),
        )

        self.assert_submitted()

        self.assertEqual(
            self.audit_logs().count(),
            0,
        )

    def test_suspend_requires_reason(self):

        response = self.post_decision(
            "suspend",
            reason="",
        )

        self.assertRedirects(
            response,
            self.detail_url(),
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.status,
            ProviderProfile.Status.ACTIVE,
        )

    def test_reverification_requires_reason(self):

        self.set_approved()

        response = self.post_decision(
            "reverify",
            reason=" ",
        )

        self.assertRedirects(
            response,
            self.detail_url(),
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            get_verification_state(self.provider),
            APPROVED,
        )

    def test_reason_maximum_length(self):

        response = self.post_decision(
            "reject",
            reason="a" * 1001,
        )

        self.assertRedirects(
            response,
            self.detail_url(),
        )

        self.assert_submitted()

    # ==========================================
    # SUCCESSFUL APPROVAL
    # ==========================================

    def test_admin_can_approve_submitted_provider(self):

        response = self.post_decision(
            "approve",
        )

        self.assertRedirects(
            response,
            self.detail_url(),
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            get_verification_state(self.provider),
            APPROVED,
        )

        self.assertEqual(
            self.provider.verification_updated_by,
            self.admin,
        )

        self.assertIsNotNone(
            self.provider.verification_updated_at
        )

        self.assertEqual(
            self.provider.rejection_reason,
            "",
        )

    def test_approval_creates_notification_and_audit(self):

        self.post_decision("approve")

        self.assertEqual(
            self.provider_notifications().count(),
            1,
        )

        self.assertEqual(
            self.audit_logs().count(),
            1,
        )

        notification = (
            self.provider_notifications().get()
        )

        self.assertEqual(
            notification.sender,
            self.admin,
        )

        log = self.audit_logs().get()

        self.assertEqual(
            log.user,
            self.admin,
        )

    # ==========================================
    # SUCCESSFUL REJECTION
    # ==========================================

    def test_admin_can_reject_submitted_provider(self):

        reason = "البيانات التجارية تحتاج مراجعة"

        response = self.post_decision(
            "reject",
            reason=reason,
        )

        self.assertRedirects(
            response,
            self.detail_url(),
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            get_verification_state(self.provider),
            REJECTED,
        )

        self.assertEqual(
            self.provider.rejection_reason,
            reason,
        )

        self.assertEqual(
            self.provider.verification_updated_by,
            self.admin,
        )

        self.assertEqual(
            self.provider.status,
            ProviderProfile.Status.ACTIVE,
        )

        self.assertEqual(
            self.provider_notifications().count(),
            1,
        )

        self.assertIn(
            reason,
            self.audit_logs().get().change_message,
        )

    # ==========================================
    # SUCCESSFUL SUSPENSION
    # ==========================================

    def test_admin_can_suspend_provider(self):

        self.set_approved()

        reason = "تعليق تجريبي"

        response = self.post_decision(
            "suspend",
            reason=reason,
        )

        self.assertRedirects(
            response,
            self.detail_url(),
        )

        self.provider.refresh_from_db()

        self.provider_user.refresh_from_db()

        self.assertEqual(
            self.provider.status,
            ProviderProfile.Status.SUSPENDED,
        )

        self.assertEqual(
            get_verification_state(self.provider),
            APPROVED,
        )

        self.assertEqual(
            self.provider.suspension_reason,
            reason,
        )

        self.assertTrue(
            self.provider_user.is_active
        )

        self.assertEqual(
            self.provider.status_updated_by,
            self.admin,
        )

        self.assertEqual(
            self.provider_notifications().count(),
            1,
        )

        self.assertIn(
            reason,
            self.audit_logs().get().change_message,
        )

    # ==========================================
    # SUCCESSFUL REACTIVATION
    # ==========================================

    def test_admin_can_reactivate_provider(self):

        self.set_approved()

        self.set_suspended()

        response = self.post_decision(
            "reactivate",
        )

        self.assertRedirects(
            response,
            self.detail_url(),
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.status,
            ProviderProfile.Status.ACTIVE,
        )

        self.assertEqual(
            get_verification_state(self.provider),
            APPROVED,
        )

        self.assertEqual(
            self.provider.suspension_reason,
            "",
        )

        self.assertEqual(
            self.provider_notifications().count(),
            1,
        )

        self.assertEqual(
            self.audit_logs().count(),
            1,
        )

    # ==========================================
    # SUCCESSFUL REVERIFICATION
    # ==========================================

    def test_admin_can_request_reverification(self):

        self.set_approved()

        reason = "مراجعة البيانات التجارية"

        response = self.post_decision(
            "reverify",
            reason=reason,
        )

        self.assertRedirects(
            response,
            self.detail_url(),
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            get_verification_state(self.provider),
            DRAFT,
        )

        self.assertIsNone(
            self.provider.verification_submitted_at
        )

        self.assertEqual(
            self.provider.status,
            ProviderProfile.Status.ACTIVE,
        )

        self.assertEqual(
            self.provider_notifications().count(),
            1,
        )

        self.assertIn(
            reason,
            self.audit_logs().get().change_message,
        )

    # ==========================================
    # INVALID TRANSITIONS
    # ==========================================

    def test_cannot_approve_draft_using_direct_post(self):

        response = self.post_decision(
            "approve",
            provider=self.other_provider,
        )

        self.assertRedirects(
            response,
            self.detail_url(self.other_provider),
        )

        self.other_provider.refresh_from_db()

        self.assertEqual(
            get_verification_state(
                self.other_provider
            ),
            DRAFT,
        )

        self.assertEqual(
            self.audit_logs(
                self.other_provider
            ).count(),
            0,
        )

    def test_cannot_reject_draft_using_direct_post(self):

        response = self.post_decision(
            "reject",
            provider=self.other_provider,
            reason="محاولة رفض غير صالحة",
        )

        self.assertRedirects(
            response,
            self.detail_url(self.other_provider),
        )

        self.other_provider.refresh_from_db()

        self.assertEqual(
            get_verification_state(
                self.other_provider
            ),
            DRAFT,
        )

    # ==========================================
    # COMPLETE ACTIVITY CYCLE
    # ==========================================

    def test_suspend_reactivate_cycle(self):

        self.set_approved()

        self.post_decision(
            "suspend",
            reason="اختبار دورة النشاط",
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.status,
            ProviderProfile.Status.SUSPENDED,
        )

        self.post_decision(
            "reactivate",
        )

        self.provider.refresh_from_db()

        self.assertEqual(
            self.provider.status,
            ProviderProfile.Status.ACTIVE,
        )

        self.assertEqual(
            get_verification_state(self.provider),
            APPROVED,
        )

        self.assertEqual(
            self.provider_notifications().count(),
            2,
        )

        self.assertEqual(
            self.audit_logs().count(),
            2,
        )

    # ==========================================
    # NAVIGATION
    # ==========================================

    def test_review_page_uses_approval_navigation(self):

        response = self.client.get(
            self.detail_url()
        )

        self.assertContains(
            response,
            'aria-current="page"',
        )

        self.assertContains(
            response,
            reverse(
                "dashboard:provider_approvals"
            ),
        )

    def test_review_page_links_to_provider_detail(self):

        response = self.client.get(
            self.detail_url()
        )

        self.assertContains(
            response,
            reverse(
                "dashboard:provider_detail",
                kwargs={"pk": self.provider.pk},
            ),
        )
