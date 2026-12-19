
from django.urls import path

from . import (
    views,
    provider_views,
    provider_approval_views,
    provider_review_views,
    provider_decision_views,
    category_views,
    service_views,
    service_moderation_views,
    review_views,
    booking_views,
    report_views,
    settings_views,
    placeholder_views,
)


app_name = "dashboard"


urlpatterns = [

    # ==========================================
    # DASHBOARD
    # ==========================================

    path(
        "",
        views.index,
        name="index",
    ),

    # ==========================================
    # USERS
    # ==========================================

    path(
        "users/",
        views.users_list,
        name="users_list",
    ),

    path(
        "users/<int:user_id>/",
        views.user_detail,
        name="user_detail",
    ),

    path(
        "users/<int:user_id>/edit/",
        views.user_edit,
        name="user_edit",
    ),

    path(
        "users/<int:user_id>/toggle-active/",
        views.user_toggle_active,
        name="user_toggle_active",
    ),

    # ==========================================
    # PROVIDERS
    # ==========================================

    path(
        "providers/",
        provider_views.providers_list,
        name="providers_list",
    ),

    path(
        "providers/<int:pk>/",
        provider_views.provider_detail,
        name="provider_detail",
    ),

    # ==========================================
    # PROVIDER APPROVALS - A04
    # ==========================================

    path(
        "providers/approvals/",
        provider_approval_views.provider_approvals,
        name="provider_approvals",
    ),

    path(
        "providers/approvals/<int:pk>/",
        provider_review_views.provider_approval_detail,
        name="provider_approval_detail",
    ),

    # ==========================================
    # PROVIDER ADMIN DECISIONS
    # ==========================================

    path(
        "providers/<int:pk>/approve/",
        provider_decision_views.provider_approve,
        name="provider_approve",
    ),

    path(
        "providers/<int:pk>/reject/",
        provider_decision_views.provider_reject,
        name="provider_reject",
    ),

    path(
        "providers/<int:pk>/suspend/",
        provider_decision_views.provider_suspend,
        name="provider_suspend",
    ),

    path(
        "providers/<int:pk>/reactivate/",
        provider_decision_views.provider_reactivate,
        name="provider_reactivate",
    ),

    path(
        "providers/<int:pk>/reverify/",
        provider_decision_views.provider_reverify,
        name="provider_reverify",
    ),

    # ==========================================
    # CATEGORY MANAGEMENT
    # ==========================================

    path(
        "categories/",
        category_views.categories_list,
        name="categories_list",
    ),

    path(
        "categories/create/",
        category_views.category_create,
        name="category_create",
    ),

    path(
        "categories/<int:pk>/",
        category_views.category_detail,
        name="category_detail",
    ),

    path(
        "categories/<int:pk>/edit/",
        category_views.category_edit,
        name="category_edit",
    ),

    path(
        "categories/<int:pk>/schema/",
        category_views.category_schema_edit,
        name="category_schema_edit",
    ),

    path(
        "categories/<int:pk>/status/",
        category_views.category_status_update,
        name="category_status_update",
    ),

    # ==========================================
    # SERVICE MANAGEMENT
    # ==========================================

    path(
        "services/",
        service_views.services_list,
        name="services_list",
    ),

    path(
        "services/<int:pk>/",
        service_views.service_detail,
        name="service_detail",
    ),

    # ==========================================
    # SERVICE ADMIN MODERATION - A06.7
    # ==========================================

    path(
        "services/<int:pk>/suspend/",
        service_moderation_views.service_suspend,
        name="service_suspend",
    ),

    path(
        "services/<int:pk>/reactivate/",
        service_moderation_views.service_reactivate,
        name="service_reactivate",
    ),

    # ==========================================
    # EVENTS
    # ==========================================

    path(
        "events/",
        views.events_list,
        name="events_list",
    ),

    path(
        "events/<int:event_id>/",
        views.event_detail,
        name="event_detail",
    ),

    # ==========================================
    # BOOKINGS - A07
    # ==========================================

    path(
        "bookings/",
        booking_views.bookings_list,
        name="bookings_list",
    ),

    path(
        "bookings/<int:pk>/",
        booking_views.booking_detail,
        name="booking_detail",
    ),

    # ==========================================
    # REVIEWS - A08
    # ==========================================

    path(
        "reviews/",
        review_views.reviews_list,
        name="reviews_list",
    ),

    path(
        "reviews/<int:pk>/",
        review_views.review_detail,
        name="review_detail",
    ),

    # ==========================================
    # NOTIFICATIONS
    # ==========================================

    path(
        "notifications/",
        views.notifications_list,
        name="notifications_list",
    ),

    path(
        "notifications/<int:pk>/read/",
        views.notification_read,
        name="notification_read",
    ),

    path(
        "notifications/read-all/",
        views.notifications_read_all,
        name="notifications_read_all",
    ),

    path(
        "notifications/send/",
        views.notification_send,
        name="notification_send",
    ),

    # ==========================================
    # NOTIFICATION BROADCASTS
    # ==========================================

    path(
        "notifications/broadcasts/",
        views.broadcasts_list,
        name="broadcasts_list",
    ),

    path(
        "notifications/broadcasts/<int:pk>/",
        views.broadcast_detail,
        name="broadcast_detail",
    ),

    # ==========================================
    # AJAX USER SEARCH
    # ==========================================

    path(
        "notifications/users/search/",
        views.search_notification_users,
        name="search_notification_users",
    ),

    # ==========================================
    # REPORTS - A09
    # ==========================================

    path(
        "reports/",
        report_views.reports,
        name="reports",
    ),

    path(
        "reports/export/",
        report_views.reports_export,
        name="reports_export",
    ),

    # ==========================================
    # SETTINGS - A10 - A13
    # ==========================================

    path(
        "settings/",
        settings_views.platform_settings,
        name="settings",
    ),
    path(
        "settings/email-test/",
        settings_views.email_test,
        name="email_test",
    ),

]
