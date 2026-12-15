from django.urls import path

from . import views

app_name = "providers"

urlpatterns = [
    path("dashboard/", views.dashboard, name="dashboard"),
    path("bookings/", views.bookings, name="bookings"),
    path("calendar/", views.calendar, name="calendar"),
    path("analytics/", views.analytics, name="analytics"),
]
