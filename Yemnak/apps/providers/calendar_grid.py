import calendar as pycal
from collections import defaultdict
from datetime import date

from apps.bookings.models import Booking
from apps.bookings.selectors import BLOCKING_STATUSES
from apps.services.availability import blocked_dates, today_in_riyadh
from apps.services.models import Service

PAST, BOOKED, BLOCKED, INELIGIBLE, AVAILABLE = (
    "past", "booked", "blocked", "ineligible", "available",
)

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


def is_eligible(service):
    """True when customers can currently see and book this service."""
    return Service.objects.public().filter(pk=service.pk).exists()


def customer_name(booking):
    owner = booking.event.owner
    return owner.get_full_name() or owner.get_username()


def build_month(*, service, first, today=None):
    """Weeks (Sunday first) of day cells with their calendar state for one service."""
    today = today or today_in_riyadh()
    weeks = pycal.Calendar(firstweekday=6).monthdatescalendar(first.year, first.month)
    start, end = weeks[0][0], weeks[-1][-1]

    eligible = is_eligible(service)
    blocked = blocked_dates(service=service, start=start, end=end)
    by_day = defaultdict(list)
    queryset = (
        Booking.objects.filter(service=service, event_date__range=(start, end))
        .select_related("event__owner")
        .order_by("created_at")
    )
    for booking in queryset:
        by_day[booking.event_date].append(booking)

    rows = []
    for week in weeks:
        row = []
        for day in week:
            day_bookings = by_day.get(day, [])
            blocking = [b for b in day_bookings if b.status in BLOCKING_STATUSES]
            pending = sum(1 for b in day_bookings if b.status == Booking.Status.PENDING)
            if blocking:
                state = BOOKED
            elif day < today:
                state = PAST
            elif day in blocked:
                state = BLOCKED
            elif not eligible:
                state = INELIGIBLE
            else:
                state = AVAILABLE
            row.append({
                "date": day,
                "iso": day.isoformat(),
                "number": day.day,
                "in_month": day.month == first.month,
                "state": state,
                "pending": pending,
                "who": customer_name(blocking[0]) if blocking else "",
                "is_today": day == today,
            })
        rows.append(row)
    return rows


def day_bookings(*, service, day):
    """All booking requests of one service on one day, with customer names."""
    items = list(
        Booking.objects.filter(service=service, event_date=day)
        .select_related("event__owner")
        .order_by("created_at")
    )
    for item in items:
        item.who = customer_name(item)
    return items
