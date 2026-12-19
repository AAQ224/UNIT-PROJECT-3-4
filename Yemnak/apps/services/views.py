from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render

from apps.bookings.selectors import ACTIVE_STATUSES
from apps.reviews.public_selectors import get_visible_service_reviews
from apps.reviews.services import get_service_rating_summary

from .availability import is_service_available, today_in_riyadh
from .maps import location_context
from .models import Service
from .provider_views import build_detail_rows
from .public_calendar import get_own_day_bookings, parse_booking_date, public_calendar


def service_detail(request, pk):
    # عامة: خدمة منشورة لمزوّد معتمد ونشط فقط، وغيرها 404.
    queryset = (
        Service.objects.public()
        .select_related("provider", "category")
        .prefetch_related("images")
    )
    service = get_object_or_404(queryset, pk=pk)

    selected = parse_booking_date(request.GET.get("date"))
    date_value = selected.isoformat() if selected else ""
    availability = None
    if selected:
        if selected < today_in_riyadh():
            availability = {"error": "اختر تاريخاً قادماً."}
        else:
            availability = {"available": is_service_available(service=service, date=selected)}
    own_bookings = list(get_own_day_bookings(actor=request.user, service=service, day=selected))
    has_own_active = any(booking.status in ACTIVE_STATUSES for booking in own_bookings)

    review_queryset = get_visible_service_reviews(
        service=service
    )

    review_paginator = Paginator(review_queryset, 5)

    review_page = review_paginator.get_page(
        request.GET.get("review_page")
    )

    review_params = request.GET.copy()
    review_params.pop("review_page", None)

    context = {
        "service": service,
        "rating_summary": get_service_rating_summary(service),
        "review_page": review_page,
        "review_querystring": review_params.urlencode(),
        "detail_rows": build_detail_rows(service),
        "availability": availability,
        "calendar": public_calendar(service=service, month=request.GET.get("month"), selected=selected),
        "own_bookings": own_bookings,
        "has_own_active": has_own_active,
        "date_value": date_value,
        "location": location_context(service),
    }
    return render(request, "services/service_detail.html", context)
