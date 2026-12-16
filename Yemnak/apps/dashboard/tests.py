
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
