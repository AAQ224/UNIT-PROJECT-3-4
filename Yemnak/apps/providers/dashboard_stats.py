from decimal import Decimal

from django.db.models import Avg, Count, F, Q, Sum
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.selectors import get_provider_bookings
from apps.reviews.public_selectors import get_service_rating_summaries
from apps.reviews.models import Review

Status = Booking.Status
VALUE_STATUSES = (Status.CONFIRMED, Status.COMPLETED)


def booking_totals(user):
    data = get_provider_bookings(user).order_by().aggregate(
        pending=Count("id", filter=Q(status=Status.PENDING)),
        confirmed=Count("id", filter=Q(status=Status.CONFIRMED)),
        completed=Count("id", filter=Q(status=Status.COMPLETED)),
        rejected=Count("id", filter=Q(status=Status.REJECTED)),
        cancelled=Count("id", filter=Q(status=Status.CANCELLED)),
        demo_value=Sum("demo_payment__amount"),
        value=Sum("total_price", filter=Q(status__in=VALUE_STATUSES)),
    )
    data["value"] = data["value"] or Decimal("0")
    data["demo_value"] = data["demo_value"] or Decimal("0")
    return data


def recent_pending(user, limit=5):
    return get_provider_bookings(user).filter(status=Status.PENDING)[:limit]


def upcoming_confirmed(user, limit=5):
    return (
        get_provider_bookings(user)
        .filter(status=Status.CONFIRMED, event_date__gte=timezone.localdate())
        .order_by("event_date", "pk")[:limit]
    )


def provider_rating(provider, *, service_ids=None):
    if provider is None:
        return {"average": None, "count": 0}
    reviews = Review.objects.filter(booking__service__provider=provider, is_visible=True)
    if service_ids is not None:
        reviews = reviews.filter(booking__service_id__in=service_ids)
    return reviews.aggregate(average=Avg("rating"), count=Count("pk"))


def recent_activity(user, limit=5):
    return get_provider_bookings(user).order_by("-updated_at", "-pk")[:limit]


def service_performance(user):
    rows = list(
        get_provider_bookings(user)
        .order_by()
        .values("service_id", current_service_name=F("service__name"))
        .annotate(
            total=Count("id"),
            confirmed=Count("id", filter=Q(status__in=VALUE_STATUSES)),
            value=Sum("total_price", filter=Q(status__in=VALUE_STATUSES)),
        )
        .order_by("-total", "current_service_name", "service_id")
    )
    # Only reviews that are visible to the public count towards the rating.
    summaries = get_service_rating_summaries(
        service_ids=[row["service_id"] for row in rows]
    )
    for row in rows:
        row["service_name"] = row.pop("current_service_name")
        summary = summaries[row["service_id"]]
        row["rating_average"] = summary.average
        row["rating_count"] = summary.count
    return rows
