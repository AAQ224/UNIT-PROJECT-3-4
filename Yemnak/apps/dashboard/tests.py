from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.events.models import Event


User = get_user_model()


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

        self.assertEqual(response.context["total_results"], 25)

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
            enforce_csrf_checks=True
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