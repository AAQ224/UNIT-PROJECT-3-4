from datetime import date as date_type
from datetime import datetime

from .models import ServiceAvailability

# نظام الحجوزات (فيصل) يسجّل هنا دالة (service, day) -> bool ترجع True إذا اليوم محجوز.
_booking_checkers = []


def register_booking_checker(checker):
    if checker not in _booking_checkers:
        _booking_checkers.append(checker)
    return checker


def _as_date(day):
    if isinstance(day, datetime):
        return day.date()
    if isinstance(day, date_type):
        return day
    raise TypeError("day must be a date or datetime")


def is_blocked(service, day):
    return ServiceAvailability.objects.filter(
        service=service,
        date=_as_date(day),
        state=ServiceAvailability.State.BLOCKED,
    ).exists()


def is_booked(service, day):
    day = _as_date(day)
    return any(checker(service, day) for checker in _booking_checkers)


def is_service_available(service, day):
    """متاح ما لم يحظره المزوّد أو يكن عليه حجز مؤكد (يسجّله نظام الحجوزات)."""
    day = _as_date(day)
    return not is_blocked(service, day) and not is_booked(service, day)


def blocked_dates(service, start, end):
    return set(
        ServiceAvailability.objects.filter(
            service=service,
            state=ServiceAvailability.State.BLOCKED,
            date__gte=_as_date(start),
            date__lte=_as_date(end),
        ).values_list("date", flat=True)
    )
