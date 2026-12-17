from django.core.exceptions import PermissionDenied
from django.http import Http404

from .models import Booking

OPEN_STATUSES = (Booking.Status.PENDING, Booking.Status.CONFIRMED)
ACTIVE_STATUSES = (
    Booking.Status.PENDING,
    Booking.Status.CONFIRMED,
    Booking.Status.COMPLETED,
)
BLOCKING_STATUSES = (Booking.Status.CONFIRMED, Booking.Status.COMPLETED)


def _flag(user, name):
    return bool(getattr(user, name, False))


def _base_queryset():
    return Booking.objects.select_related(
        "event", "event__owner", "service", "service__provider", "service__provider__user"
    )


def get_customer_bookings(user):
    if not _flag(user, "is_customer"):
        return Booking.objects.none()
    return _base_queryset().filter(event__owner=user).order_by("-created_at")


def get_provider_bookings(user):
    if not _flag(user, "is_provider"):
        return Booking.objects.none()
    return _base_queryset().filter(service__provider__user=user).order_by("-created_at")


def get_admin_bookings(user):
    if not _flag(user, "is_platform_admin"):
        return Booking.objects.none()
    return _base_queryset().order_by("-created_at")


def get_booking_for_actor(*, actor, booking_id):
    if _flag(actor, "is_platform_admin"):
        queryset = get_admin_bookings(actor)
    elif _flag(actor, "is_provider"):
        queryset = get_provider_bookings(actor)
    elif _flag(actor, "is_customer"):
        queryset = get_customer_bookings(actor)
    else:
        raise PermissionDenied
    try:
        return queryset.get(pk=booking_id)
    except Booking.DoesNotExist:
        raise Http404("الحجز غير موجود.")


def has_booking_conflict(*, service, date, exclude_booking_id=None):
    queryset = Booking.objects.filter(
        service=service, event_date=date, status__in=BLOCKING_STATUSES
    )
    if exclude_booking_id is not None:
        queryset = queryset.exclude(pk=exclude_booking_id)
    return queryset.exists()


def get_competing_pending_bookings(*, service, date, exclude_booking_id):
    queryset = Booking.objects.filter(
        service=service,
        event_date=date,
        status=Booking.Status.PENDING,
    )
    if exclude_booking_id is not None:
        queryset = queryset.exclude(pk=exclude_booking_id)
    return queryset


def has_active_event_booking(*, event, service):
    return Booking.objects.filter(
        event=event, service=service, status__in=ACTIVE_STATUSES
    ).exists()





def has_open_event_bookings(*, event):
    return Booking.objects.filter(event=event, status__in=OPEN_STATUSES).exists()