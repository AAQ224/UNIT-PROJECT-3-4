from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q

from apps.reviews.models import Review


def _navigation(request, page, key, anchor):
    def url(number):
        params = request.GET.copy()
        params[key] = number
        return "?" + params.urlencode() + "#" + anchor

    return {
        "previous": url(page.previous_page_number()) if page.has_previous() else "",
        "next": url(page.next_page_number()) if page.has_next() else "",
    }


def activity_context(request, bookings):
    # The caller supplies a queryset already scoped to the account or provider.
    reviews = Review.objects.filter(booking_id__in=bookings.order_by().values("pk"))
    statistics = reviews.aggregate(
        visible=Count("pk", filter=Q(is_visible=True)),
        hidden=Count("pk", filter=Q(is_visible=False)),
        average=Avg("rating", filter=Q(is_visible=True)),
    )
    booking_page = Paginator(
        bookings.select_related("event__owner", "service__provider").order_by("-created_at", "-pk"),
        10,
    ).get_page(request.GET.get("booking_page"))
    review_page = Paginator(
        reviews.select_related("booking__event__owner", "booking__service__provider").order_by("-created_at", "-pk"),
        10,
    ).get_page(request.GET.get("review_page"))
    return {
        "activity_booking_page": booking_page,
        "activity_review_page": review_page,
        "activity_review_statistics": statistics,
        "activity_booking_nav": _navigation(request, booking_page, "booking_page", "activity-bookings"),
        "activity_review_nav": _navigation(request, review_page, "review_page", "activity-reviews"),
    }
