from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.template.loader import render_to_string
from django.views.decorators.cache import never_cache
from django.middleware.csrf import get_token
from django.views.decorators.http import require_GET
from django.shortcuts import (
    render,
    redirect,
    get_object_or_404,
)
from django.views.decorators.http import require_POST

from .context_processors import notification_context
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

# ==========================================
# LIVE NOTIFICATION BELL (READ ONLY)
# ==========================================

@never_cache
@require_GET
def notification_snapshot(request):
    """Return only this authenticated account's current bell and count."""
    if not request.user.is_authenticated or not request.user.is_active:
        return JsonResponse({"detail": "Authentication required."}, status=401)

    variant = request.GET.get("variant", "public")
    if variant not in {"public", "admin"}:
        return JsonResponse({"detail": "Invalid notification variant."}, status=400)

    if variant == "admin" and not request.user.is_platform_admin:
        return JsonResponse({"detail": "Forbidden."}, status=403)

    context = notification_context(request)
    recent = list(context["recent_notifications"])
    context["recent_notifications"] = recent

    # Stable data signature: CSRF masking and relative times must not trigger
    # replacement of focused controls on every poll.
    from hashlib import sha256
    from django.core.serializers.json import DjangoJSONEncoder
    import json

    count = context["unread_notifications_count"]
    signature = sha256(json.dumps(
        [request.user.pk, variant, count, [
            [n.pk, n.title, n.message, n.notification_type, n.is_read,
             n.created_at, n.target_url] for n in recent
        ]], cls=DjangoJSONEncoder, ensure_ascii=False
    ).encode("utf-8")).hexdigest()

    payload = {"unread_count": count, "signature": signature, "variant": variant}
    if request.GET.get("signature") != signature:
        template = (
            "dashboard/components/notification_bell.html"
            if variant == "admin"
            else "notifications/components/notification_bell.html"
        )
        # Render existing forms with a valid CSRF token, never client-built HTML.
        get_token(request)
        payload["html"] = render_to_string(template, context, request=request)

    return JsonResponse(payload)
