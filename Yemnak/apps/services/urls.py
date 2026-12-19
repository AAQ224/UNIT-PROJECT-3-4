from django.urls import path
from apps.main.public_views import service_list

from . import views
from .direct_booking import direct_booking

app_name = "services"

urlpatterns = [
    path("", service_list, name="list"),
    path("<int:pk>/", views.service_detail, name="detail"),
    path("<int:pk>/book/", direct_booking, name="book"),
]
