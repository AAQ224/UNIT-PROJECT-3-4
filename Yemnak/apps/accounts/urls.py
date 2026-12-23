from django.urls import path

from . import views, password_reset


app_name = "accounts"

urlpatterns = [
    path("switch-account/", views.switch_account, name="switch_account"),
    path("password-reset/", password_reset.PasswordResetView.as_view(), name="password_reset"),
    path("password-reset/done/", password_reset.PasswordResetDoneView.as_view(), name="password_reset_done"),
    path("reset/<uidb64>/<token>/", password_reset.PasswordResetConfirmView.as_view(), name="password_reset_confirm"),
    path("reset/complete/", password_reset.PasswordResetCompleteView.as_view(), name="password_reset_complete"),

    path(
        "register/",
        views.register_view,
        name="register",
    ),

    path(
        "login/",
        views.login_view,
        name="login",
    ),

    path(
        "logout/",
        views.logout_view,
        name="logout",
    ),

    path(
        "redirect/",
        views.dashboard_redirect,
        name="redirect",
    ),

]