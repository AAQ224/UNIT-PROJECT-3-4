from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import (
    render,
    redirect,
    get_object_or_404,
)
from django.views.decorators.http import require_POST

from .models import Notification

from .services import (
    get_unread_count,
    mark_as_read,
    mark_all_as_read,
    is_safe_notification_url,
)


# ==========================================
# NOTIFICATIONS LIST
# ==========================================

@login_required
def notification_list(request):

    notifications = Notification.objects.filter(
        recipient=request.user
    )

    selected_status = request.GET.get(
        "status",
        "",
    )

    if selected_status == "unread":

        notifications = notifications.filter(
            is_read=False
        )

    elif selected_status == "read":

        notifications = notifications.filter(
            is_read=True
        )

    paginator = Paginator(
        notifications,
        15,
    )

    page_obj = paginator.get_page(
        request.GET.get("page")
    )

    context = {
        "page_obj": page_obj,
        "unread_count": get_unread_count(request.user),
        "selected_status": selected_status,
    }

    return render(
        request,
        "notifications/list.html",
        context,
    )


# ==========================================
# MARK SINGLE NOTIFICATION AS READ
# ==========================================

@login_required
@require_POST
def notification_read(request, pk):

    notification = get_object_or_404(
        Notification,
        pk=pk,
        recipient=request.user,
    )

    mark_as_read(notification)

    if is_safe_notification_url(notification.target_url):

        return redirect(notification.target_url)

    return redirect(
        "notifications:list"
    )


# ==========================================
# MARK ALL NOTIFICATIONS AS READ
# ==========================================

@login_required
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
        "notifications:list"
    )