from datetime import date as date_type
from datetime import datetime
from zoneinfo import ZoneInfo

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from .models import Service, ServiceAvailability

RIYADH = ZoneInfo("Asia/Riyadh")
State = ServiceAvailability.State


def today_in_riyadh():
    return datetime.now(RIYADH).date()


def _as_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date_type):
        return value
    raise TypeError("date must be a date or datetime")


def is_blocked(*, service, date):
    return ServiceAvailability.objects.filter(
        service=service, date=_as_date(date), state=State.BLOCKED
    ).exists()


def _is_occupied(*, service, date, exclude_booking_id=None):
    """هل عليها حجز confirmed أو completed في هذا اليوم؟

    TODO (M11): بعد دمج Booking يُربط هنا بـ apps.bookings.selectors حسب العقد.
    قبل ذلك لا يوجد حجز يشغل اليوم.
    """
    return False


def is_service_available(*, service, date, exclude_booking_id=None):
    """متاح ما لم يحظره المزوّد أو يشغله حجز مؤكد. غياب السجل يعني متاح (D07)."""
    day = _as_date(date)
    if is_blocked(service=service, date=day):
        return False
    return not _is_occupied(
        service=service, date=day, exclude_booking_id=exclude_booking_id
    )


def validate_service_availability(*, service, date, exclude_booking_id=None):
    day = _as_date(date)
    if day < today_in_riyadh():
        raise ValidationError("لا يمكن اختيار تاريخ ماضٍ.")
    if is_blocked(service=service, date=day):
        raise ValidationError("الخدمة غير متاحة في هذا التاريخ.")
    if _is_occupied(service=service, date=day, exclude_booking_id=exclude_booking_id):
        raise ValidationError("الخدمة محجوزة في هذا التاريخ.")


def get_available_services(*, queryset, date):
    """الخدمات المتاحة في اليوم من queryset معطى، بدون استعلام لكل خدمة."""
    day = _as_date(date)
    blocked = ServiceAvailability.objects.filter(
        date=day, state=State.BLOCKED
    ).values("service_id")
    queryset = queryset.exclude(pk__in=blocked)
    # TODO (M11): استبعاد الخدمات المشغولة بحجز مؤكد عبر apps.bookings.selectors.
    return queryset


def blocked_dates(*, service, start, end):
    return set(
        ServiceAvailability.objects.filter(
            service=service,
            state=State.BLOCKED,
            date__gte=_as_date(start),
            date__lte=_as_date(end),
        ).values_list("date", flat=True)
    )


def set_service_availability(*, actor, service, date, state):
    """يحدد المزوّد المالك حالة يوم لخدمته: available أو blocked."""
    day = _as_date(date)
    if state not in (State.AVAILABLE, State.BLOCKED):
        raise ValidationError("حالة التوفر غير صالحة.")
    if day < today_in_riyadh():
        raise ValidationError("لا يمكن تعديل توفر تاريخ ماضٍ.")

    owner = getattr(getattr(service, "provider", None), "user", None)
    if owner is None or getattr(actor, "pk", None) != owner.pk:
        raise PermissionDenied

    with transaction.atomic():
        service = Service.objects.select_related("provider").get(pk=service.pk)
        if state == State.BLOCKED and _is_occupied(service=service, date=day):
            raise ValidationError("لا يمكن حظر يوم عليه حجز مؤكد.")
        row, _created = ServiceAvailability.objects.update_or_create(
            service=service, date=day, defaults={"state": state}
        )
    return row
