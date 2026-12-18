from django.db.models import Count, Sum
from django.utils import timezone

from apps.bookings.models import Booking
from apps.events.category_mapping import VENUE_SLUGS
from apps.events.models import Event

INACTIVE_STATUSES = ("rejected", "cancelled")
STATUS_ORDER = ("pending", "confirmed", "completed", "rejected", "cancelled")


def _status_rows(bookings):
    rows = bookings.values("status").annotate(
        count=Count("pk"),
        total=Sum("total_price"),
    )
    found = {row["status"]: row for row in rows}
    result = []
    for value in STATUS_ORDER:
        row = found.get(value)
        result.append(
            {
                "value": value,
                "label": Booking.Status(value).label,
                "count": row["count"] if row else 0,
                "total": (row["total"] or 0) if row else 0,
            }
        )
    return result


def _next_event_status(event):
    if event is None:
        return None

    active = event.bookings.exclude(status__in=INACTIVE_STATUSES)

    if event.venue_choice == "platform":
        venue_booking = active.filter(
            service__category__slug__in=list(VENUE_SLUGS)
        ).first()
        if venue_booking:
            venue_text = venue_booking.get_status_display()
        else:
            venue_text = "ما حجزت قاعة للحين"
    else:
        venue_text = event.get_venue_choice_display()

    return {
        "venue_text": venue_text,
        "selected_count": event.selected_services.count(),
        "pending_count": active.filter(status="pending").count(),
        "confirmed_count": active.filter(status="confirmed").count(),
    }


def get_customer_dashboard(user):
    today = timezone.localdate()
    events = Event.objects.filter(owner=user)
    bookings = Booking.objects.filter(event__owner=user)

    upcoming = events.filter(date__gte=today).order_by("date")
    past = events.filter(date__lt=today).order_by("-date")
    next_event = upcoming.first()

    return {
        "total_count": events.count(),
        "upcoming_count": upcoming.count(),
        "past_count": past.count(),
        "upcoming_events": list(upcoming[:5]),
        "past_events": list(past[:5]),
        "next_event": next_event,
        "next_event_status": _next_event_status(next_event),
        "status_rows": _status_rows(bookings),
        "latest_bookings": list(
            bookings.select_related("event").order_by("-created_at")[:5]
        ),
    }