from django.conf import settings as django_settings
from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST, require_safe

from apps.accounts.decorators import admin_required
from apps.main.gemini_client import configured
from apps.notifications import email_delivery
from apps.services.models import Service


@admin_required
@require_safe
def platform_settings(request):
    # Display only non-secret runtime settings. No settings or environment writes.
    public_cities = list(
        Service.objects.public().exclude(city="").order_by("city")
        .values_list("city", flat=True).distinct()
    )
    security = [
        ("وضع التصحيح (DEBUG)", bool(django_settings.DEBUG), "مفعّل", "متوقف"),
        ("كوكي الجلسة HttpOnly", bool(django_settings.SESSION_COOKIE_HTTPONLY), "مفعّل", "متوقف"),
        ("كوكي الجلسة عبر HTTPS فقط", bool(django_settings.SESSION_COOKIE_SECURE), "مفعّل", "متوقف"),
        ("كوكي CSRF عبر HTTPS فقط", bool(django_settings.CSRF_COOKIE_SECURE), "مفعّل", "متوقف"),
        ("التحويل الإجباري إلى HTTPS", bool(django_settings.SECURE_SSL_REDIRECT), "مفعّل", "متوقف"),
    ]
    return render(request, "dashboard/settings/index.html", {
        "breadcrumb": "إعدادات المنصة",
        "language": django_settings.LANGUAGE_CODE,
        "gemini_configured": configured(),
        "email_status": email_delivery.status(),
        "timezone_name": django_settings.TIME_ZONE,
        "public_cities": public_cities,
        "security": security,
    })


@admin_required
@require_POST
def email_test(request):
    try:
        email_delivery.send_test_email(request.POST.get("recipient", "").strip() or None)
    except email_delivery.EmailDeliveryError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "أُرسلت رسالة الاختبار إلى البريد المحدد.")
    return redirect("dashboard:settings")
