from django.urls import path

from . import views, email_action_views


app_name = "notifications"

urlpatterns = [
    path("snapshot/", views.notification_snapshot, name="snapshot"),
    path(
        "email-booking/<int:booking_id>/<str:action>/",
        email_action_views.email_booking_action,
        name="email_booking_action",
    ),


    path(
        "",
        views.notification_list,
        name="list",
    ),

    path(
        "<int:pk>/read/",
        views.notification_read,
        name="read",
    ),

    path(
        "read-all/",
        views.notifications_read_all,
        name="read_all",
    ),

]