from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.decorators import admin_required
from apps.events.models import Event

from .forms import UserEditForm


User = get_user_model()


# ==========================================
# ADMIN DASHBOARD
# ==========================================

@admin_required
def index(request):

    today = timezone.localdate()

    # User Statistics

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

    # Recent Users

    recent_users = User.objects.order_by(
        "-date_joined",
        "-pk",
    )[:5]

    # Event Statistics

    event_statistics = Event.objects.aggregate(

        total_events=Count("id"),

        upcoming_events=Count(
            "id",
            filter=Q(date__gte=today),
        ),

        past_events=Count(
            "id",
            filter=Q(date__lt=today),
        ),

        total_budget=Sum("budget"),
    )

    # Recent Events

    recent_events = Event.objects.select_related(
        "owner"
    ).order_by(
        "-created_at",
        "-pk",
    )[:5]

    context = {
        "statistics": statistics,
        "recent_users": recent_users,
        "event_statistics": event_statistics,
        "recent_events": recent_events,
        "today": today,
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

    # Role Filter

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

    # Status Filter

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

    today = timezone.localdate()

    # User Events

    events = Event.objects.filter(
        owner=account
    )

    # User Event Statistics

    event_statistics = events.aggregate(

        total_events=Count("id"),

        upcoming_events=Count(
            "id",
            filter=Q(date__gte=today),
        ),

        total_budget=Sum("budget"),
    )

    # Recent User Events

    recent_events = events.order_by(
        "-created_at",
        "-pk",
    )[:5]

    context = {
        "account": account,
        "event_statistics": event_statistics,
        "recent_events": recent_events,
        "today": today,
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

    # Protect Administrative Accounts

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

    # Protect Administrative Accounts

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


# ==========================================
# EVENTS LIST
# ==========================================

@admin_required
def events_list(request):

    today = timezone.localdate()

    # General Event Statistics

    statistics = Event.objects.aggregate(

        total_events=Count("id"),

        upcoming_events=Count(
            "id",
            filter=Q(date__gte=today),
        ),

        past_events=Count(
            "id",
            filter=Q(date__lt=today),
        ),

        total_budget=Sum("budget"),

        total_guests=Sum("guests_count"),
    )

    # Events QuerySet

    events = Event.objects.select_related(
        "owner"
    )

    # Request Parameters

    search = request.GET.get("q", "").strip()
    event_type = request.GET.get("type", "")
    status = request.GET.get("status", "")
    sort = request.GET.get("sort", "newest")

    # Search

    if search:

        events = events.filter(
            Q(title__icontains=search)
            | Q(owner__username__icontains=search)
            | Q(owner__first_name__icontains=search)
            | Q(owner__last_name__icontains=search)
            | Q(location__icontains=search)
        )

    # Event Type Filter

    if event_type in dict(Event.EVENT_TYPES):

        events = events.filter(
            event_type=event_type
        )

    # Date Filter

    if status == "upcoming":

        events = events.filter(
            date__gte=today
        )

    elif status == "past":

        events = events.filter(
            date__lt=today
        )

    # Sorting

    sorting_options = {
        "newest": ("-created_at", "-pk"),
        "oldest": ("created_at", "pk"),
        "nearest": ("date", "pk"),
        "budget_high": (
            "-budget",
            "-pk",
        ),
        "guests_high": (
            "-guests_count",
            "-pk",
        ),
    }

    events = events.order_by(
        *sorting_options.get(
            sort,
            sorting_options["newest"],
        )
    )

    # Pagination

    paginator = Paginator(events, 15)

    page_obj = paginator.get_page(
        request.GET.get("page")
    )

    query_params = request.GET.copy()
    query_params.pop("page", None)

    context = {
        "statistics": statistics,
        "page_obj": page_obj,
        "total_results": paginator.count,
        "event_types": Event.EVENT_TYPES,
        "search": search,
        "selected_type": event_type,
        "selected_status": status,
        "selected_sort": sort,
        "query_params": query_params.urlencode(),
        "today": today,
        "breadcrumb": "المناسبات",
    }

    return render(
        request,
        "dashboard/events/list.html",
        context,
    )


# ==========================================
# EVENT DETAILS
# ==========================================

@admin_required
def event_detail(request, event_id):

    event = get_object_or_404(
        Event.objects.select_related("owner"),
        pk=event_id,
    )

    today = timezone.localdate()

    days_left = (event.date - today).days

    context = {
        "event": event,
        "today": today,
        "days_left": days_left,
        "breadcrumb": "تفاصيل المناسبة",
    }

    return render(
        request,
        "dashboard/events/detail.html",
        context,
    )