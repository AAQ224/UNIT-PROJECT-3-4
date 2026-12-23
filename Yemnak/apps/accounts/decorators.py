from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render


def customer_required(view_func):

    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):

        if not request.user.is_customer:
            if request.method in ("GET", "HEAD") and (
                request.user.is_staff or request.user.is_superuser
            ):
                return render(request, "accounts/customer_required.html", status=403)
            raise PermissionDenied

        return view_func(request, *args, **kwargs)

    return wrapper


def provider_required(view_func):

    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):

        if not request.user.is_provider:
            raise PermissionDenied

        return view_func(request, *args, **kwargs)

    return wrapper


def admin_required(view_func):

    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):

        if not request.user.is_platform_admin:
            raise PermissionDenied

        return view_func(request, *args, **kwargs)

    return wrapper