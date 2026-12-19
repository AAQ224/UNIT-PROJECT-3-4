from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.selectors import get_provider_bookings
from apps.reviews.public_selectors import get_service_rating_summaries

Status = Booking.Status
VALUE_STATUSES = (Status.CONFIRMED, Status.COMPLETED)


def booking_totals(user):
    data = get_provider_bookings(user).order_by().aggregate(
        pending=Count("id", filter=Q(status=Status.PENDING)),
        confirmed=Count("id", filter=Q(status=Status.CONFIRMED)),
        completed=Count("id", filter=Q(status=Status.COMPLETED)),
        value=Sum("total_price", filter=Q(status__in=VALUE_STATUSES)),
    )
    data["value"] = data["value"] or Decimal("0")
    return data


def recent_pending(user, limit=5):
    return get_provider_bookings(user).filter(status=Status.PENDING)[:limit]


def upcoming_confirmed(user, limit=5):
    return (
        get_provider_bookings(user)
        .filter(status=Status.CONFIRMED, event_date__gte=timezone.localdate())
        .order_by("event_date", "pk")[:limit]
    )


def service_performance(user):
    rows = list(
        get_provider_bookings(user)
        .order_by()
        .values("service_id", "service_name")
        .annotate(
            total=Count("id"),
            confirmed=Count("id", filter=Q(status__in=VALUE_STATUSES)),
            value=Sum("total_price", filter=Q(status__in=VALUE_STATUSES)),
        )
        .order_by("-total", "service_name")
    )
    # Only reviews that are visible to the public count towards the rating.
    summaries = get_service_rating_summaries(
        service_ids=[row["service_id"] for row in rows]
    )
    for row in rows:
        summary = summaries[row["service_id"]]
        row["rating_average"] = summary.average
        row["rating_count"] = summary.count
    return rows
