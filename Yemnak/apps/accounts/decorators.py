from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def customer_required(view_func):

    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):

        if not request.user.is_customer:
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