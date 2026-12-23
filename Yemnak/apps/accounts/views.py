from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect
from django.urls import reverse, NoReverseMatch
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import RegisterForm, LoginForm


def register_view(request):

    if request.user.is_authenticated:
        return redirect("accounts:redirect")

    if request.method == "POST":

        form = RegisterForm(request.POST)

        if form.is_valid():

            user = form.save()

            login(request, user)

            messages.success(
                request,
                "تم إنشاء حسابك بنجاح، أهلًا بك في يمناك!"
            )

            return redirect("accounts:redirect")

    else:

        role = request.GET.get("role", "customer")

        if role not in ("customer", "provider"):
            role = "customer"

        form = RegisterForm(initial={"role": role})

    return render(
        request,
        "accounts/register.html",
        {"form": form},
    )


def login_view(request):

    if request.user.is_authenticated:
        return redirect("accounts:redirect")

    next_url = request.POST.get(
        "next",
        request.GET.get("next", "")
    )

    if request.method == "POST":

        form = LoginForm(
            request,
            data=request.POST,
        )

        if form.is_valid():

            user = form.get_user()

            login(request, user)

            messages.success(
                request,
                "أهلًا بعودتك إلى يمناك!"
            )

            if next_url and url_has_allowed_host_and_scheme(
                url=next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)

            return redirect("accounts:redirect")

    else:
        form = LoginForm(request)

    return render(
        request,
        "accounts/login.html",
        {
            "form": form,
            "next": next_url,
        },
    )


@login_required
@require_POST
def logout_view(request):

    logout(request)

    messages.success(
        request,
        "تم تسجيل خروجك بنجاح."
    )

    return redirect("main:index")


@login_required
def dashboard_redirect(request):

    user = request.user

    if user.is_platform_admin:
        route_name = "dashboard:index"

    elif user.is_provider:
        route_name = "providers:dashboard"

    elif user.is_customer:
        route_name = "events:dashboard"

    else:
        return redirect("main:index")

    try:
        target_url = reverse(route_name)

    except NoReverseMatch:

        if user.is_platform_admin:
            return redirect("admin:index")

        messages.info(
            request,
            "لوحة التحكم قيد التجهيز حاليًا."
        )

        return redirect("main:index")

    return redirect(target_url)

@login_required
@require_POST
def switch_account(request):
    logout(request)
    return redirect("accounts:login")
