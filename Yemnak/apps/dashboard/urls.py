from django.urls import path
from . import views


app_name = "dashboard"

urlpatterns = [
    path(
        "",
        views.index,
        name="index",
    ),

    path(
        "users/",
        views.users_list,
        name="users_list",
    ),
]