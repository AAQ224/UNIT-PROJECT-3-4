from django.urls import path

from . import views

app_name = "events"

urlpatterns = [
    path("", views.event_list, name="event_list"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("create/", views.event_create, name="event_create"),
    path("<int:pk>/", views.event_detail, name="event_detail"),
    path("<int:pk>/edit/", views.event_update, name="event_update"),
    path("<int:pk>/delete/", views.event_delete, name="event_delete"),
    path("start/<slug:occasion_slug>/", views.start_journey, name="start"),
    path(
        "<int:pk>/journey/location/",
        views.journey_location,
        name="journey_location",
    ),
    path(
        "<int:pk>/journey/needs/",
        views.journey_needs,
        name="journey_needs",
    ),
    path(
        "<int:pk>/journey/services/",
        views.journey_services,
        name="journey_services",
    ),
        path(
        "<int:pk>/journey/review/",
        views.journey_review,
        name="journey_review",
    ),
]