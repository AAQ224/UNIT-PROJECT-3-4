from django.urls import path

from apps.services import provider_views as service_views

from . import views

app_name = "providers"

urlpatterns = [
    path("dashboard/", views.dashboard, name="dashboard"),
    path("profile/", views.profile, name="profile"),
    path("profile/edit/", views.profile_edit, name="profile_edit"),
    path("services/", service_views.service_list, name="services"),
    path("services/create/", service_views.service_create, name="service_create"),
    path("services/<int:pk>/edit/", service_views.service_edit, name="service_edit"),
    path("bookings/", views.bookings, name="bookings"),
    path("calendar/", views.calendar, name="calendar"),
    path("analytics/", views.analytics, name="analytics"),
    path("<int:pk>/", views.public_profile, name="public_profile"),
]
