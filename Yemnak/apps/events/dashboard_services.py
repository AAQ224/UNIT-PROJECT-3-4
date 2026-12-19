
from decimal import Decimal

from django.db.models import Count, Sum
from django.utils import timezone

from apps.bookings.models import Booking
from apps.events.category_mapping import VENUE_SLUGS
from apps.events.models import Event


Status = Booking.Status

ZERO_AMOUNT = Decimal("0.00")

INACTIVE_STATUSES = (
    Status.REJECTED,
    Status.CANCELLED,
)

STATUS_ORDER = (
    Status.PENDING,
    Status.CONFIRMED,
    Status.COMPLETED,
    Status.REJECTED,
    Status.CANCELLED,
)


# ==========================================
# BOOKING STATUS STATISTICS
# ==========================================

def _status_rows(bookings):

    rows = (
        bookings.order_by()
        .values("status")
        .annotate(
            count=Count("pk"),
            total=Sum("total_price"),
        )
    )

    found = {
        row["status"]: row
        for row in rows
    }

    result = []

    for status in STATUS_ORDER:

        row = found.get(status)

        result.append({
            "value": status.value,
            "label": status.label,
            "count": row["count"] if row else 0,
            "total": (
                row["total"] or ZERO_AMOUNT
                if row
                else ZERO_AMOUNT
            ),
        })

    return result


# ==========================================
# NEXT EVENT STATUS
# ==========================================

def _next_event_status(event):

    if event is None:
        return None

    active = event.bookings.exclude(
        status__in=INACTIVE_STATUSES
    )

    if event.venue_choice == "platform":

        venue_booking = (
            active.filter(
                service__category__slug__in=VENUE_SLUGS
            )
            .order_by("-created_at", "-pk")
            .first()
        )

        if venue_booking:

            venue_text = venue_booking.get_status_display()

        else:

            venue_text = "ما حجزت قاعة للحين"

    else:

        venue_text = event.get_venue_choice_display()

    return {
        "venue_text": venue_text,

        "selected_count": (
            event.selected_services.count()
        ),

        "pending_count": (
            active.filter(
                status=Status.PENDING
            ).count()
        ),

        "confirmed_count": (
            active.filter(
                status=Status.CONFIRMED
            ).count()
        ),
    }


# ==========================================
# CUSTOMER DASHBOARD
# ==========================================

def get_customer_dashboard(user):

    today = timezone.localdate()

    events = Event.objects.filter(
        owner=user
    )

    bookings = Booking.objects.filter(
        event__owner=user
    )

    upcoming = (
        events.filter(date__gte=today)
        .order_by("date", "pk")
    )

    past = (
        events.filter(date__lt=today)
        .order_by("-date", "-pk")
    )

    next_event = upcoming.first()

    latest_bookings = list(
        bookings.select_related("event")
        .order_by("-created_at", "-pk")[:5]
    )

    return {
        "total_count": events.count(),
        "upcoming_count": upcoming.count(),
        "past_count": past.count(),
        "upcoming_events": list(upcoming[:5]),
        "past_events": list(past[:5]),
        "next_event": next_event,
        "next_event_status": _next_event_status(next_event),
        "status_rows": _status_rows(bookings),
        "latest_bookings": latest_bookings,
    }
