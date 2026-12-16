from django.db.models import Q
from django.http import Http404

from .models import Booking

ACTIVE_STATUSES = (Booking.Status.PENDING, Booking.Status.CONFIRMED)
BLOCKING_STATUSES = (Booking.Status.CONFIRMED, Booking.Status.COMPLETED)


def _base_queryset():
    return Booking.objects.select_related(
        "event", "event__owner", "service", "service__provider", "service__provider__user"
    )


def get_customer_bookings(user):
    return _base_queryset().filter(event__owner=user).order_by("-created_at")


def get_provider_bookings(user):
    return _base_queryset().filter(service__provider__user=user).order_by("-created_at")


def get_admin_bookings(user):
    if not (user.is_staff or user.is_superuser):
        return Booking.objects.none()
    return _base_queryset().order_by("-created_at")


def get_booking_for_actor(*, actor, booking_id):
    if actor.is_staff or actor.is_superuser:
        queryset = _base_queryset()
    elif getattr(actor, "role", None) == "provider":
        queryset = get_provider_bookings(actor)
    else:
        queryset = get_customer_bookings(actor)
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
    return Booking.objects.filter(
        service=service,
        event_date=date,
        status=Booking.Status.PENDING,
    ).exclude(pk=exclude_booking_id)


def has_active_event_booking(*, event, service):
    return Booking.objects.filter(
        event=event, service=service, status__in=ACTIVE_STATUSES
    ).exists()