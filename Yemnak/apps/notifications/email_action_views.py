from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from apps.bookings.exceptions import BookingError
from . import email_actions


@sensitive_post_parameters("token")
@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def email_booking_action(request, booking_id, action):
    if not email_actions.enabled() or action not in email_actions.ACTIONS:
        raise Http404
    label = email_actions.ACTIONS[action]
    context = {"booking_id": booking_id, "action": action, "label": label,
               "show_form": request.method == "GET"}
    status = 200
    if request.method == "POST":
        reason = request.POST.get("reason", "").strip()
        if action == "reject" and not 1 <= len(reason) <= 500:
            context["message"] = "سبب الرفض مطلوب ويجب ألا يتجاوز 500 حرف. افتح الرابط مرة أخرى."
            status = 400
        else:
            try:
                email_actions.apply_action(
                    token=request.POST.get("token", ""), action=action,
                    booking_id=booking_id, request_user=request.user, reason=reason,
                )
            except (email_actions.EmailActionError, PermissionDenied, Http404):
                context["message"] = (
                    "الرابط غير صالح أو انتهت صلاحيته أو سبق معالجة الطلب. "
                    "إذا كنت مسجلًا بحساب آخر، افتح الرابط من نافذة خاصة."
                )
                status = 403
            except (ValidationError, BookingError):
                context["message"] = (
                    "تعذر تنفيذ الإجراء. قد تكون الخدمة غير متاحة أو تغيرت حالة الحجز. "
                    "راجع الطلب من لوحة المزود."
                )
                status = 409
            else:
                context["success"] = True
                context["message"] = (
                    "تم قبول الحجز بنجاح." if action == "confirm" else "تم رفض الحجز بنجاح."
                )
    response = render(request, "notifications/email/booking_action.html", context, status=status)
    response["Referrer-Policy"] = "no-referrer"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; script-src 'self'; "
        "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    )
    return response
