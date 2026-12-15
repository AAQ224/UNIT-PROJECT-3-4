from django.contrib import messages
from django.shortcuts import redirect, render

from apps.accounts.decorators import provider_required


@provider_required
def dashboard(request):
    stats = [
        {"label": "الخدمات النشطة", "icon": "bi-briefcase", "value": None},
        {"label": "طلبات جديدة", "icon": "bi-inbox", "value": None},
        {"label": "حجوزات مؤكدة", "icon": "bi-check2-circle", "value": None},
        {"label": "حجوزات مكتملة", "icon": "bi-trophy", "value": None},
        {"label": "القيمة التقديرية للحجوزات", "icon": "bi-cash-stack", "value": None},
        {"label": "تقييم العملاء", "icon": "bi-star", "value": None},
    ]

    return render(request, "providers/dashboard.html", {"stats": stats})


@provider_required
def profile(request):
    return render(request, "providers/profile.html")


@provider_required
def bookings(request):
    return render(request, "providers/bookings.html")


@provider_required
def calendar(request):
    return render(request, "providers/calendar.html")


@provider_required
def analytics(request):
    return render(request, "providers/analytics.html")