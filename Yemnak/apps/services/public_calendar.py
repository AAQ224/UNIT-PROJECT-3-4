"""Calendar projection for customers: no customer names or pending counts."""
from datetime import date

from apps.bookings.models import Booking
from apps.providers.calendar_grid import (
    MIN_YEAR, MAX_YEAR, build_month, month_label, month_value, parse_month, shift_month,
)
from .availability import today_in_riyadh

LABELS = {
    "available": "متاح",
    "booked": "محجوز",
    "blocked": "غير متاح",
    "past": "تاريخ سابق",
    "ineligible": "غير متاح",
}
WEEKDAYS = ("الأحد", "الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت")


def parse_booking_date(value):
    try:
        day = date.fromisoformat(value or "")
    except (TypeError, ValueError):
        return None
    return day if MIN_YEAR <= day.year <= MAX_YEAR else None


def get_own_day_bookings(*, actor, service, day):
    if day is None or not getattr(actor, "is_customer", False):
        return Booking.objects.none()
    return Booking.objects.filter(
        event__owner=actor, service=service, event_date=day
    ).order_by("-created_at", "-pk")


def public_calendar(*, service, month, selected):
    today = today_in_riyadh()
    first = parse_month(month or (month_value(selected) if selected else ""), today=today)
    weeks = []
    for week in build_month(service=service, first=first, today=today):
        row = []
        for cell in week:
            state = "past" if cell["date"] < today else cell["state"]
            row.append({
                "iso": cell["iso"],
                "number": cell["number"],
                "in_month": cell["in_month"],
                "state": state,
                "label": LABELS[state],
                "is_today": cell["is_today"],
                "selected": cell["date"] == selected,
            })
        weeks.append(row)
    return {
        "weeks": weeks,
        "weekdays": WEEKDAYS,
        "label": month_label(first),
        "month": month_value(first),
        "today_month": month_value(today),
        "previous": month_value(shift_month(first, -1)) if first > date(MIN_YEAR, 1, 1) else "",
        "next": month_value(shift_month(first, 1)) if first < date(MAX_YEAR, 12, 1) else "",
    }
