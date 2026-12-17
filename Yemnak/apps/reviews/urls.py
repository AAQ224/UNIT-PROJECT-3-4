from django.urls import path

from . import views

app_name = "reviews"

urlpatterns = [
    path(
        "create/<int:booking_pk>/",
        views.review_create,
        name="create",
    ),
    path(
        "<int:pk>/update/",
        views.review_update,
        name="update",
    ),
]