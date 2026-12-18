import calendar as pycal
from collections import Counter
from datetime import date

from apps.bookings.models import Booking
from apps.bookings.selectors import BLOCKING_STATUSES
from apps.services.availability import blocked_dates, today_in_riyadh

PAST, BOOKED, BLOCKED, AVAILABLE = "past", "booked", "blocked", "available"

MONTH_NAMES = (
    "\u064a\u0646\u0627\u064a\u0631", "\u0641\u0628\u0631\u0627\u064a\u0631", "\u0645\u0627\u0631\u0633", "\u0623\u0628\u0631\u064a\u0644", "\u0645\u0627\u064a\u0648", "\u064a\u0648\u0646\u064a\u0648",
    "\u064a\u0648\u0644\u064a\u0648", "\u0623\u063a\u0633\u0637\u0633", "\u0633\u0628\u062a\u0645\u0628\u0631", "\u0623\u0643\u062a\u0648\u0628\u0631", "\u0646\u0648\u0641\u0645\u0628\u0631", "\u062f\u064a\u0633\u0645\u0628\u0631",
)

MIN_YEAR, MAX_YEAR = 2000, 2100


def month_value(first):
    return f"{first.year}-{first.month:02d}"


def month_label(first):
    return f"{MONTH_NAMES[first.month - 1]} {first.year}"


def parse_month(value, *, today=None):
    """First day of the requested YYYY-MM month, or of the current month if invalid."""
    today = today or today_in_riyadh()
    try:
        year, month = (int(part) for part in str(value).split("-"))
        first = date(year, month, 1)
    except (TypeError, ValueError):
        return today.replace(day=1)
    if not MIN_YEAR <= first.year <= MAX_YEAR:
        return today.replace(day=1)
    return first


def shift_month(first, delta):
    index = first.year * 12 + first.month - 1 + delta
    return date(index // 12, index % 12 + 1, 1)


def build_month(*, service, first, today=None):
    """Weeks (Sunday first) of day cells with their calendar state for one service."""
    today = today or today_in_riyadh()
    weeks = pycal.Calendar(firstweekday=6).monthdatescalendar(first.year, first.month)
    start, end = weeks[0][0], weeks[-1][-1]

    blocked = blocked_dates(service=service, start=start, end=end)
    bookings = Booking.objects.filter(service=service, event_date__range=(start, end))
    booked = set(
        bookings.filter(status__in=BLOCKING_STATUSES).values_list("event_date", flat=True)
    )
    pending = Counter(
        bookings.filter(status=Booking.Status.PENDING).values_list("event_date", flat=True)
    )

    rows = []
    for week in weeks:
        row = []
        for day in week:
            if day in booked:
                state = BOOKED
            elif day < today:
                state = PAST
            elif day in blocked:
                state = BLOCKED
            else:
                state = AVAILABLE
            row.append({
                "date": day,
                "iso": day.isoformat(),
                "number": day.day,
                "in_month": day.month == first.month,
                "state": state,
                "pending": pending.get(day, 0),
                "is_today": day == today,
            })
        rows.append(row)
    return rows
