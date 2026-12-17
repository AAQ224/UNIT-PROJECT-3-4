from django.urls import path
from . import views, provider_views, category_views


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

]