from django.urls import path
from . import ai_plan_transfer, ai_planner, views

app_name = "main"

urlpatterns = [
    path("", views.index, name="index"),
    path("favicon.ico", views.favicon, name="favicon"),
    path("ai-planner/", ai_planner.planner, name="ai_planner"),
    path("ai-planner/apply/", ai_plan_transfer.accept_plan, name="ai_accept_plan"),
]