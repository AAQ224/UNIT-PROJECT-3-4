from django.urls import path

from . import views


app_name = "dashboard"

urlpatterns = [
    path("", views.index, name="index"),

    # Users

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

    # Events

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
]