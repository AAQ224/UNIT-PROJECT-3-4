from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.decorators import admin_required

from .forms import UserEditForm


User = get_user_model()


# ==========================================
# ADMIN DASHBOARD
# ==========================================

@admin_required
def index(request):

    today = timezone.localdate()

    statistics = User.objects.aggregate(

        total_users=Count("id"),

        total_customers=Count(
            "id",
            filter=Q(
                role="customer",
                is_staff=False,
                is_superuser=False,
            ),
        ),

        total_providers=Count(
            "id",
            filter=Q(
                role="provider",
                is_staff=False,
                is_superuser=False,
            ),
        ),

        total_admins=Count(
            "id",
            filter=Q(
                is_superuser=True,
                is_active=True,
            ),
        ),

        active_users=Count(
            "id",
            filter=Q(is_active=True),
        ),

        inactive_users=Count(
            "id",
            filter=Q(is_active=False),
        ),

        today_users=Count(
            "id",
            filter=Q(date_joined__date=today),
        ),
    )

    recent_users = User.objects.order_by(
        "-date_joined",
        "-pk",
    )[:5]

    context = {
        "statistics": statistics,
        "recent_users": recent_users,
        "breadcrumb": "نظرة عامة",
    }

    return render(
        request,
        "dashboard/index.html",
        context,
    )


# ==========================================
# USERS LIST
# ==========================================

@admin_required
def users_list(request):

    users = User.objects.all()

    search = request.GET.get("q", "").strip()
    role = request.GET.get("role", "")
    status = request.GET.get("status", "")
    sort = request.GET.get("sort", "newest")

    # Search

    if search:
        users = users.filter(
            Q(username__icontains=search)
            | Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(email__icontains=search)
        )

    # Role filter

    if role == "admin":

        users = users.filter(
            is_superuser=True
        )

    elif role == "staff":

        users = users.filter(
            is_staff=True,
            is_superuser=False,
        )

    elif role in ("customer", "provider"):

        users = users.filter(
            role=role,
            is_staff=False,
            is_superuser=False,
        )

    # Status filter

    if status == "active":

        users = users.filter(
            is_active=True
        )

    elif status == "inactive":

        users = users.filter(
            is_active=False
        )

    # Sorting

    sorting_options = {
        "newest": ("-date_joined", "-pk"),
        "oldest": ("date_joined", "pk"),
        "name": ("username", "pk"),
    }

    users = users.order_by(
        *sorting_options.get(
            sort,
            sorting_options["newest"],
        )
    )

    # Pagination

    paginator = Paginator(users, 15)

    page_obj = paginator.get_page(
        request.GET.get("page")
    )

    query_params = request.GET.copy()
    query_params.pop("page", None)

    context = {
        "page_obj": page_obj,
        "total_results": paginator.count,
        "search": search,
        "selected_role": role,
        "selected_status": status,
        "selected_sort": sort,
        "query_params": query_params.urlencode(),
        "breadcrumb": "المستخدمون",
    }

    return render(
        request,
        "dashboard/users/list.html",
        context,
    )


# ==========================================
# USER DETAILS
# ==========================================

@admin_required
def user_detail(request, user_id):

    account = get_object_or_404(
        User,
        pk=user_id,
    )

    context = {
        "account": account,
        "breadcrumb": "تفاصيل المستخدم",
    }

    return render(
        request,
        "dashboard/users/detail.html",
        context,
    )


# ==========================================
# EDIT USER
# ==========================================

@admin_required
def user_edit(request, user_id):

    account = get_object_or_404(
        User,
        pk=user_id,
    )

    # Protect administrative accounts

    if account.is_superuser or account.is_staff:
        raise PermissionDenied

    if request.method == "POST":

        form = UserEditForm(
            request.POST,
            instance=account,
        )

        if form.is_valid():

            form.save()

            messages.success(
                request,
                "تم تحديث بيانات المستخدم بنجاح."
            )

            return redirect(
                "dashboard:user_detail",
                user_id=account.pk,
            )

    else:

        form = UserEditForm(
            instance=account,
        )

    context = {
        "account": account,
        "form": form,
        "breadcrumb": "تعديل المستخدم",
    }

    return render(
        request,
        "dashboard/users/edit.html",
        context,
    )


# ==========================================
# ACTIVATE / DEACTIVATE USER
# ==========================================

@admin_required
@require_POST
def user_toggle_active(request, user_id):

    account = get_object_or_404(
        User,
        pk=user_id,
    )

    # Protect administrative accounts

    if (
        account.pk == request.user.pk
        or account.is_superuser
        or account.is_staff
    ):
        raise PermissionDenied

    action = request.POST.get("action")

    if action not in ("activate", "deactivate"):

        messages.error(
            request,
            "الإجراء المطلوب غير صالح."
        )

        return redirect(
            "dashboard:user_detail",
            user_id=account.pk,
        )

    account.is_active = action == "activate"

    account.save(
        update_fields=["is_active"]
    )

    if account.is_active:

        messages.success(
            request,
            "تم تفعيل حساب المستخدم بنجاح."
        )

    else:

        messages.success(
            request,
            "تم تعطيل حساب المستخدم بنجاح."
        )

    return redirect(
        "dashboard:user_detail",
        user_id=account.pk,
    )