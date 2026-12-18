from django.urls import path

from apps.services import provider_views as service_views

from . import calendar_views, verification_views, views

app_name = "providers"

urlpatterns = [
    path("dashboard/", views.dashboard, name="dashboard"),
    path("profile/", views.profile, name="profile"),
    path("profile/edit/", views.profile_edit, name="profile_edit"),
    path("profile/submit/", verification_views.profile_submit, name="profile_submit"),
    path("services/", service_views.service_list, name="services"),
    path("services/create/", service_views.service_create, name="service_create"),
    path("services/<int:pk>/edit/", service_views.service_edit, name="service_edit"),
    path("services/<int:pk>/preview/", service_views.service_preview, name="service_preview"),
    path("services/<int:pk>/archive/", service_views.service_archive, name="service_archive"),
    path("services/<int:pk>/restore/", service_views.service_restore, name="service_restore"),
    path("services/<int:pk>/delete/", service_views.service_delete, name="service_delete"),
    path(
        "services/<int:pk>/images/<int:image_pk>/delete/",
        service_views.service_image_delete,
        name="service_image_delete",
    ),
    path(
        "services/<int:pk>/images/<int:image_pk>/cover/",
        service_views.service_image_cover,
        name="service_image_cover",
    ),
    path("bookings/", views.bookings, name="bookings"),
    path("calendar/", calendar_views.calendar, name="calendar"),
    path("analytics/", views.analytics, name="analytics"),
    path("<int:pk>/", views.public_profile, name="public_profile"),
]
