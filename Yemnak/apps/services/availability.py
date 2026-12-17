
from datetime import date as date_type
from datetime import datetime
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404

from .models import Service, ServiceAvailability


RIYADH = ZoneInfo("Asia/Riyadh")
State = ServiceAvailability.State


# ==========================================
# DATE HELPERS
# ==========================================

def today_in_riyadh():
    return datetime.now(RIYADH).date()


def _as_date(value):
    if isinstance(value, datetime):
        if value.utcoffset() is not None:
            return value.astimezone(RIYADH).date()
        return value.date()

    if isinstance(value, date_type):
        return value

    raise TypeError("date must be a date or datetime")


# ==========================================
# MANUALLY BLOCKED DATES
# ==========================================

def is_blocked(*, service, date):
    return ServiceAvailability.objects.filter(
        service=service,
        date=_as_date(date),
        state=State.BLOCKED,
    ).exists()


# ==========================================
# BOOKING OCCUPANCY
# ==========================================

def _is_occupied(*, service, date, exclude_booking_id=None):
    """
    Confirmed and completed bookings occupy the day.
    Pending, rejected and cancelled bookings do not.
    """

    from apps.bookings.selectors import has_booking_conflict

    return has_booking_conflict(
        service=service,
        date=_as_date(date),
        exclude_booking_id=exclude_booking_id,
    )


# ==========================================
# CHECK SERVICE AVAILABILITY
# ==========================================

def is_service_available(*, service, date, exclude_booking_id=None):
    """
    A day is available when it is not past,
    manually blocked or occupied by a booking.

    Public visibility must be checked separately.
    """

    day = _as_date(date)

    if day < today_in_riyadh():
        return False

    if is_blocked(service=service, date=day):
        return False

    return not _is_occupied(
        service=service,
        date=day,
        exclude_booking_id=exclude_booking_id,
    )


# ==========================================
# VALIDATE SERVICE AVAILABILITY
# ==========================================

def validate_service_availability(
    *,
    service,
    date,
    exclude_booking_id=None,
):
    day = _as_date(date)

    if day < today_in_riyadh():
        raise ValidationError(
            "لا يمكن اختيار تاريخ ماضٍ."
        )

    if is_blocked(service=service, date=day):
        raise ValidationError(
            "الخدمة غير متاحة في هذا التاريخ."
        )

    if _is_occupied(
        service=service,
        date=day,
        exclude_booking_id=exclude_booking_id,
    ):
        from apps.bookings.exceptions import BookingConflictError

        raise BookingConflictError()


# ==========================================
# FILTER AVAILABLE SERVICES
# ==========================================

def get_available_services(*, queryset, date):
    """
    Filter the supplied queryset without making
    a separate availability query for each service.

    The caller remains responsible for public visibility.
    """

    from apps.bookings.models import Booking
    from apps.bookings.selectors import BLOCKING_STATUSES

    day = _as_date(date)

    if day < today_in_riyadh():
        return queryset.none()

    blocked_service_ids = (
        ServiceAvailability.objects.filter(
            date=day,
            state=State.BLOCKED,
        )
        .order_by()
        .values("service_id")
    )

    occupied_service_ids = (
        Booking.objects.filter(
            event_date=day,
            status__in=BLOCKING_STATUSES,
        )
        .order_by()
        .values("service_id")
    )

    return queryset.exclude(
        pk__in=blocked_service_ids,
    ).exclude(
        pk__in=occupied_service_ids,
    )


# ==========================================
# BLOCKED DATE RANGE
# ==========================================

def blocked_dates(*, service, start, end):
    return set(
        ServiceAvailability.objects.filter(
            service=service,
            state=State.BLOCKED,
            date__gte=_as_date(start),
            date__lte=_as_date(end),
        ).values_list("date", flat=True)
    )


# ==========================================
# CURRENT PROVIDER PERMISSIONS
# ==========================================

def _get_current_provider_actor(actor):
    if actor is None:
        raise PermissionDenied

    if not getattr(actor, "is_authenticated", False):
        raise PermissionDenied

    actor_id = getattr(actor, "pk", None)

    if actor_id is None:
        raise PermissionDenied

    User = get_user_model()

    try:
        current_actor = User.objects.get(pk=actor_id)

    except User.DoesNotExist:
        raise PermissionDenied

    if not getattr(current_actor, "is_provider", False):
        raise PermissionDenied

    return current_actor


# ==========================================
# SET SERVICE AVAILABILITY
# ==========================================

def set_service_availability(*, actor, service, date, state):
    """
    Update availability using the same write transaction
    strategy as Booking Core.

    Availability changes cannot race with booking
    confirmation on SQLite.
    """

    from apps.bookings.services import run_write_transaction

    if not getattr(actor, "is_provider", False):
        raise PermissionDenied

    day = _as_date(date)

    if state not in (State.AVAILABLE, State.BLOCKED):
        raise ValidationError(
            "حالة التوفر غير صالحة."
        )

    if day < today_in_riyadh():
        raise ValidationError(
            "لا يمكن تعديل توفر تاريخ ماضٍ."
        )

    service_id = getattr(service, "pk", None)

    if service_id is None:
        raise ValidationError(
            "الخدمة غير صالحة."
        )

    return run_write_transaction(
        lambda: _set_service_availability(
            actor=actor,
            service_id=service_id,
            day=day,
            state=state,
        )
    )


def _set_service_availability(
    *,
    actor,
    service_id,
    day,
    state,
):
    # Recheck permissions after acquiring the write lock.

    actor = _get_current_provider_actor(actor)

    try:
        service = Service.objects.select_related(
            "provider",
            "provider__user",
        ).get(pk=service_id)

    except Service.DoesNotExist:
        raise Http404("الخدمة غير موجودة.")

    if service.provider.user_id != actor.pk:
        raise PermissionDenied

    # Recheck the date in case a retry crosses midnight.

    if day < today_in_riyadh():
        raise ValidationError(
            "لا يمكن تعديل توفر تاريخ ماضٍ."
        )

    if state not in (State.AVAILABLE, State.BLOCKED):
        raise ValidationError(
            "حالة التوفر غير صالحة."
        )

    # Never manually block an occupied day.

    if state == State.BLOCKED and _is_occupied(
        service=service,
        date=day,
    ):
        raise ValidationError(
            "لا يمكن حظر يوم عليه حجز مؤكد أو مكتمل."
        )

    row, _created = ServiceAvailability.objects.update_or_create(
        service=service,
        date=day,
        defaults={"state": state},
    )

    return row
