from django.urls import path
from . import views

app_name = "events"

urlpatterns = [
    path(
        "start/<slug:occasion_slug>/",
        views.start_journey,
        name="start",
    ),
]