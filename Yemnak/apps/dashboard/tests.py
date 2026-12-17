
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.events.models import Event
from apps.providers.models import ProviderProfile
from apps.services.models import Category, Service

from .provider_views import (
    get_provider_statistics,
    get_provider_service_statistics,
    get_provider_category_statistics,
)


User = get_user_model()


# ==========================================
# DASHBOARD TESTS
# ==========================================

class DashboardTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.admin = User.objects.create_superuser(
            username="admin_test",
            email="admin@example.com",
            password="AdminTest123!",
        )

        cls.customer = User.objects.create_user(
            username="customer_test",
            first_name="Mohammed",
            last_name="Ahmed",
            email="customer@example.com",
            password="CustomerTest123!",
            role="customer",
        )

        cls.provider = User.objects.create_user(
            username="provider_test",
            email="provider@example.com",
            password="ProviderTest123!",
            role="provider",
        )

        cls.staff = User.objects.create_user(
            username="staff_test",
            email="staff@example.com",
            password="StaffTest123!",
            is_staff=True,
        )

        cls.inactive_user = User.objects.create_user(
            username="inactive_test",
            email="inactive@example.com",
            password="InactiveTest123!",
            role="customer",
            is_active=False,
        )

        cls.today = timezone.localdate()

        cls.upcoming_event = Event.objects.create(
            owner=cls.customer,
            title="Wedding Event",
            event_type="wedding",
            date=cls.today + timedelta(days=30),
            location="Riyadh",
            guests_count=250,
            budget=Decimal("50000.00"),
        )

        cls.past_event = Event.objects.create(
            owner=cls.customer,
            title="Family Event",
            event_type="family",
            date=cls.today - timedelta(days=10),
            location="Dammam",
            guests_count=30,
            budget=Decimal("5000.00"),
        )

    def setUp(self):
        self.client.force_login(self.admin)

    # ==========================================
    # ACCESS CONTROL
    # ==========================================

    def test_anonymous_cannot_access_dashboard(self):

        self.client.logout()

        response = self.client.get(
            reverse("dashboard:index")
        )

        self.assertEqual(response.status_code, 302)

    def test_customer_cannot_access_dashboard(self):

        self.client.force_login(self.customer)

        response = self.client.get(
            reverse("dashboard:index")
        )

        self.assertEqual(response.status_code, 403)

    def test_provider_cannot_access_dashboard(self):

        self.client.force_login(self.provider)

        response = self.client.get(
            reverse("dashboard:index")
        )

        self.assertEqual(response.status_code, 403)

    def test_staff_cannot_access_dashboard(self):

        self.client.force_login(self.staff)

        response = self.client.get(
            reverse("dashboard:index")
        )

        self.assertEqual(response.status_code, 403)

    def test_admin_can_access_dashboard(self):

        response = self.client.get(
            reverse("dashboard:index")
        )

        self.assertEqual(response.status_code, 200)

        self.assertTemplateUsed(
            response,
            "dashboard/index.html",
        )

    # ==========================================
    # DASHBOARD STATISTICS
    # ==========================================

    def test_user_statistics(self):

        response = self.client.get(
            reverse("dashboard:index")
        )

        statistics = response.context["statistics"]

        self.assertEqual(statistics["total_users"], 5)
        self.assertEqual(statistics["total_customers"], 2)
        self.assertEqual(statistics["total_providers"], 1)
        self.assertEqual(statistics["total_admins"], 1)
        self.assertEqual(statistics["active_users"], 4)
        self.assertEqual(statistics["inactive_users"], 1)

    def test_event_statistics(self):

        response = self.client.get(
            reverse("dashboard:index")
        )

        statistics = response.context["event_statistics"]

        self.assertEqual(statistics["total_events"], 2)
        self.assertEqual(statistics["upcoming_events"], 1)
        self.assertEqual(statistics["past_events"], 1)

        self.assertEqual(
            statistics["total_budget"],
            Decimal("55000.00"),
        )

    # ==========================================
    # USER MANAGEMENT
    # ==========================================

    def test_users_list(self):

        response = self.client.get(
            reverse("dashboard:users_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_results"], 5)

    def test_user_search(self):

        response = self.client.get(
            reverse("dashboard:users_list"),
            {"q": "Mohammed"},
        )

        self.assertEqual(response.context["total_results"], 1)

        self.assertEqual(
            response.context["page_obj"].object_list[0],
            self.customer,
        )

    def test_user_role_filter(self):

        response = self.client.get(
            reverse("dashboard:users_list"),
            {"role": "provider"},
        )

        self.assertEqual(response.context["total_results"], 1)

        self.assertEqual(
            response.context["page_obj"].object_list[0],
            self.provider,
        )

    def test_user_status_filter(self):

        response = self.client.get(
            reverse("dashboard:users_list"),
            {"status": "inactive"},
        )

        self.assertEqual(response.context["total_results"], 1)

        self.assertEqual(
            response.context["page_obj"].object_list[0],
            self.inactive_user,
        )

    def test_user_pagination(self):

        User.objects.bulk_create([
            User(
                username=f"pagination_user_{i}",
                role="customer",
            )
            for i in range(20)
        ])

        response = self.client.get(
            reverse("dashboard:users_list")
        )

        self.assertEqual(
            response.context["total_results"],
            25,
        )

        self.assertEqual(
            len(response.context["page_obj"].object_list),
            15,
        )

        self.assertEqual(
            response.context["page_obj"].paginator.num_pages,
            2,
        )

    # ==========================================
    # USER DETAILS AND EDITING
    # ==========================================

    def test_user_detail(self):

        response = self.client.get(
            reverse(
                "dashboard:user_detail",
                args=[self.customer.pk],
            )
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.context["account"],
            self.customer,
        )

        self.assertEqual(
            response.context["event_statistics"]["total_events"],
            2,
        )

    def test_admin_can_edit_customer(self):

        response = self.client.post(
            reverse(
                "dashboard:user_edit",
                args=[self.customer.pk],
            ),
            {
                "first_name": "Updated",
                "last_name": "Customer",
                "username": self.customer.username,
                "email": self.customer.email,
            },
        )

        self.customer.refresh_from_db()

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.customer.first_name, "Updated")

    def test_admin_account_is_protected_from_editing(self):

        response = self.client.get(
            reverse(
                "dashboard:user_edit",
                args=[self.admin.pk],
            )
        )

        self.assertEqual(response.status_code, 403)

    def test_edit_cannot_escalate_privileges(self):

        response = self.client.post(
            reverse(
                "dashboard:user_edit",
                args=[self.customer.pk],
            ),
            {
                "first_name": self.customer.first_name,
                "last_name": self.customer.last_name,
                "username": self.customer.username,
                "email": self.customer.email,
                "is_superuser": True,
                "is_staff": True,
                "role": "provider",
            },
        )

        self.customer.refresh_from_db()

        self.assertEqual(response.status_code, 302)
        self.assertFalse(self.customer.is_superuser)
        self.assertFalse(self.customer.is_staff)
        self.assertEqual(self.customer.role, "customer")

    # ==========================================
    # ACCOUNT ACTIVATION
    # ==========================================

    def test_deactivate_user(self):

        response = self.client.post(
            reverse(
                "dashboard:user_toggle_active",
                args=[self.customer.pk],
            ),
            {"action": "deactivate"},
        )

        self.customer.refresh_from_db()

        self.assertEqual(response.status_code, 302)
        self.assertFalse(self.customer.is_active)

    def test_activate_user(self):

        response = self.client.post(
            reverse(
                "dashboard:user_toggle_active",
                args=[self.inactive_user.pk],
            ),
            {"action": "activate"},
        )

        self.inactive_user.refresh_from_db()

        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.inactive_user.is_active)

    def test_toggle_requires_post(self):

        response = self.client.get(
            reverse(
                "dashboard:user_toggle_active",
                args=[self.customer.pk],
            )
        )

        self.assertEqual(response.status_code, 405)

        self.customer.refresh_from_db()

        self.assertTrue(self.customer.is_active)

    def test_admin_cannot_deactivate_itself(self):

        response = self.client.post(
            reverse(
                "dashboard:user_toggle_active",
                args=[self.admin.pk],
            ),
            {"action": "deactivate"},
        )

        self.admin.refresh_from_db()

        self.assertEqual(response.status_code, 403)
        self.assertTrue(self.admin.is_active)

    def test_staff_account_is_protected(self):

        response = self.client.post(
            reverse(
                "dashboard:user_toggle_active",
                args=[self.staff.pk],
            ),
            {"action": "deactivate"},
        )

        self.staff.refresh_from_db()

        self.assertEqual(response.status_code, 403)
        self.assertTrue(self.staff.is_active)

    def test_customer_cannot_deactivate_another_user(self):

        self.client.force_login(self.customer)

        response = self.client.post(
            reverse(
                "dashboard:user_toggle_active",
                args=[self.provider.pk],
            ),
            {"action": "deactivate"},
        )

        self.provider.refresh_from_db()

        self.assertEqual(response.status_code, 403)
        self.assertTrue(self.provider.is_active)

    def test_toggle_requires_csrf(self):

        csrf_client = Client(
            enforce_csrf_checks=True,
        )

        csrf_client.force_login(self.admin)

        response = csrf_client.post(
            reverse(
                "dashboard:user_toggle_active",
                args=[self.customer.pk],
            ),
            {"action": "deactivate"},
        )

        self.customer.refresh_from_db()

        self.assertEqual(response.status_code, 403)
        self.assertTrue(self.customer.is_active)

    # ==========================================
    # EVENT MANAGEMENT
    # ==========================================

    def test_events_list(self):

        response = self.client.get(
            reverse("dashboard:events_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_results"], 2)

    def test_event_search(self):

        response = self.client.get(
            reverse("dashboard:events_list"),
            {"q": "Wedding"},
        )

        self.assertEqual(response.context["total_results"], 1)

        self.assertEqual(
            response.context["page_obj"].object_list[0],
            self.upcoming_event,
        )

    def test_event_type_filter(self):

        response = self.client.get(
            reverse("dashboard:events_list"),
            {"type": "family"},
        )

        self.assertEqual(response.context["total_results"], 1)

        self.assertEqual(
            response.context["page_obj"].object_list[0],
            self.past_event,
        )

    def test_upcoming_events_filter(self):

        response = self.client.get(
            reverse("dashboard:events_list"),
            {"status": "upcoming"},
        )

        self.assertEqual(response.context["total_results"], 1)

        self.assertEqual(
            response.context["page_obj"].object_list[0],
            self.upcoming_event,
        )

    def test_past_events_filter(self):

        response = self.client.get(
            reverse("dashboard:events_list"),
            {"status": "past"},
        )

        self.assertEqual(response.context["total_results"], 1)

        self.assertEqual(
            response.context["page_obj"].object_list[0],
            self.past_event,
        )

    def test_event_detail(self):

        response = self.client.get(
            reverse(
                "dashboard:event_detail",
                args=[self.upcoming_event.pk],
            )
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.context["event"],
            self.upcoming_event,
        )

        self.assertEqual(
            response.context["days_left"],
            30,
        )

    def test_customer_cannot_access_admin_event_detail(self):

        self.client.force_login(self.customer)

        response = self.client.get(
            reverse(
                "dashboard:event_detail",
                args=[self.upcoming_event.pk],
            )
        )

        self.assertEqual(response.status_code, 403)


