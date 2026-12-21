import uuid

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum, Value, CharField
from django.db.models.functions import Concat
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_GET

from apps.accounts.decorators import admin_required
from apps.events.models import Event
from apps.bookings.models import Booking
from .activity import activity_context

from apps.notifications.models import (
    Notification,
    NotificationBroadcast,
)

from apps.notifications.services import (
    get_unread_count,
    mark_as_read,
    mark_all_as_read,
    is_safe_notification_url,
    create_broadcast,
    get_broadcast_recipients,
    recipients_fingerprint,
    get_eligible_users,
)

from .forms import (
    UserEditForm,
    NotificationBroadcastForm,
)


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
        "recent_users_page": Paginator(User.objects.order_by("-date_joined", "-pk"), 5).get_page(request.GET.get("users_page")),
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

    related_bookings = Booking.objects.filter(
        Q(event__owner_id=account.pk) |
        Q(service__provider__user_id=account.pk)
    )

    context = {
        **activity_context(request, related_bookings),
        "account": account,
        "event_statistics": event_statistics,
        "recent_events": recent_events,
        "events_page": Paginator(events.order_by("-created_at", "-pk"), 10).get_page(request.GET.get("events_page")),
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

        "newest": (
            "-created_at",
            "-pk",
        ),

        "oldest": (
            "created_at",
            "pk",
        ),

        "nearest": (
            "date",
            "pk",
        ),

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

    selected_services = event.selected_services.select_related(
        "service__provider", "service__category",
    ).order_by("pk")
    bookings = event.bookings.select_related(
        "service__provider", "demo_payment",
    ).order_by("-created_at", "-pk")

    context = {
        "event": event,
        "today": today,
        "days_left": days_left,
        "selected_services": selected_services,
        "event_bookings": bookings,
        "event_bookings_page": Paginator(bookings, 10).get_page(request.GET.get("booking_page")),
        "selected_services_page": Paginator(selected_services, 10).get_page(request.GET.get("service_page")),
        "breadcrumb": "تفاصيل المناسبة",
    }

    return render(
        request,
        "dashboard/events/detail.html",
        context,
    )


# ==========================================
# ADMIN NOTIFICATIONS
# ==========================================

@admin_required
def notifications_list(request):

    notifications = Notification.objects.filter(
        recipient=request.user
    )

    # Statistics

    statistics = notifications.aggregate(

        total_notifications=Count("id"),

        unread_notifications=Count(
            "id",
            filter=Q(is_read=False),
        ),

        read_notifications=Count(
            "id",
            filter=Q(is_read=True),
        ),
    )

    search = request.GET.get("q", "").strip()

    status = request.GET.get("status", "")

    notification_type = request.GET.get("type", "")

    # Search

    if search:

        notifications = notifications.filter(
            Q(title__icontains=search)
            | Q(message__icontains=search)
        )

    # Read Status

    if status == "unread":

        notifications = notifications.filter(
            is_read=False
        )

    elif status == "read":

        notifications = notifications.filter(
            is_read=True
        )

    # Notification Type

    if notification_type in Notification.Type.values:

        notifications = notifications.filter(
            notification_type=notification_type
        )

    # Ordering

    notifications = notifications.order_by(
        "-created_at",
        "-pk",
    )

    # Pagination

    paginator = Paginator(
        notifications,
        15,
    )

    page_obj = paginator.get_page(
        request.GET.get("page")
    )

    query_params = request.GET.copy()

    query_params.pop("page", None)

    context = {
        "statistics": statistics,
        "page_obj": page_obj,
        "total_results": paginator.count,
        "notification_types": Notification.Type.choices,
        "search": search,
        "selected_status": status,
        "selected_type": notification_type,
        "query_params": query_params.urlencode(),
        "breadcrumb": "الإشعارات",
    }

    return render(
        request,
        "dashboard/notifications/list.html",
        context,
    )


# ==========================================
# READ ADMIN NOTIFICATION
# ==========================================

@admin_required
@require_POST
def notification_read(request, pk):

    notification = get_object_or_404(
        Notification,
        pk=pk,
        recipient=request.user,
    )

    mark_as_read(notification)

    if is_safe_notification_url(
        notification.target_url
    ):

        return redirect(
            notification.target_url
        )

    return redirect(
        "dashboard:notifications_list"
    )


# ==========================================
# READ ALL ADMIN NOTIFICATIONS
# ==========================================

@admin_required
@require_POST
def notifications_read_all(request):

    updated_count = mark_all_as_read(
        request.user
    )

    if updated_count:

        messages.success(
            request,
            "تم تحديد جميع الإشعارات كمقروءة."
        )

    return redirect(
        "dashboard:notifications_list"
    )


# ==========================================
# SEND NOTIFICATION BROADCAST
# ==========================================

@admin_required
def notification_send(request):

    preview_count = None
    confirmation_token = None
    preview_users = []

    if request.method == "POST":

        form = NotificationBroadcastForm(
            request.POST
        )

        if form.is_valid():

            data = form.cleaned_data

            # Get Eligible Recipients

            recipients = get_broadcast_recipients(
                audience=data["audience"],
                target_users=data["target_users"],
            )

            recipient_ids = list(
                recipients.values_list(
                    "pk",
                    flat=True,
                )
            )

            recipients_count = len(recipient_ids)

            fingerprint = recipients_fingerprint(
                recipient_ids
            )

            # Build Signed Confirmation Payload

            payload = {
                "sender_id": request.user.pk,
                "audience": data["audience"],
                "title": data["title"],
                "message": data["message"],
                "notification_type": data["notification_type"],
                "recipients_count": recipients_count,
                "recipients_fingerprint": fingerprint,
            }

            action = request.POST.get(
                "action",
                "preview",
            )

            # Validate Action

            if action not in ("preview", "send"):

                form.add_error(
                    None,
                    "الإجراء المطلوب غير صالح."
                )

            # Validate Recipients

            elif recipients_count == 0:

                form.add_error(
                    None,
                    "لا يوجد مستلمون مؤهلون."
                )

            # Confirm and Send

            elif action == "send":

                try:

                    confirmed_payload = signing.loads(
                        request.POST.get(
                            "confirmation_token",
                            "",
                        ),
                        salt="notification-broadcast",
                        max_age=600,
                    )

                    confirmation_id = uuid.UUID(
                        confirmed_payload.pop(
                            "confirmation_id"
                        )
                    )

                    # Verify Preview Data

                    if confirmed_payload != payload:

                        form.add_error(
                            None,
                            "تغيرت بيانات الإشعار أو المستلمون. أعد المعاينة.",
                        )

                    else:

                        # Prevent Duplicate Confirmation

                        existing_broadcast = (
                            NotificationBroadcast.objects.filter(
                                confirmation_id=confirmation_id,
                                sender=request.user,
                            ).first()
                        )

                        if existing_broadcast:

                            messages.info(
                                request,
                                "تم إرسال هذا الإشعار مسبقًا."
                            )

                            return redirect(
                                "dashboard:broadcast_detail",
                                pk=existing_broadcast.pk,
                            )

                        # Create Broadcast

                        broadcast = create_broadcast(
                            sender=request.user,
                            confirmation_id=confirmation_id,
                            expected_fingerprint=fingerprint,
                            **data,
                        )

                        messages.success(
                            request,
                            f"تم إرسال الإشعار إلى "
                            f"{broadcast.recipients_count} "
                            f"مستخدم بنجاح.",
                        )

                        return redirect(
                            "dashboard:broadcast_detail",
                            pk=broadcast.pk,
                        )

                except (
                    signing.BadSignature,
                    ValueError,
                    KeyError,
                    TypeError,
                ):

                    form.add_error(
                        None,
                        "التأكيد غير صالح أو انتهت صلاحيته. أعد المعاينة.",
                    )

                except ValidationError as error:

                    form.add_error(
                        None,
                        error,
                    )

            # Preview Broadcast

            else:

                preview_count = recipients_count

                if (
                    data["audience"]
                    == NotificationBroadcast.Audience.INDIVIDUAL
                ):

                    preview_users = list(
                        recipients.filter(
                            pk__in=recipient_ids
                        ).order_by(
                            "username",
                            "pk",
                        )
                    )

                payload["confirmation_id"] = str(
                    uuid.uuid4()
                )

                confirmation_token = signing.dumps(
                    payload,
                    salt="notification-broadcast",
                )

    else:

        form = NotificationBroadcastForm()

    context = {
        "form": form,
        "preview_count": preview_count,
        "preview_users": preview_users,
        "confirmation_token": confirmation_token,
        "breadcrumb": "إرسال إشعار",
    }

    return render(
        request,
        "dashboard/notifications/send.html",
        context,
    )


# ==========================================
# BROADCAST HISTORY
# ==========================================

@admin_required
def broadcasts_list(request):

    broadcasts = (
        NotificationBroadcast.objects.select_related(
            "sender",
            "target_user",
        ).annotate(

            read_count=Count(
                "notifications",
                filter=Q(
                    notifications__is_read=True
                ),
            ),

            unread_count=Count(
                "notifications",
                filter=Q(
                    notifications__is_read=False
                ),
            ),

        )
    )

    search = request.GET.get(
        "q",
        "",
    ).strip()

    audience = request.GET.get(
        "audience",
        "",
    )

    # Search

    if search:

        broadcasts = broadcasts.filter(
            Q(title__icontains=search)
            | Q(message__icontains=search)
        )

    # Audience Filter

    if audience in NotificationBroadcast.Audience.values:

        broadcasts = broadcasts.filter(
            audience=audience
        )

    # Ordering

    broadcasts = broadcasts.order_by(
        "-created_at",
        "-pk",
    )

    # Pagination

    paginator = Paginator(
        broadcasts,
        15,
    )

    page_obj = paginator.get_page(
        request.GET.get("page")
    )

    query_params = request.GET.copy()

    query_params.pop("page", None)

    context = {
        "page_obj": page_obj,
        "total_results": paginator.count,
        "search": search,
        "selected_audience": audience,
        "audience_choices": NotificationBroadcast.Audience.choices,
        "query_params": query_params.urlencode(),
        "breadcrumb": "سجل الإرسال",
    }

    return render(
        request,
        "dashboard/notifications/broadcasts.html",
        context,
    )


# ==========================================
# BROADCAST DETAILS
# ==========================================

@admin_required
def broadcast_detail(request, pk):

    broadcast = get_object_or_404(

        NotificationBroadcast.objects.select_related(
            "sender",
            "target_user",
        ),

        pk=pk,
    )

    notifications = broadcast.notifications.select_related(
        "recipient"
    ).order_by(
        "-created_at",
        "-pk",
    )

    # Read Statistics

    statistics = notifications.aggregate(

        read_count=Count(
            "id",
            filter=Q(is_read=True),
        ),

        unread_count=Count(
            "id",
            filter=Q(is_read=False),
        ),
    )

    # Read Percentage

    read_percentage = (

        round(
            statistics["read_count"]
            / broadcast.recipients_count
            * 100,
            1,
        )

        if broadcast.recipients_count
        else 0
    )

    # Pagination

    paginator = Paginator(
        notifications,
        15,
    )

    page_obj = paginator.get_page(
        request.GET.get("page")
    )

    context = {
        "broadcast": broadcast,
        "statistics": statistics,
        "read_percentage": read_percentage,
        "page_obj": page_obj,
        "query_params": "",
        "breadcrumb": "تفاصيل حملة الإشعارات",
    }

    return render(
        request,
        "dashboard/notifications/broadcast_detail.html",
        context,
    )


# ==========================================
# AJAX USER SEARCH
# ==========================================

@never_cache
@admin_required
@require_GET
def search_notification_users(request):

    # Normalize Search Query

    search = " ".join(
        request.GET.get("q", "").split()
    )[:150]

    role = request.GET.get(
        "role",
        "",
    )

    # Normalize Account ID

    numeric_search = search.lstrip("#")

    is_id_search = (
        numeric_search.isascii()
        and numeric_search.isdigit()
        and len(numeric_search) <= 18
    )

    # Minimum Search Length
    # Allow Single-Digit Account IDs

    if len(search) < 2 and not is_id_search:

        return JsonResponse({
            "results": [],
            "has_more": False,
            "page": 1,
        })

    # Centralized Eligible Users

    users = get_eligible_users()

    # Role Filter

    if role in ("customer", "provider"):

        users = users.filter(
            role=role
        )

    # Exact ID Search

    if search.startswith("#"):

        if not is_id_search:

            return JsonResponse({
                "results": [],
                "has_more": False,
                "page": 1,
            })

        users = users.filter(
            pk=int(numeric_search)
        )

    else:

        # Annotate Full Name

        users = users.annotate(

            full_name=Concat(
                "first_name",
                Value(" "),
                "last_name",
                output_field=CharField(),
            )

        )

        # Search by User Information

        search_filter = (

            Q(username__icontains=search)
            | Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(full_name__icontains=search)
            | Q(email__icontains=search)

        )

        # Search by Account ID

        if is_id_search:

            search_filter |= Q(
                pk=int(numeric_search)
            )

        users = users.filter(
            search_filter
        )

    # Deterministic Ordering

    users = users.order_by(
        "username",
        "pk",
    )

    # Pagination

    paginator = Paginator(
        users,
        10,
    )

    page_obj = paginator.get_page(
        request.GET.get("page", 1)
    )

    # Serialize Search Results

    results = [

        {
            "id": str(user.pk),

            "name": (
                user.get_full_name()
                or user.username
            ),

            "username": user.username,

            "email": user.email,

            "role": user.role,

            "role_label": user.get_role_display(),
        }

        for user in page_obj.object_list

    ]

    # JSON Response

    return JsonResponse({

        "results": results,

        "has_more": page_obj.has_next(),

        "page": page_obj.number,

    })