# ==========================================
# PROVIDER MANAGEMENT TESTS
# ==========================================

class ProviderManagementTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        # Administrative Accounts

        cls.admin = User.objects.create_superuser(
            username="provider_admin",
            email="provider-admin@example.com",
            password="AdminTest123!",
        )

        cls.staff = User.objects.create_user(
            username="provider_staff",
            email="provider-staff@example.com",
            is_staff=True,
            role="customer",
        )

        cls.customer = User.objects.create_user(
            username="provider_customer",
            email="provider-customer@example.com",
            role="customer",
        )

        # Provider Accounts

        cls.provider_user1 = User.objects.create_user(
            username="hospitality_provider",
            first_name="Abdullah",
            last_name="Alharbi",
            email="hospitality@example.com",
            role="provider",
            is_active=True,
        )

        cls.provider_user2 = User.objects.create_user(
            username="photography_provider",
            first_name="Saad",
            last_name="Aldosari",
            email="photography@example.com",
            role="provider",
            is_active=True,
        )

        cls.provider_user3 = User.objects.create_user(
            username="suspended_provider",
            email="suspended@example.com",
            role="provider",
            is_active=True,
        )

        cls.provider_user4 = User.objects.create_user(
            username="inactive_provider",
            email="inactive-provider@example.com",
            role="provider",
            is_active=False,
        )

        # Provider Profiles

        cls.provider1 = ProviderProfile.objects.create(
            user=cls.provider_user1,
            business_name="ضيافة الأصالة",
            description="خدمات الضيافة وتنظيم المناسبات.",
            city="الرياض",
            address="حي الياسمين",
            latitude=Decimal("24.826000"),
            longitude=Decimal("46.637000"),
            coverage_radius_km=50,
            phone="0500000001",
            public_email="public-hospitality@example.com",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=(
                ProviderProfile.Verification.APPROVED
            ),
        )

        cls.provider2 = ProviderProfile.objects.create(
            user=cls.provider_user2,
            business_name="لمسة للتصوير",
            description="خدمات التصوير للمناسبات.",
            city="الرياض",
            address="حي النرجس",
            coverage_radius_km=40,
            phone="0500000002",
            public_email="public-photography@example.com",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=(
                ProviderProfile.Verification.PENDING
            ),
        )

        cls.provider3 = ProviderProfile.objects.create(
            user=cls.provider_user3,
            business_name="قاعات الفرح",
            description="قاعات للمناسبات.",
            city="الرياض",
            address="حي الملقا",
            status=ProviderProfile.Status.SUSPENDED,
            verification_status=(
                ProviderProfile.Verification.REJECTED
            ),
        )

        cls.provider4 = ProviderProfile.objects.create(
            user=cls.provider_user4,
            business_name="مزود غير نشط",
            city="الخرج",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=(
                ProviderProfile.Verification.APPROVED
            ),
        )

        # Service Categories

        cls.hospitality_category, _ = (
            Category.objects.get_or_create(
                slug="hospitality",
                defaults={
                    "name": "الضيافة والصبابين",
                    "is_active": True,
                },
            )
        )

        cls.photography_category, _ = (
            Category.objects.get_or_create(
                slug="photography",
                defaults={
                    "name": "التصوير",
                    "is_active": True,
                },
            )
        )

        cls.catering_category, _ = (
            Category.objects.get_or_create(
                slug="catering",
                defaults={
                    "name": "التموين والولائم",
                    "is_active": True,
                },
            )
        )

        cls.venue_category, _ = (
            Category.objects.get_or_create(
                slug="wedding-halls",
                defaults={
                    "name": "قاعات الأفراح",
                    "is_active": True,
                },
            )
        )

        cls.disabled_category = Category.objects.create(
            name="تصنيف تجريبي معطل",
            slug="disabled-test-category",
            is_active=False,
        )

        # Provider 1 Services
        # Multiple categories and publication states.

        cls.hospitality_service = Service.objects.create(
            provider=cls.provider1,
            category=cls.hospitality_category,
            name="ضيافة المناسبات",
            description="خدمة ضيافة متكاملة.",
            base_price=Decimal("500.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            capacity=100,
            city="الرياض",
            status=Service.Status.PUBLISHED,
            details={
                "staff_count": 3,
                "max_guests": 100,
                "duration_hours": 4,
                "beverages": "قهوة وشاي",
            },
        )

        cls.hospitality_draft = Service.objects.create(
            provider=cls.provider1,
            category=cls.hospitality_category,
            name="ضيافة VIP",
            description="خدمات ضيافة فاخرة.",
            base_price=Decimal("900.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            capacity=200,
            city="الرياض",
            status=Service.Status.DRAFT,
            details={
                "staff_count": 6,
                "max_guests": 200,
            },
        )

        cls.hospitality_archived = Service.objects.create(
            provider=cls.provider1,
            category=cls.hospitality_category,
            name="ضيافة اقتصادية",
            description="ضيافة للمناسبات الصغيرة.",
            base_price=Decimal("250.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            capacity=40,
            city="الرياض",
            status=Service.Status.ARCHIVED,
            details={
                "staff_count": 1,
                "max_guests": 40,
            },
        )

        cls.catering_service = Service.objects.create(
            provider=cls.provider1,
            category=cls.catering_category,
            name="بوفيه المناسبات",
            description="بوفيه متكامل للمناسبات.",
            base_price=Decimal("100.00"),
            pricing_unit=Service.PricingUnit.PER_GUEST,
            capacity=300,
            city="الرياض",
            status=Service.Status.PUBLISHED,
            details={
                "min_guests": 30,
                "menu": "وجبات رئيسية ومقبلات وحلويات",
            },
        )

        cls.disabled_category_service = Service.objects.create(
            provider=cls.provider1,
            category=cls.disabled_category,
            name="خدمة بتصنيف معطل",
            description="خدمة للاختبار.",
            base_price=Decimal("100.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            status=Service.Status.DRAFT,
        )

        # Provider 2 Services

        cls.photography_service = Service.objects.create(
            provider=cls.provider2,
            category=cls.photography_category,
            name="تصوير حفلات الزواج",
            description="تصوير احترافي للمناسبات.",
            base_price=Decimal("1500.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            city="الرياض",
            status=Service.Status.DRAFT,
            details={
                "duration_hours": 6,
                "photographers_count": 2,
                "deliverables": "صور رقمية معدلة",
            },
        )

        cls.photography_second_service = Service.objects.create(
            provider=cls.provider2,
            category=cls.photography_category,
            name="تصوير حفلات التخرج",
            description="تصوير حفلات التخرج.",
            base_price=Decimal("700.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            city="الرياض",
            status=Service.Status.DRAFT,
            details={
                "duration_hours": 3,
                "photographers_count": 1,
                "deliverables": "ألبوم إلكتروني",
            },
        )

        # Provider 3 Service
        # Suspended and rejected provider.

        cls.venue_service = Service.objects.create(
            provider=cls.provider3,
            category=cls.venue_category,
            name="قاعة الفرح الكبرى",
            description="قاعة للمناسبات.",
            base_price=Decimal("10000.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            capacity=300,
            city="الرياض",
            status=Service.Status.ARCHIVED,
            details={
                "max_guests": 300,
                "parking": True,
            },
        )

    def setUp(self):

        self.client.force_login(self.admin)

        self.list_url = reverse(
            "dashboard:providers_list",
        )

        self.detail_url = reverse(
            "dashboard:provider_detail",
            kwargs={
                "pk": self.provider1.pk,
            },
        )

    def get_provider_ids(self, response):

        return [
            provider.pk
            for provider in response.context["page_obj"]
        ]

    def get_service_ids(self, response):

        return [
            service.pk
            for service in response.context["page_obj"]
        ]

    # ==========================================
    # PROVIDER ACCESS CONTROL
    # 8 TESTS
    # ==========================================

    def test_admin_can_access_providers_list(self):

        response = self.client.get(
            self.list_url,
        )

        self.assertEqual(response.status_code, 200)

        self.assertTemplateUsed(
            response,
            "dashboard/providers/list.html",
        )

        self.assertEqual(
            response.context["total_results"],
            4,
        )

    def test_admin_can_access_provider_detail(self):

        response = self.client.get(
            self.detail_url,
        )

        self.assertEqual(response.status_code, 200)

        self.assertTemplateUsed(
            response,
            "dashboard/providers/detail.html",
        )

    def test_anonymous_cannot_access_providers(self):

        self.client.logout()

        for url in (self.list_url, self.detail_url):

            with self.subTest(url=url):

                response = self.client.get(url)

                self.assertEqual(
                    response.status_code,
                    302,
                )

    def test_customer_cannot_access_providers(self):

        self.client.force_login(
            self.customer,
        )

        for url in (self.list_url, self.detail_url):

            with self.subTest(url=url):

                response = self.client.get(url)

                self.assertEqual(
                    response.status_code,
                    403,
                )

    def test_provider_cannot_access_admin_provider_pages(self):

        self.client.force_login(
            self.provider_user1,
        )

        for url in (self.list_url, self.detail_url):

            with self.subTest(url=url):

                response = self.client.get(url)

                self.assertEqual(
                    response.status_code,
                    403,
                )

    def test_staff_cannot_access_providers(self):

        self.client.force_login(
            self.staff,
        )

        for url in (self.list_url, self.detail_url):

            with self.subTest(url=url):

                response = self.client.get(url)

                self.assertEqual(
                    response.status_code,
                    403,
                )

    def test_providers_list_rejects_post(self):

        response = self.client.post(
            self.list_url,
            {
                "status": "suspended",
            },
        )

        self.assertEqual(response.status_code, 405)

        self.provider1.refresh_from_db()

        self.assertEqual(
            self.provider1.status,
            ProviderProfile.Status.ACTIVE,
        )

    def test_provider_detail_rejects_post(self):

        response = self.client.post(
            self.detail_url,
            {
                "verification_status": "rejected",
            },
        )

        self.assertEqual(response.status_code, 405)

        self.provider1.refresh_from_db()

        self.assertEqual(
            self.provider1.verification_status,
            ProviderProfile.Verification.APPROVED,
        )

    # ==========================================
    # PROVIDER STATISTICS
    # 3 TESTS
    # ==========================================

    def test_provider_statistics(self):

        expected = {
            "total_providers": 4,
            "approved_providers": 2,
            "pending_providers": 1,
            "rejected_providers": 1,
            "active_providers": 3,
            "suspended_providers": 1,
            "active_accounts": 3,
            "inactive_accounts": 1,
        }

        statistics = get_provider_statistics()

        self.assertEqual(
            statistics,
            expected,
        )

        response = self.client.get(
            self.list_url,
        )

        self.assertEqual(
            response.context["statistics"],
            expected,
        )

    def test_provider_service_statistics(self):

        statistics = get_provider_service_statistics(
            self.provider1,
        )

        self.assertEqual(
            statistics,
            {
                "total_services": 5,
                "published_services": 2,
                "draft_services": 2,
                "archived_services": 1,
            },
        )

    def test_provider_category_statistics(self):

        # Add a service from another provider in the same
        # category to verify provider-specific counts.

        Service.objects.create(
            provider=self.provider2,
            category=self.hospitality_category,
            name="خدمة ضيافة لمزود آخر",
            description="خدمة للاختبار.",
            base_price=Decimal("200.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            status=Service.Status.DRAFT,
            details={
                "staff_count": 2,
            },
        )

        categories = {
            category.slug: category
            for category in get_provider_category_statistics(
                self.provider1,
            )
        }

        self.assertEqual(
            set(categories),
            {
                "hospitality",
                "catering",
                "disabled-test-category",
            },
        )

        hospitality = categories["hospitality"]

        self.assertEqual(
            hospitality.total_services,
            3,
        )

        self.assertEqual(
            hospitality.published_services,
            1,
        )

        self.assertEqual(
            hospitality.draft_services,
            1,
        )

        self.assertEqual(
            hospitality.archived_services,
            1,
        )

        catering = categories["catering"]

        self.assertEqual(
            catering.total_services,
            1,
        )

        self.assertEqual(
            catering.published_services,
            1,
        )

        disabled = categories["disabled-test-category"]

        self.assertFalse(
            disabled.is_active,
        )

        self.assertEqual(
            disabled.total_services,
            1,
        )

        self.assertEqual(
            disabled.draft_services,
            1,
        )

    # ==========================================
    # PROVIDER SEARCH
    # 5 TESTS
    # ==========================================

    def test_search_provider_by_business_name(self):

        response = self.client.get(
            self.list_url,
            {"q": "الأصالة"},
        )

        self.assertEqual(
            response.context["total_results"],
            1,
        )

        self.assertEqual(
            self.get_provider_ids(response),
            [self.provider1.pk],
        )

    def test_search_provider_by_username(self):

        response = self.client.get(
            self.list_url,
            {"q": "photography_provider"},
        )

        self.assertEqual(
            self.get_provider_ids(response),
            [self.provider2.pk],
        )

    def test_search_provider_by_full_name(self):

        response = self.client.get(
            self.list_url,
            {"q": "Abdullah Alharbi"},
        )

        self.assertEqual(
            self.get_provider_ids(response),
            [self.provider1.pk],
        )

    def test_search_provider_by_contact_information(self):

        search_values = (
            self.provider1.phone,
            self.provider1.public_email,
            self.provider_user1.email,
        )

        for search in search_values:

            with self.subTest(search=search):

                response = self.client.get(
                    self.list_url,
                    {"q": search},
                )

                self.assertEqual(
                    self.get_provider_ids(response),
                    [self.provider1.pk],
                )

    def test_search_provider_by_id(self):

        response = self.client.get(
            self.list_url,
            {"q": f"#{self.provider2.pk}"},
        )

        self.assertEqual(
            self.get_provider_ids(response),
            [self.provider2.pk],
        )

    # ==========================================
    # PROVIDER FILTERS AND CATEGORIES
    # 9 TESTS
    # ==========================================

    def test_filter_providers_by_city(self):

        response = self.client.get(
            self.list_url,
            {"city": "الرياض"},
        )

        self.assertCountEqual(
            self.get_provider_ids(response),
            [
                self.provider1.pk,
                self.provider2.pk,
                self.provider3.pk,
            ],
        )

    def test_filter_providers_by_verification(self):

        cases = (
            (
                ProviderProfile.Verification.APPROVED,
                [
                    self.provider1.pk,
                    self.provider4.pk,
                ],
            ),
            (
                ProviderProfile.Verification.PENDING,
                [self.provider2.pk],
            ),
            (
                ProviderProfile.Verification.REJECTED,
                [self.provider3.pk],
            ),
        )

        for verification, expected_ids in cases:

            with self.subTest(verification=verification):

                response = self.client.get(
                    self.list_url,
                    {"verification": verification},
                )

                self.assertCountEqual(
                    self.get_provider_ids(response),
                    expected_ids,
                )

    def test_filter_providers_by_activity_status(self):

        cases = (
            (
                ProviderProfile.Status.ACTIVE,
                [
                    self.provider1.pk,
                    self.provider2.pk,
                    self.provider4.pk,
                ],
            ),
            (
                ProviderProfile.Status.SUSPENDED,
                [self.provider3.pk],
            ),
        )

        for status, expected_ids in cases:

            with self.subTest(status=status):

                response = self.client.get(
                    self.list_url,
                    {"status": status},
                )

                self.assertCountEqual(
                    self.get_provider_ids(response),
                    expected_ids,
                )

    def test_filter_providers_by_account_status(self):

        cases = (
            (
                "active",
                [
                    self.provider1.pk,
                    self.provider2.pk,
                    self.provider3.pk,
                ],
            ),
            (
                "inactive",
                [self.provider4.pk],
            ),
        )

        for status, expected_ids in cases:

            with self.subTest(status=status):

                response = self.client.get(
                    self.list_url,
                    {"account_status": status},
                )

                self.assertCountEqual(
                    self.get_provider_ids(response),
                    expected_ids,
                )

    def test_filter_providers_by_category(self):

        cases = (
            (
                "hospitality",
                [self.provider1.pk],
            ),
            (
                "photography",
                [self.provider2.pk],
            ),
            (
                "catering",
                [self.provider1.pk],
            ),
            (
                "wedding-halls",
                [self.provider3.pk],
            ),
        )

        for category, expected_ids in cases:

            with self.subTest(category=category):

                response = self.client.get(
                    self.list_url,
                    {"category": category},
                )

                self.assertEqual(
                    self.get_provider_ids(response),
                    expected_ids,
                )

                self.assertEqual(
                    response.context["selected_category"],
                    category,
                )

    def test_filter_by_disabled_category(self):

        response = self.client.get(
            self.list_url,
            {
                "category": self.disabled_category.slug,
            },
        )

        self.assertEqual(
            self.get_provider_ids(response),
            [self.provider1.pk],
        )

        self.assertIn(
            self.disabled_category,
            response.context["categories"],
        )

        provider = response.context["page_obj"][0]

        category = next(
            category
            for category in provider.service_categories
            if category.pk == self.disabled_category.pk
        )

        self.assertFalse(
            category.is_active,
        )

    def test_category_filter_preserves_total_service_counts(self):

        response = self.client.get(
            self.list_url,
            {
                "category": "hospitality",
            },
        )

        self.assertEqual(
            response.context["total_results"],
            1,
        )

        provider = response.context["page_obj"][0]

        self.assertEqual(
            provider.pk,
            self.provider1.pk,
        )

        self.assertEqual(
            provider.services_count,
            5,
        )

        self.assertEqual(
            provider.published_services_count,
            2,
        )

        self.assertEqual(
            response.context["statistics"]["total_providers"],
            4,
        )

    def test_multiple_categories_are_displayed_without_duplicates(self):

        response = self.client.get(
            self.list_url,
        )

        providers = {
            provider.pk: provider
            for provider in response.context["page_obj"]
        }

        provider = providers[self.provider1.pk]

        category_slugs = [
            category.slug
            for category in provider.service_categories
        ]

        self.assertCountEqual(
            category_slugs,
            [
                "hospitality",
                "catering",
                "disabled-test-category",
            ],
        )

        self.assertEqual(
            len(category_slugs),
            len(set(category_slugs)),
        )

        photography_provider = providers[self.provider2.pk]

        self.assertEqual(
            [
                category.slug
                for category in photography_provider.service_categories
            ],
            ["photography"],
        )

    def test_combined_filters_and_no_matching_results(self):

        response = self.client.get(
            self.list_url,
            {
                "city": "الرياض",
                "category": "hospitality",
                "verification": "approved",
                "status": "active",
                "account_status": "active",
            },
        )

        self.assertEqual(
            self.get_provider_ids(response),
            [self.provider1.pk],
        )

        response = self.client.get(
            self.list_url,
            {
                "category": "hospitality",
                "verification": "rejected",
            },
        )

        self.assertEqual(
            response.context["total_results"],
            0,
        )

        self.assertContains(
            response,
            "لا توجد نتائج مطابقة",
        )

    # ==========================================
    # SORTING AND PAGINATION
    # 4 TESTS
    # ==========================================

    def test_provider_sorting_by_service_count(self):

        response = self.client.get(
            self.list_url,
            {"sort": "services_high"},
        )

        self.assertEqual(
            self.get_provider_ids(response),
            [
                self.provider1.pk,
                self.provider2.pk,
                self.provider3.pk,
                self.provider4.pk,
            ],
        )

        response = self.client.get(
            self.list_url,
            {"sort": "services_low"},
        )

        self.assertEqual(
            self.get_provider_ids(response),
            [
                self.provider4.pk,
                self.provider3.pk,
                self.provider2.pk,
                self.provider1.pk,
            ],
        )

    def test_provider_sorting_by_creation_date(self):

        newest_ids = list(
            ProviderProfile.objects.order_by(
                "-created_at",
                "-pk",
            ).values_list(
                "pk",
                flat=True,
            )
        )

        response = self.client.get(
            self.list_url,
            {"sort": "newest"},
        )

        self.assertEqual(
            self.get_provider_ids(response),
            newest_ids,
        )

        response = self.client.get(
            self.list_url,
            {"sort": "oldest"},
        )

        self.assertEqual(
            self.get_provider_ids(response),
            list(reversed(newest_ids)),
        )

    def test_provider_name_sorting_and_invalid_sort(self):

        expected_ids = list(
            ProviderProfile.objects.order_by(
                "business_name",
                "pk",
            ).values_list(
                "pk",
                flat=True,
            )
        )

        response = self.client.get(
            self.list_url,
            {"sort": "name"},
        )

        self.assertEqual(
            self.get_provider_ids(response),
            expected_ids,
        )

        response = self.client.get(
            self.list_url,
            {"sort": "invalid"},
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response.context["selected_sort"],
            "newest",
        )

    def test_provider_pagination_preserves_filters(self):

        for i in range(17):

            user = User.objects.create_user(
                username=f"pagination_provider_{i}",
                email=f"pagination-provider-{i}@example.com",
                role="provider",
            )

            ProviderProfile.objects.create(
                user=user,
                business_name=f"Pagination Provider {i}",
                city="الرياض",
            )

        response = self.client.get(
            self.list_url,
            {
                "city": "الرياض",
                "sort": "oldest",
                "page": 2,
            },
        )

        page_obj = response.context["page_obj"]

        self.assertEqual(
            response.context["total_results"],
            20,
        )

        self.assertEqual(
            page_obj.paginator.num_pages,
            2,
        )

        self.assertEqual(
            page_obj.number,
            2,
        )

        self.assertEqual(
            len(page_obj.object_list),
            5,
        )

        query_params = response.context["query_params"]

        self.assertIn(
            "city=",
            query_params,
        )

        self.assertIn(
            "sort=oldest",
            query_params,
        )

        self.assertNotIn(
            "page=",
            query_params,
        )

    # ==========================================
    # PROVIDER DETAILS AND SERVICES
    # 6 TESTS
    # ==========================================

    def test_provider_detail_displays_correct_information(self):

        response = self.client.get(
            self.detail_url,
        )

        self.assertEqual(
            response.context["provider"],
            self.provider1,
        )

        self.assertEqual(
            response.context["account"],
            self.provider_user1,
        )

        self.assertContains(
            response,
            self.provider1.business_name,
        )

        self.assertContains(
            response,
            self.provider1.phone,
        )

        self.assertContains(
            response,
            "مجالات الخدمات",
        )

        self.assertEqual(
            response.context["service_statistics"]["total_services"],
            5,
        )

        self.assertEqual(
            response.context["service_statistics"]["published_services"],
            2,
        )

        self.assertCountEqual(
            [
                category.slug
                for category in response.context["category_statistics"]
            ],
            [
                "hospitality",
                "catering",
                "disabled-test-category",
            ],
        )

    def test_provider_detail_only_displays_own_services(self):

        response = self.client.get(
            self.detail_url,
        )

        self.assertCountEqual(
            self.get_service_ids(response),
            [
                self.hospitality_service.pk,
                self.hospitality_draft.pk,
                self.hospitality_archived.pk,
                self.catering_service.pk,
                self.disabled_category_service.pk,
            ],
        )

        self.assertNotContains(
            response,
            self.photography_service.name,
        )

        self.assertNotContains(
            response,
            self.venue_service.name,
        )

    def test_filter_provider_services_by_status(self):

        cases = (
            (
                Service.Status.PUBLISHED,
                [
                    self.hospitality_service.pk,
                    self.catering_service.pk,
                ],
            ),
            (
                Service.Status.DRAFT,
                [
                    self.hospitality_draft.pk,
                    self.disabled_category_service.pk,
                ],
            ),
            (
                Service.Status.ARCHIVED,
                [
                    self.hospitality_archived.pk,
                ],
            ),
        )

        for status, expected_ids in cases:

            with self.subTest(status=status):

                response = self.client.get(
                    self.detail_url,
                    {"service_status": status},
                )

                self.assertCountEqual(
                    self.get_service_ids(response),
                    expected_ids,
                )

                self.assertEqual(
                    response.context["selected_service_status"],
                    status,
                )

                self.assertEqual(
                    response.context["service_statistics"]["total_services"],
                    5,
                )

    def test_provider_without_services(self):

        response = self.client.get(
            reverse(
                "dashboard:provider_detail",
                kwargs={
                    "pk": self.provider4.pk,
                },
            )
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response.context["service_statistics"],
            {
                "total_services": 0,
                "published_services": 0,
                "draft_services": 0,
                "archived_services": 0,
            },
        )

        self.assertEqual(
            list(response.context["category_statistics"]),
            [],
        )

        self.assertEqual(
            response.context["total_results"],
            0,
        )

        self.assertContains(
            response,
            "لا توجد خدمات مصنفة",
        )

        self.assertContains(
            response,
            "لا توجد خدمات",
        )

    def test_provider_service_pagination(self):

        for i in range(12):

            Service.objects.create(
                provider=self.provider1,
                category=self.hospitality_category,
                name=f"Pagination Service {i}",
                description="خدمة تجريبية.",
                base_price=Decimal("100.00"),
                pricing_unit=Service.PricingUnit.PER_EVENT,
                status=Service.Status.DRAFT,
                details={
                    "staff_count": 1,
                },
            )

        response = self.client.get(
            self.detail_url,
            {
                "service_status": "draft",
                "page": 2,
            },
        )

        page_obj = response.context["page_obj"]

        self.assertEqual(
            response.context["total_results"],
            14,
        )

        self.assertEqual(
            page_obj.number,
            2,
        )

        self.assertEqual(
            page_obj.paginator.num_pages,
            2,
        )

        self.assertEqual(
            len(page_obj.object_list),
            4,
        )

        self.assertEqual(
            response.context["service_statistics"]["total_services"],
            17,
        )

        self.assertEqual(
            response.context["query_params"],
            "service_status=draft",
        )

        for service in page_obj:

            self.assertEqual(
                service.provider_id,
                self.provider1.pk,
            )

            self.assertEqual(
                service.status,
                Service.Status.DRAFT,
            )

    def test_nonexistent_provider_returns_404(self):

        nonexistent_id = (
            ProviderProfile.objects.order_by(
                "-pk",
            ).first().pk + 10000
        )

        response = self.client.get(
            reverse(
                "dashboard:provider_detail",
                kwargs={
                    "pk": nonexistent_id,
                },
            )
        )

        self.assertEqual(
            response.status_code,
            404,
        )


# ==========================================
# CATEGORY MANAGEMENT TESTS
# ==========================================

import json

from copy import deepcopy
from unittest.mock import patch

from django.contrib.admin.models import (
    LogEntry,
    ADDITION,
    CHANGE,
)

from django.db import IntegrityError

from .forms import CategoryForm, CategorySchemaForm

from .category_views import (
    get_category_statistics,
    get_category_service_statistics,
    generate_schema_token,
    validate_schema_token,
)


class CategoryManagementTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        # ==================================
        # ACCOUNTS
        # ==================================

        cls.admin = User.objects.create_superuser(
            username="category_admin",
            email="category-admin@example.com",
            password="AdminTest123!",
        )

        cls.customer = User.objects.create_user(
            username="category_customer",
            email="category-customer@example.com",
            role="customer",
        )

        cls.staff = User.objects.create_user(
            username="category_staff",
            email="category-staff@example.com",
            role="customer",
            is_staff=True,
        )

        cls.provider_user = User.objects.create_user(
            username="category_provider",
            email="category-provider@example.com",
            role="provider",
            is_active=True,
        )

        cls.second_provider_user = User.objects.create_user(
            username="category_second_provider",
            email="category-second-provider@example.com",
            role="provider",
            is_active=True,
        )


        # ==================================
        # PROVIDER PROFILES
        # ==================================

        cls.provider = ProviderProfile.objects.create(
            user=cls.provider_user,
            business_name="مزود اختبار التصنيفات",
            description="مزود تجريبي للاختبارات.",
            city="الرياض",
            address="حي الياسمين",
            latitude=Decimal("24.826000"),
            longitude=Decimal("46.637000"),
            coverage_radius_km=50,
            phone="0500000010",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=(
                ProviderProfile.Verification.APPROVED
            ),
        )

        cls.second_provider = ProviderProfile.objects.create(
            user=cls.second_provider_user,
            business_name="مزود اختبار إضافي",
            description="مزود تجريبي إضافي.",
            city="الرياض",
            address="حي النرجس",
            latitude=Decimal("24.852000"),
            longitude=Decimal("46.683000"),
            coverage_radius_km=40,
            phone="0500000011",
            status=ProviderProfile.Status.ACTIVE,
            verification_status=(
                ProviderProfile.Verification.APPROVED
            ),
        )


        # ==================================
        # TEST CATEGORIES
        # ==================================

        cls.category = Category.objects.create(
            name="ضيافة الاختبار",
            slug="category-test-hospitality",
            description="تصنيف تجريبي للضيافة.",
            icon="bi-cup-hot",
            order=10,
            is_active=True,
            fields_schema=[
                {
                    "name": "staff_count",
                    "label": "عدد العاملين",
                    "kind": "int",
                    "required": True,
                },
                {
                    "name": "duration_hours",
                    "label": "مدة الخدمة",
                    "kind": "decimal",
                },
                {
                    "name": "beverages",
                    "label": "المشروبات المشمولة",
                    "kind": "text",
                },
            ],
        )

        cls.unused_category = Category.objects.create(
            name="تصنيف الاختبار غير المستخدم",
            slug="category-test-unused",
            icon="bi-grid",
            order=20,
            is_active=True,
            fields_schema=[],
        )

        cls.inactive_category = Category.objects.create(
            name="تصنيف الاختبار المعطل",
            slug="category-test-inactive",
            icon="bi-grid",
            order=30,
            is_active=False,
            fields_schema=[],
        )

        # Categories may already exist through migrations.

        cls.venue_category, _ = (
            Category.objects.get_or_create(
                slug="wedding-halls",
                defaults={
                    "name": "قاعات الأفراح",
                    "is_active": True,
                    "fields_schema": [
                        {
                            "name": "max_guests",
                            "label": "الحد الأقصى للضيوف",
                            "kind": "int",
                            "required": True,
                        },
                    ],
                },
            )
        )

        cls.chalet_category, _ = (
            Category.objects.get_or_create(
                slug="chalets",
                defaults={
                    "name": "الاستراحات والشاليهات",
                    "is_active": True,
                    "fields_schema": [
                        {
                            "name": "max_guests",
                            "label": "الحد الأقصى للضيوف",
                            "kind": "int",
                            "required": True,
                        },
                    ],
                },
            )
        )


        # ==================================
        # TEST SERVICES
        # ==================================

        cls.published_service = Service.objects.create(
            provider=cls.provider,
            category=cls.category,
            name="ضيافة منشورة للاختبار",
            description="خدمة ضيافة منشورة.",
            base_price=Decimal("500.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            capacity=100,
            city="الرياض",
            status=Service.Status.PUBLISHED,
            details={
                "staff_count": 3,
                "duration_hours": 4,
                "beverages": "قهوة وشاي",
            },
        )

        cls.second_published_service = Service.objects.create(
            provider=cls.second_provider,
            category=cls.category,
            name="ضيافة منشورة إضافية",
            description="خدمة منشورة لمزود آخر.",
            base_price=Decimal("700.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            capacity=150,
            city="الرياض",
            status=Service.Status.PUBLISHED,
            details={
                "staff_count": 5,
                "duration_hours": 6,
            },
        )

        cls.draft_service = Service.objects.create(
            provider=cls.provider,
            category=cls.category,
            name="ضيافة مسودة للاختبار",
            description="خدمة غير منشورة.",
            base_price=Decimal("300.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            status=Service.Status.DRAFT,
            details={
                "staff_count": 2,
                "duration_hours": 3,
            },
        )

        cls.archived_service = Service.objects.create(
            provider=cls.provider,
            category=cls.category,
            name="ضيافة مؤرشفة للاختبار",
            description="خدمة مؤرشفة.",
            base_price=Decimal("200.00"),
            pricing_unit=Service.PricingUnit.PER_EVENT,
            status=Service.Status.ARCHIVED,
            details={
                "staff_count": 1,
                "beverages": "قهوة",
            },
        )


    # ==========================================
    # SETUP AND HELPERS
    # ==========================================

    def setUp(self):

        self.client.force_login(self.admin)

        self.list_url = reverse(
            "dashboard:categories_list",
        )

        self.create_url = reverse(
            "dashboard:category_create",
        )

        self.detail_url = reverse(
            "dashboard:category_detail",
            kwargs={"pk": self.category.pk},
        )

        self.edit_url = reverse(
            "dashboard:category_edit",
            kwargs={"pk": self.category.pk},
        )

        self.schema_url = reverse(
            "dashboard:category_schema_edit",
            kwargs={"pk": self.category.pk},
        )

        self.status_url = reverse(
            "dashboard:category_status_update",
            kwargs={"pk": self.category.pk},
        )


    def get_result_ids(self, response):

        return [
            item.pk
            for item in response.context["page_obj"]
        ]


    def category_logs(self, category=None):

        category = category or self.category

        return LogEntry.objects.filter(
            content_type__app_label="services",
            content_type__model="category",
            object_id=str(category.pk),
        ).order_by(
            "-action_time",
            "-pk",
        )


    def get_log_payload(self, category=None):

        entry = self.category_logs(category).first()

        self.assertIsNotNone(entry)

        return json.loads(entry.change_message)


    def get_create_data(self, **overrides):

        data = {
            "name": "خدمات النقل التجريبية",
            "slug": "category-test-transportation",
            "description": "خدمات نقل ضيوف المناسبات.",
            "icon": "bi-car-front",
            "order": 40,
            "is_active": "on",
        }

        data.update(overrides)

        return data


    def get_edit_data(self, **overrides):

        self.category.refresh_from_db()

        data = {
            "name": self.category.name,
            "slug": self.category.slug,
            "description": self.category.description,
            "icon": self.category.icon,
            "order": self.category.order,
        }

        data.update(overrides)

        return data


    def get_schema(self):

        self.category.refresh_from_db()

        return deepcopy(
            self.category.fields_schema
        )


    def post_schema(
        self,
        schema,
        token=None,
        category=None,
    ):

        category = category or self.category

        if token is None:

            category.refresh_from_db()

            token = generate_schema_token(
                category
            )

        return self.client.post(
            reverse(
                "dashboard:category_schema_edit",
                kwargs={"pk": category.pk},
            ),
            {
                "fields_schema": json.dumps(
                    schema,
                    ensure_ascii=False,
                ),
                "schema_token": token,
            },
        )


    def optional_field(self):

        return {
            "name": "uniform_color",
            "label": "لون زي العاملين",
            "kind": "text",
            "required": False,
            "help": "حدد لون الزي.",
        }


    # ==========================================
    # ACCESS CONTROL
    # ==========================================

    def test_admin_can_access_category_pages(self):

        pages = (
            (
                self.list_url,
                "dashboard/categories/list.html",
            ),
            (
                self.detail_url,
                "dashboard/categories/detail.html",
            ),
            (
                self.create_url,
                "dashboard/categories/form.html",
            ),
            (
                self.edit_url,
                "dashboard/categories/form.html",
            ),
            (
                self.schema_url,
                "dashboard/categories/schema_form.html",
            ),
        )

        for url, template in pages:

            with self.subTest(url=url):

                response = self.client.get(url)

                self.assertEqual(
                    response.status_code,
                    200,
                )

                self.assertTemplateUsed(
                    response,
                    template,
                )


    def test_anonymous_cannot_access_category_pages(self):

        self.client.logout()

        for url in (
            self.list_url,
            self.detail_url,
            self.create_url,
            self.edit_url,
            self.schema_url,
        ):

            with self.subTest(url=url):

                response = self.client.get(url)

                self.assertEqual(
                    response.status_code,
                    302,
                )


    def test_non_admin_accounts_cannot_access_category_pages(self):

        users = (
            self.customer,
            self.staff,
            self.provider_user,
        )

        urls = (
            self.list_url,
            self.detail_url,
            self.create_url,
            self.edit_url,
            self.schema_url,
        )

        for user in users:

            self.client.force_login(user)

            for url in urls:

                with self.subTest(
                    user=user.username,
                    url=url,
                ):

                    response = self.client.get(url)

                    self.assertEqual(
                        response.status_code,
                        403,
                    )


    def test_non_admin_cannot_modify_categories(self):

        original_schema = self.get_schema()

        requests = (
            (
                self.create_url,
                self.get_create_data(),
            ),
            (
                self.edit_url,
                self.get_edit_data(
                    name="Unauthorized name",
                ),
            ),
            (
                self.schema_url,
                {
                    "fields_schema": "[]",
                    "schema_token": (
                        generate_schema_token(
                            self.category
                        )
                    ),
                },
            ),
            (
                self.status_url,
                {"action": "deactivate"},
            ),
        )

        for user in (
            self.customer,
            self.staff,
            self.provider_user,
        ):

            self.client.force_login(user)

            for url, data in requests:

                with self.subTest(
                    user=user.username,
                    url=url,
                ):

                    response = self.client.post(
                        url,
                        data,
                    )

                    self.assertEqual(
                        response.status_code,
                        403,
                    )

        self.category.refresh_from_db()

        self.assertEqual(
            self.category.name,
            "ضيافة الاختبار",
        )

        self.assertTrue(
            self.category.is_active
        )

        self.assertEqual(
            self.category.fields_schema,
            original_schema,
        )

        self.assertFalse(
            Category.objects.filter(
                slug="category-test-transportation",
            ).exists()
        )

        self.assertFalse(
            self.category_logs().exists()
        )


    def test_category_read_only_pages_reject_post(self):

        for url in (
            self.list_url,
            self.detail_url,
        ):

            with self.subTest(url=url):

                response = self.client.post(url)

                self.assertEqual(
                    response.status_code,
                    405,
                )


    def test_category_status_requires_post(self):

        response = self.client.get(
            self.status_url,
        )

        self.assertEqual(
            response.status_code,
            405,
        )

        self.category.refresh_from_db()

        self.assertTrue(
            self.category.is_active
        )

        self.assertFalse(
            self.category_logs().exists()
        )


    def test_category_mutations_require_csrf(self):

        csrf_client = Client(
            enforce_csrf_checks=True,
        )

        csrf_client.force_login(self.admin)

        requests = (
            (
                self.create_url,
                self.get_create_data(),
            ),
            (
                self.edit_url,
                self.get_edit_data(),
            ),
            (
                self.schema_url,
                {
                    "fields_schema": "[]",
                    "schema_token": (
                        generate_schema_token(
                            self.category
                        )
                    ),
                },
            ),
            (
                self.status_url,
                {"action": "deactivate"},
            ),
        )

        for url, data in requests:

            with self.subTest(url=url):

                response = csrf_client.post(
                    url,
                    data,
                )

                self.assertEqual(
                    response.status_code,
                    403,
                )

        self.category.refresh_from_db()

        self.assertTrue(
            self.category.is_active
        )


    def test_nonexistent_category_returns_404(self):

        missing_pk = (
            Category.objects.order_by(
                "-pk"
            ).first().pk + 10000
        )

        for name in (
            "category_detail",
            "category_edit",
            "category_schema_edit",
        ):

            with self.subTest(name=name):

                response = self.client.get(
                    reverse(
                        f"dashboard:{name}",
                        kwargs={"pk": missing_pk},
                    )
                )

                self.assertEqual(
                    response.status_code,
                    404,
                )

        response = self.client.post(
            reverse(
                "dashboard:category_status_update",
                kwargs={"pk": missing_pk},
            ),
            {"action": "deactivate"},
        )

        self.assertEqual(
            response.status_code,
            404,
        )


    # ==========================================
    # CATEGORY STATISTICS
    # ==========================================

    def test_category_statistics_without_duplicate_counts(self):

        statistics = get_category_statistics()

        self.assertEqual(
            statistics["total_categories"],
            Category.objects.count(),
        )

        self.assertEqual(
            statistics["active_categories"],
            Category.objects.filter(
                is_active=True,
            ).count(),
        )

        self.assertEqual(
            statistics["inactive_categories"],
            Category.objects.filter(
                is_active=False,
            ).count(),
        )

        self.assertEqual(
            statistics["used_categories"],
            Category.objects.filter(
                services__isnull=False,
            ).distinct().count(),
        )

        self.assertEqual(
            statistics["unused_categories"],
            Category.objects.filter(
                services__isnull=True,
            ).count(),
        )

        self.assertEqual(
            statistics["total_services"],
            4,
        )

        self.assertEqual(
            statistics["published_services"],
            2,
        )

        self.assertEqual(
            statistics["draft_services"],
            1,
        )

        self.assertEqual(
            statistics["archived_services"],
            1,
        )

        self.assertEqual(
            statistics["total_providers"],
            2,
        )


    def test_category_service_statistics(self):

        statistics = (
            get_category_service_statistics(
                self.category
            )
        )

        self.assertEqual(
            statistics,
            {
                "total_services": 4,
                "published_services": 2,
                "draft_services": 1,
                "archived_services": 1,
                "total_providers": 2,
            },
        )


    def test_unused_category_has_zero_service_statistics(self):

        statistics = (
            get_category_service_statistics(
                self.unused_category
            )
        )

        self.assertEqual(
            statistics,
            {
                "total_services": 0,
                "published_services": 0,
                "draft_services": 0,
                "archived_services": 0,
                "total_providers": 0,
            },
        )


    def test_category_list_annotations_are_correct(self):

        response = self.client.get(
            self.list_url,
            {"q": self.category.slug},
        )

        category = response.context[
            "page_obj"
        ][0]

        self.assertEqual(
            category.pk,
            self.category.pk,
        )

        self.assertEqual(
            category.services_count,
            4,
        )

        self.assertEqual(
            category.published_services_count,
            2,
        )

        self.assertEqual(
            category.providers_count,
            2,
        )


    # ==========================================
    # SEARCH, FILTERS AND SORTING
    # ==========================================

    def test_search_categories(self):

        search_values = (
            self.category.name,
            self.category.slug,
            self.category.description,
            f"#{self.category.pk}",
        )

        for search in search_values:

            with self.subTest(search=search):

                response = self.client.get(
                    self.list_url,
                    {"q": search},
                )

                self.assertEqual(
                    self.get_result_ids(response),
                    [self.category.pk],
                )


    def test_category_status_filter(self):

        for status, active in (
            ("active", True),
            ("inactive", False),
        ):

            with self.subTest(status=status):

                response = self.client.get(
                    self.list_url,
                    {"status": status},
                )

                expected_count = (
                    Category.objects.filter(
                        is_active=active,
                    ).count()
                )

                self.assertEqual(
                    response.context["total_results"],
                    expected_count,
                )

                for category in response.context[
                    "page_obj"
                ]:

                    self.assertEqual(
                        category.is_active,
                        active,
                    )


    def test_category_usage_filter(self):

        response = self.client.get(
            self.list_url,
            {"usage": "used"},
        )

        self.assertEqual(
            self.get_result_ids(response),
            [self.category.pk],
        )

        response = self.client.get(
            self.list_url,
            {"usage": "unused"},
        )

        self.assertNotIn(
            self.category.pk,
            self.get_result_ids(response),
        )

        self.assertIn(
            self.unused_category.pk,
            self.get_result_ids(response),
        )


    def test_category_combined_filters(self):

        response = self.client.get(
            self.list_url,
            {
                "q": "category-test",
                "status": "active",
                "usage": "used",
            },
        )

        self.assertEqual(
            self.get_result_ids(response),
            [self.category.pk],
        )


    def test_category_search_without_results(self):

        response = self.client.get(
            self.list_url,
            {"q": "nonexistent-category-xyz"},
        )

        self.assertEqual(
            response.context["total_results"],
            0,
        )


    def test_category_sorting_by_service_count(self):

        response = self.client.get(
            self.list_url,
            {
                "q": "category-test",
                "sort": "services_high",
            },
        )

        self.assertEqual(
            self.get_result_ids(response)[0],
            self.category.pk,
        )

        response = self.client.get(
            self.list_url,
            {
                "q": "category-test",
                "sort": "services_low",
            },
        )

        self.assertEqual(
            self.get_result_ids(response)[-1],
            self.category.pk,
        )


    def test_category_sorting_by_display_order(self):

        response = self.client.get(
            self.list_url,
            {
                "q": "category-test",
                "sort": "display_order",
            },
        )

        self.assertEqual(
            self.get_result_ids(response),
            [
                self.category.pk,
                self.unused_category.pk,
                self.inactive_category.pk,
            ],
        )


    def test_invalid_category_filters_use_defaults(self):

        response = self.client.get(
            self.list_url,
            {
                "status": "invalid",
                "usage": "invalid",
                "sort": "invalid",
            },
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response.context["selected_status"],
            "",
        )

        self.assertEqual(
            response.context["selected_usage"],
            "",
        )

        self.assertEqual(
            response.context["selected_sort"],
            "display_order",
        )


    def test_category_pagination_preserves_filters(self):

        Category.objects.bulk_create([
            Category(
                name=f"Pagination Category {i}",
                slug=f"pagination-category-{i}",
                order=i,
                is_active=True,
            )
            for i in range(18)
        ])

        response = self.client.get(
            self.list_url,
            {
                "q": "pagination-category",
                "status": "active",
                "sort": "display_order",
                "page": 2,
            },
        )

        page = response.context["page_obj"]

        self.assertEqual(
            response.context["total_results"],
            18,
        )

        self.assertEqual(
            page.number,
            2,
        )

        self.assertEqual(
            page.paginator.num_pages,
            2,
        )

        self.assertEqual(
            len(page.object_list),
            3,
        )

        query_params = response.context[
            "query_params"
        ]

        self.assertIn(
            "q=pagination-category",
            query_params,
        )

        self.assertIn(
            "status=active",
            query_params,
        )

        self.assertNotIn(
            "page=",
            query_params,
        )


    # ==========================================
    # CATEGORY DETAIL
    # ==========================================

    def test_category_detail_information(self):

        response = self.client.get(
            self.detail_url,
        )

        self.assertEqual(
            response.context["category"],
            self.category,
        )

        self.assertEqual(
            response.context["schema_statistics"],
            {
                "total_fields": 3,
                "required_fields": 1,
                "optional_fields": 2,
            },
        )

        self.assertCountEqual(
            self.get_result_ids(response),
            [
                self.published_service.pk,
                self.second_published_service.pk,
                self.draft_service.pk,
                self.archived_service.pk,
            ],
        )


    def test_category_detail_filters_services_by_status(self):

        cases = (
            (
                Service.Status.PUBLISHED,
                [
                    self.published_service.pk,
                    self.second_published_service.pk,
                ],
            ),
            (
                Service.Status.DRAFT,
                [self.draft_service.pk],
            ),
            (
                Service.Status.ARCHIVED,
                [self.archived_service.pk],
            ),
        )

        for status, expected_ids in cases:

            with self.subTest(status=status):

                response = self.client.get(
                    self.detail_url,
                    {"service_status": status},
                )

                self.assertCountEqual(
                    self.get_result_ids(response),
                    expected_ids,
                )

                self.assertEqual(
                    response.context[
                        "service_statistics"
                    ]["total_services"],
                    4,
                )


    def test_category_detail_searches_services(self):

        response = self.client.get(
            self.detail_url,
            {"q": "ضيافة مؤرشفة للاختبار"},
        )

        self.assertEqual(
            self.get_result_ids(response),
            [self.archived_service.pk],
        )


    def test_category_detail_searches_provider(self):

        response = self.client.get(
            self.detail_url,
            {"q": self.second_provider.business_name},
        )

        self.assertEqual(
            self.get_result_ids(response),
            [self.second_published_service.pk],
        )


    def test_category_detail_service_pagination(self):

        for i in range(12):

            Service.objects.create(
                provider=self.provider,
                category=self.category,
                name=f"Category Pagination Service {i}",
                description="خدمة تجريبية.",
                base_price=Decimal("100.00"),
                pricing_unit=Service.PricingUnit.PER_EVENT,
                status=Service.Status.DRAFT,
                details={
                    "staff_count": 1,
                },
            )

        response = self.client.get(
            self.detail_url,
            {
                "service_status": "draft",
                "page": 2,
            },
        )

        page = response.context["page_obj"]

        self.assertEqual(
            response.context["total_results"],
            13,
        )

        self.assertEqual(
            page.number,
            2,
        )

        self.assertEqual(
            len(page.object_list),
            3,
        )

        self.assertEqual(
            response.context[
                "service_statistics"
            ]["total_services"],
            16,
        )

        self.assertEqual(
            response.context["query_params"],
            "service_status=draft",
        )


    # ==========================================
    # CREATE CATEGORY
    # ==========================================

    def test_admin_can_create_category(self):

        response = self.client.post(
            self.create_url,
            self.get_create_data(),
        )

        category = Category.objects.get(
            slug="category-test-transportation",
        )

        self.assertRedirects(
            response,
            reverse(
                "dashboard:category_detail",
                kwargs={"pk": category.pk},
            ),
        )

        self.assertTrue(
            category.is_active
        )

        self.assertEqual(
            category.fields_schema,
            [],
        )

        self.assertEqual(
            category.icon,
            "bi-car-front",
        )

        entry = self.category_logs(
            category
        ).first()

        self.assertEqual(
            entry.action_flag,
            ADDITION,
        )

        self.assertEqual(
            entry.user_id,
            self.admin.pk,
        )

        self.assertEqual(
            self.get_log_payload(
                category
            )["action"],
            "category_created",
        )


    def test_admin_can_create_inactive_category(self):

        data = self.get_create_data()

        data.pop("is_active")

        response = self.client.post(
            self.create_url,
            data,
        )

        self.assertEqual(
            response.status_code,
            302,
        )

        category = Category.objects.get(
            slug=data["slug"],
        )

        self.assertFalse(
            category.is_active
        )


    def test_duplicate_category_name_is_rejected(self):

        response = self.client.post(
            self.create_url,
            self.get_create_data(
                name=self.category.name,
            ),
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIn(
            "name",
            response.context["form"].errors,
        )

        self.assertFalse(
            Category.objects.filter(
                slug="category-test-transportation",
            ).exists()
        )


    def test_duplicate_category_slug_is_rejected(self):

        response = self.client.post(
            self.create_url,
            self.get_create_data(
                slug=self.category.slug,
            ),
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIn(
            "slug",
            response.context["form"].errors,
        )


    def test_invalid_category_slug_is_rejected(self):

        for slug in (
            "invalid_slug",
            "invalid--slug",
            "-invalid",
            "تصنيف",
        ):

            with self.subTest(slug=slug):

                form = CategoryForm(
                    data=self.get_create_data(
                        slug=slug,
                    ),
                )

                self.assertFalse(
                    form.is_valid()
                )

                self.assertIn(
                    "slug",
                    form.errors,
                )


    def test_invalid_category_icon_is_rejected(self):

        form = CategoryForm(
            data=self.get_create_data(
                icon="invalid icon",
            ),
        )

        self.assertFalse(
            form.is_valid()
        )

        self.assertIn(
            "icon",
            form.errors,
        )


    def test_empty_category_icon_uses_default(self):

        form = CategoryForm(
            data=self.get_create_data(
                icon="",
            ),
        )

        self.assertTrue(
            form.is_valid(),
            form.errors,
        )

        self.assertEqual(
            form.cleaned_data["icon"],
            "bi-grid",
        )


    def test_invalid_category_order_is_rejected(self):

        for order in (-1, 32768):

            with self.subTest(order=order):

                form = CategoryForm(
                    data=self.get_create_data(
                        order=order,
                    ),
                )

                self.assertFalse(
                    form.is_valid()
                )

                self.assertIn(
                    "order",
                    form.errors,
                )


    # ==========================================
    # EDIT CATEGORY
    # ==========================================

    def test_admin_can_edit_category(self):

        old_name = self.category.name

        response = self.client.post(
            self.edit_url,
            self.get_edit_data(
                name="اسم التصنيف المحدث",
                order=50,
            ),
        )

        self.assertRedirects(
            response,
            self.detail_url,
        )

        self.category.refresh_from_db()

        self.assertEqual(
            self.category.name,
            "اسم التصنيف المحدث",
        )

        self.assertEqual(
            self.category.order,
            50,
        )

        payload = self.get_log_payload()

        self.assertEqual(
            payload["action"],
            "category_updated",
        )

        self.assertEqual(
            payload["details"]["changes"]["name"],
            {
                "old": old_name,
                "new": "اسم التصنيف المحدث",
            },
        )

        self.assertEqual(
            self.category_logs().count(),
            1,
        )


    def test_existing_category_slug_cannot_be_changed(self):

        original_slug = self.category.slug

        response = self.client.post(
            self.edit_url,
            self.get_edit_data(
                slug="tampered-category-slug",
            ),
        )

        self.assertRedirects(
            response,
            self.detail_url,
        )

        self.category.refresh_from_db()

        self.assertEqual(
            self.category.slug,
            original_slug,
        )

        self.assertFalse(
            self.category_logs().exists()
        )


    def test_category_edit_cannot_change_active_status(self):

        response = self.client.post(
            self.edit_url,
            self.get_edit_data(
                is_active="",
            ),
        )

        self.assertRedirects(
            response,
            self.detail_url,
        )

        self.category.refresh_from_db()

        self.assertTrue(
            self.category.is_active
        )

        self.assertFalse(
            self.category_logs().exists()
        )


    def test_edit_cannot_reactivate_inactive_category(self):

        response = self.client.post(
            reverse(
                "dashboard:category_edit",
                kwargs={
                    "pk": self.inactive_category.pk,
                },
            ),
            {
                "name": self.inactive_category.name,
                "slug": self.inactive_category.slug,
                "description": (
                    self.inactive_category.description
                ),
                "icon": self.inactive_category.icon,
                "order": self.inactive_category.order,
                "is_active": "on",
            },
        )

        self.assertEqual(
            response.status_code,
            302,
        )

        self.inactive_category.refresh_from_db()

        self.assertFalse(
            self.inactive_category.is_active
        )


    def test_category_edit_preserves_dynamic_fields(self):

        original_schema = self.get_schema()

        response = self.client.post(
            self.edit_url,
            self.get_edit_data(
                description="وصف جديد",
                fields_schema="[]",
            ),
        )

        self.assertRedirects(
            response,
            self.detail_url,
        )

        self.category.refresh_from_db()

        self.assertEqual(
            self.category.fields_schema,
            original_schema,
        )

        self.assertEqual(
            self.category.services.count(),
            4,
        )


    def test_category_edit_without_changes_does_not_log(self):

        original_updated_at = self.category.updated_at

        response = self.client.post(
            self.edit_url,
            self.get_edit_data(),
        )

        self.assertRedirects(
            response,
            self.detail_url,
        )

        self.category.refresh_from_db()

        self.assertFalse(
            self.category_logs().exists()
        )

        self.assertEqual(
            self.category.updated_at,
            original_updated_at,
        )


    def test_status_field_exists_only_in_creation_form(self):

        create_form = CategoryForm()

        edit_form = CategoryForm(
            instance=self.category,
        )

        self.assertIn(
            "is_active",
            create_form.fields,
        )

        self.assertNotIn(
            "is_active",
            edit_form.fields,
        )

        self.assertTrue(
            edit_form.fields["slug"].disabled
        )


    # ==========================================
    # DYNAMIC SCHEMA — VALID CHANGES
    # ==========================================

    def test_admin_can_add_optional_dynamic_field(self):

        old_schema = self.get_schema()

        new_schema = (
            old_schema
            + [self.optional_field()]
        )

        response = self.post_schema(
            new_schema,
        )

        self.assertRedirects(
            response,
            self.detail_url,
        )

        self.category.refresh_from_db()

        self.assertEqual(
            len(self.category.fields_schema),
            4,
        )

        self.assertEqual(
            self.category.fields_schema[-1],
            self.optional_field(),
        )

        self.assertEqual(
            self.category.services.count(),
            4,
        )

        payload = self.get_log_payload()

        self.assertEqual(
            payload["action"],
            "category_schema_updated",
        )

        self.assertEqual(
            payload["details"]["old_schema"],
            old_schema,
        )

        self.assertEqual(
            payload["details"]["new_schema"],
            self.category.fields_schema,
        )

        self.assertEqual(
            self.category_logs().first().action_flag,
            CHANGE,
        )


    def test_admin_can_rename_field_label(self):

        schema = self.get_schema()

        schema[0]["label"] = "عدد أفراد فريق الضيافة"

        response = self.post_schema(schema)

        self.assertRedirects(
            response,
            self.detail_url,
        )

        self.category.refresh_from_db()

        self.assertEqual(
            self.category.fields_schema[0]["label"],
            "عدد أفراد فريق الضيافة",
        )

        self.published_service.refresh_from_db()

        self.assertEqual(
            self.published_service.details[
                "staff_count"
            ],
            3,
        )


    def test_admin_can_reorder_dynamic_fields(self):

        schema = self.get_schema()

        schema.reverse()

        response = self.post_schema(schema)

        self.assertRedirects(
            response,
            self.detail_url,
        )

        self.category.refresh_from_db()

        self.assertEqual(
            [
                field["name"]
                for field in self.category.fields_schema
            ],
            [
                "beverages",
                "duration_hours",
                "staff_count",
            ],
        )


    def test_unused_dynamic_field_can_be_removed(self):

        schema = (
            self.get_schema()
            + [self.optional_field()]
        )

        response = self.post_schema(schema)

        self.assertEqual(
            response.status_code,
            302,
        )

        schema = self.get_schema()

        schema = [
            field
            for field in schema
            if field["name"] != "uniform_color"
        ]

        response = self.post_schema(schema)

        self.assertRedirects(
            response,
            self.detail_url,
        )

        self.category.refresh_from_db()

        self.assertEqual(
            len(self.category.fields_schema),
            3,
        )


    def test_unused_category_accepts_empty_schema(self):

        response = self.post_schema(
            [],
            category=self.unused_category,
        )

        self.assertEqual(
            response.status_code,
            302,
        )

        self.unused_category.refresh_from_db()

        self.assertEqual(
            self.unused_category.fields_schema,
            [],
        )


    def test_equivalent_schema_does_not_create_audit_log(self):

        original_schema = self.get_schema()

        schema = deepcopy(original_schema)

        for field in schema:

            field.setdefault(
                "required",
                False,
            )

            field.setdefault(
                "help",
                "",
            )

        response = self.post_schema(schema)

        self.assertRedirects(
            response,
            self.detail_url,
        )

        self.category.refresh_from_db()

        self.assertEqual(
            self.category.fields_schema,
            original_schema,
        )

        self.assertFalse(
            self.category_logs().exists()
        )


    # ==========================================
    # DYNAMIC SCHEMA — DATA VALIDATION
    # ==========================================

    def test_invalid_schema_json_is_rejected(self):

        response = self.client.post(
            self.schema_url,
            {
                "fields_schema": "{invalid-json",
                "schema_token": (
                    generate_schema_token(
                        self.category
                    )
                ),
            },
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIn(
            "fields_schema",
            response.context["form"].errors,
        )


    def test_schema_must_be_a_list(self):

        for schema in (
            {},
            "invalid",
            123,
            None,
        ):

            with self.subTest(schema=schema):

                form = CategorySchemaForm(
                    data={
                        "fields_schema": json.dumps(
                            schema
                        ),
                    },
                    category=self.category,
                )

                self.assertFalse(
                    form.is_valid()
                )


    def test_duplicate_dynamic_field_names_are_rejected(self):

        schema = self.get_schema()

        schema.append(
            deepcopy(schema[0])
        )

        response = self.post_schema(schema)

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIn(
            "fields_schema",
            response.context["form"].errors,
        )

        self.assertFalse(
            self.category_logs().exists()
        )


    def test_unsupported_dynamic_field_type_is_rejected(self):

        schema = self.get_schema()

        schema[0]["kind"] = "file"

        response = self.post_schema(schema)

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIn(
            "fields_schema",
            response.context["form"].errors,
        )


    def test_invalid_dynamic_field_name_is_rejected(self):

        schema = self.get_schema()

        schema[0]["name"] = "Invalid Field"

        response = self.post_schema(schema)

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIn(
            "fields_schema",
            response.context["form"].errors,
        )


    def test_invalid_dynamic_field_required_value_is_rejected(self):

        schema = self.get_schema()

        schema[0]["required"] = "true"

        response = self.post_schema(schema)

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIn(
            "fields_schema",
            response.context["form"].errors,
        )


    def test_unsupported_dynamic_field_properties_are_rejected(self):

        schema = self.get_schema()

        schema[0]["unknown_property"] = "value"

        response = self.post_schema(schema)

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIn(
            "fields_schema",
            response.context["form"].errors,
        )


    def test_dynamic_field_count_limit(self):

        schema = [
            {
                "name": f"field_{i}",
                "label": f"Field {i}",
                "kind": "text",
                "required": False,
            }
            for i in range(
                CategorySchemaForm.MAX_FIELDS + 1
            )
        ]

        form = CategorySchemaForm(
            data={
                "fields_schema": json.dumps(schema),
            },
            category=self.unused_category,
        )

        self.assertFalse(
            form.is_valid()
        )

        self.assertIn(
            "fields_schema",
            form.errors,
        )


    def test_dynamic_field_label_and_help_limits(self):

        invalid_values = (
            ("label", ""),
            ("label", "x" * 101),
            ("help", "x" * 301),
        )

        for key, value in invalid_values:

            with self.subTest(key=key):

                field = self.optional_field()

                field[key] = value

                form = CategorySchemaForm(
                    data={
                        "fields_schema": json.dumps(
                            [field]
                        ),
                    },
                    category=self.unused_category,
                )

                self.assertFalse(
                    form.is_valid()
                )


    # ==========================================
    # DYNAMIC SCHEMA — SERVICE PROTECTION
    # ==========================================

    def test_cannot_remove_field_used_by_services(self):

        original_schema = self.get_schema()

        schema = [
            field
            for field in original_schema
            if field["name"] != "staff_count"
        ]

        response = self.post_schema(schema)

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIn(
            "fields_schema",
            response.context["form"].errors,
        )

        self.category.refresh_from_db()

        self.assertEqual(
            self.category.fields_schema,
            original_schema,
        )

        self.assertFalse(
            self.category_logs().exists()
        )


    def test_cannot_change_field_to_incompatible_type(self):

        original_schema = self.get_schema()

        schema = deepcopy(original_schema)

        schema[0]["kind"] = "bool"

        response = self.post_schema(schema)

        self.assertEqual(
            response.status_code,
            200,
        )

        self.category.refresh_from_db()

        self.assertEqual(
            self.category.fields_schema,
            original_schema,
        )


    def test_required_field_cannot_break_published_services(self):

        schema = self.get_schema()

        field = self.optional_field()

        field["required"] = True

        schema.append(field)

        response = self.post_schema(schema)

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIn(
            "fields_schema",
            response.context["form"].errors,
        )

        self.category.refresh_from_db()

        self.assertEqual(
            len(self.category.fields_schema),
            3,
        )


    def test_required_field_can_be_added_when_only_drafts_exist(self):

        Service.objects.filter(
            category=self.category,
        ).update(
            status=Service.Status.DRAFT,
        )

        schema = self.get_schema()

        field = self.optional_field()

        field["required"] = True

        schema.append(field)

        response = self.post_schema(schema)

        self.assertRedirects(
            response,
            self.detail_url,
        )

        self.category.refresh_from_db()

        self.assertTrue(
            self.category.fields_schema[-1]["required"]
        )


    def test_draft_service_data_is_protected(self):

        schema = (
            self.get_schema()
            + [self.optional_field()]
        )

        self.assertEqual(
            self.post_schema(schema).status_code,
            302,
        )

        details = deepcopy(
            self.draft_service.details
        )

        details["uniform_color"] = "أبيض"

        Service.objects.filter(
            pk=self.draft_service.pk,
        ).update(
            details=details,
        )

        schema = [
            field
            for field in self.get_schema()
            if field["name"] != "uniform_color"
        ]

        response = self.post_schema(schema)

        self.assertEqual(
            response.status_code,
            200,
        )

        self.draft_service.refresh_from_db()

        self.assertEqual(
            self.draft_service.details[
                "uniform_color"
            ],
            "أبيض",
        )


    def test_archived_service_data_is_protected(self):

        schema = (
            self.get_schema()
            + [self.optional_field()]
        )

        self.assertEqual(
            self.post_schema(schema).status_code,
            302,
        )

        details = deepcopy(
            self.archived_service.details
        )

        details["uniform_color"] = "أسود"

        Service.objects.filter(
            pk=self.archived_service.pk,
        ).update(
            details=details,
        )

        schema = [
            field
            for field in self.get_schema()
            if field["name"] != "uniform_color"
        ]

        response = self.post_schema(schema)

        self.assertEqual(
            response.status_code,
            200,
        )

        self.archived_service.refresh_from_db()

        self.assertEqual(
            self.archived_service.details[
                "uniform_color"
            ],
            "أسود",
        )


    def test_venue_capacity_field_cannot_be_removed(self):

        for category in (
            self.venue_category,
            self.chalet_category,
        ):

            with self.subTest(
                category=category.slug,
            ):

                schema = [
                    field
                    for field in category.fields_schema
                    if field["name"] != "max_guests"
                ]

                form = CategorySchemaForm(
                    data={
                        "fields_schema": json.dumps(
                            schema
                        ),
                    },
                    category=category,
                )

                self.assertFalse(
                    form.is_valid()
                )

                self.assertIn(
                    "max_guests",
                    str(form.errors),
                )


    def test_venue_capacity_field_cannot_change_type(self):

        schema = deepcopy(
            self.venue_category.fields_schema
        )

        for field in schema:

            if field["name"] == "max_guests":

                field["kind"] = "text"

        form = CategorySchemaForm(
            data={
                "fields_schema": json.dumps(
                    schema
                ),
            },
            category=self.venue_category,
        )

        self.assertFalse(
            form.is_valid()
        )


    def test_venue_capacity_field_must_remain_required(self):

        schema = deepcopy(
            self.venue_category.fields_schema
        )

        for field in schema:

            if field["name"] == "max_guests":

                field["required"] = False

        form = CategorySchemaForm(
            data={
                "fields_schema": json.dumps(
                    schema
                ),
            },
            category=self.venue_category,
        )

        self.assertFalse(
            form.is_valid()
        )


    # ==========================================
    # SCHEMA VERSION PROTECTION
    # ==========================================

    def test_valid_schema_token(self):

        token = generate_schema_token(
            self.category
        )

        self.assertTrue(
            validate_schema_token(
                self.category,
                token,
            )
        )


    def test_tampered_schema_token_is_rejected(self):

        original_schema = self.get_schema()

        token = (
            generate_schema_token(
                self.category
            ) + "invalid"
        )

        response = self.post_schema(
            original_schema
            + [self.optional_field()],
            token=token,
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertTrue(
            response.context[
                "form"
            ].non_field_errors()
        )

        self.category.refresh_from_db()

        self.assertEqual(
            self.category.fields_schema,
            original_schema,
        )


    def test_missing_schema_token_is_rejected(self):

        response = self.post_schema(
            self.get_schema()
            + [self.optional_field()],
            token="",
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertFalse(
            self.category_logs().exists()
        )


    def test_token_from_another_category_is_rejected(self):

        token = generate_schema_token(
            self.unused_category
        )

        response = self.post_schema(
            self.get_schema(),
            token=token,
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertTrue(
            response.context[
                "form"
            ].non_field_errors()
        )


    def test_stale_schema_token_cannot_overwrite_changes(self):

        original_schema = self.get_schema()

        old_token = generate_schema_token(
            self.category
        )

        updated_schema = deepcopy(
            original_schema
        )

        updated_schema[0]["label"] = (
            "عنوان محدث بواسطة أدمن آخر"
        )

        Category.objects.filter(
            pk=self.category.pk,
        ).update(
            fields_schema=updated_schema,
        )

        response = self.post_schema(
            original_schema
            + [self.optional_field()],
            token=old_token,
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.category.refresh_from_db()

        self.assertEqual(
            self.category.fields_schema,
            updated_schema,
        )

        self.assertFalse(
            self.category_logs().exists()
        )


    def test_expired_schema_token_is_rejected(self):

        token = generate_schema_token(
            self.category
        )

        import time

        future_time = (
            time.time() + 3601
        )

        with patch(
            "django.core.signing.time.time",
            return_value=future_time,
        ):

            self.assertFalse(
                validate_schema_token(
                    self.category,
                    token,
                )
            )


    # ==========================================
    # CATEGORY ACTIVATION AND DEACTIVATION
    # ==========================================

    def test_admin_can_deactivate_category(self):

        response = self.client.post(
            self.status_url,
            {"action": "deactivate"},
        )

        self.assertRedirects(
            response,
            self.detail_url,
        )

        self.category.refresh_from_db()

        self.assertFalse(
            self.category.is_active
        )

        payload = self.get_log_payload()

        self.assertEqual(
            payload["action"],
            "category_deactivated",
        )

        self.assertEqual(
            payload["details"]["old_status"],
            True,
        )

        self.assertEqual(
            payload["details"]["new_status"],
            False,
        )

        self.assertEqual(
            payload["details"]["related_services"],
            4,
        )


    def test_admin_can_reactivate_category(self):

        Category.objects.filter(
            pk=self.category.pk,
        ).update(
            is_active=False,
        )

        response = self.client.post(
            self.status_url,
            {"action": "activate"},
        )

        self.assertRedirects(
            response,
            self.detail_url,
        )

        self.category.refresh_from_db()

        self.assertTrue(
            self.category.is_active
        )

        payload = self.get_log_payload()

        self.assertEqual(
            payload["action"],
            "category_activated",
        )


    def test_deactivation_hides_public_services(self):

        public_services = (
            Service.objects.public().filter(
                category=self.category,
            )
        )

        self.assertEqual(
            public_services.count(),
            2,
        )

        self.client.post(
            self.status_url,
            {"action": "deactivate"},
        )

        self.assertEqual(
            public_services.count(),
            0,
        )

        self.assertEqual(
            self.category.services.count(),
            4,
        )


    def test_reactivation_restores_eligible_public_services(self):

        self.client.post(
            self.status_url,
            {"action": "deactivate"},
        )

        self.assertEqual(
            Service.objects.public().filter(
                category=self.category,
            ).count(),
            0,
        )

        self.client.post(
            self.status_url,
            {"action": "activate"},
        )

        self.assertCountEqual(
            list(
                Service.objects.public().filter(
                    category=self.category,
                ).values_list(
                    "pk",
                    flat=True,
                )
            ),
            [
                self.published_service.pk,
                self.second_published_service.pk,
            ],
        )


    def test_status_changes_preserve_service_data(self):

        service_fields = (
            "pk",
            "name",
            "status",
            "base_price",
            "details",
            "provider_id",
            "category_id",
            "updated_at",
        )

        before = list(
            self.category.services.order_by(
                "pk"
            ).values(*service_fields)
        )

        self.client.post(
            self.status_url,
            {"action": "deactivate"},
        )

        self.client.post(
            self.status_url,
            {"action": "activate"},
        )

        after = list(
            self.category.services.order_by(
                "pk"
            ).values(*service_fields)
        )

        self.assertEqual(
            before,
            after,
        )


    def test_repeated_deactivation_does_not_duplicate_log(self):

        for _ in range(2):

            response = self.client.post(
                self.status_url,
                {"action": "deactivate"},
            )

            self.assertEqual(
                response.status_code,
                302,
            )

        self.category.refresh_from_db()

        self.assertFalse(
            self.category.is_active
        )

        self.assertEqual(
            self.category_logs().count(),
            1,
        )


    def test_activating_active_category_does_not_log(self):

        response = self.client.post(
            self.status_url,
            {"action": "activate"},
        )

        self.assertRedirects(
            response,
            self.detail_url,
        )

        self.assertFalse(
            self.category_logs().exists()
        )


    def test_invalid_category_status_action_is_rejected(self):

        response = self.client.post(
            self.status_url,
            {"action": "delete"},
        )

        self.assertRedirects(
            response,
            self.detail_url,
        )

        self.category.refresh_from_db()

        self.assertTrue(
            self.category.is_active
        )

        self.assertFalse(
            self.category_logs().exists()
        )


    # ==========================================
    # ATOMICITY AND AUDIT LOG PROTECTION
    # ==========================================

    def test_category_creation_rolls_back_when_audit_fails(self):

        with patch(
            "apps.dashboard.category_views.log_category_action",
            side_effect=IntegrityError(
                "Simulated audit failure"
            ),
        ):

            response = self.client.post(
                self.create_url,
                self.get_create_data(),
            )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertFalse(
            Category.objects.filter(
                slug="category-test-transportation",
            ).exists()
        )


    def test_category_edit_rolls_back_when_audit_fails(self):

        original_name = self.category.name

        with patch(
            "apps.dashboard.category_views.log_category_action",
            side_effect=IntegrityError(
                "Simulated audit failure"
            ),
        ):

            response = self.client.post(
                self.edit_url,
                self.get_edit_data(
                    name="اسم لن يتم حفظه",
                ),
            )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.category.refresh_from_db()

        self.assertEqual(
            self.category.name,
            original_name,
        )

        self.assertFalse(
            self.category_logs().exists()
        )


    def test_schema_update_rolls_back_when_audit_fails(self):

        original_schema = self.get_schema()

        with patch(
            "apps.dashboard.category_views.log_category_action",
            side_effect=IntegrityError(
                "Simulated audit failure"
            ),
        ):

            response = self.post_schema(
                original_schema
                + [self.optional_field()],
            )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.category.refresh_from_db()

        self.assertEqual(
            self.category.fields_schema,
            original_schema,
        )

        self.assertFalse(
            self.category_logs().exists()
        )


    def test_category_status_rolls_back_when_audit_fails(self):

        with patch(
            "apps.dashboard.category_views.log_category_action",
            side_effect=IntegrityError(
                "Simulated audit failure"
            ),
        ):

            response = self.client.post(
                self.status_url,
                {"action": "deactivate"},
            )

        self.assertEqual(
            response.status_code,
            302,
        )

        self.category.refresh_from_db()

        self.assertTrue(
            self.category.is_active
        )

        self.assertFalse(
            self.category_logs().exists()
        )
