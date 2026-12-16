from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404

from apps.events.category_mapping import VENUE_SLUGS
from apps.services.availability import validate_service_availability
from apps.services.models import Service
from apps.services.pricing import (
    calculate_service_total,
    resolve_quantity,
    validate_service_capacity,
)

from .exceptions import BookingConflictError, DuplicateBookingError
from apps.notifications.domain_events import (
    notify_booking_cancelled,
    notify_booking_completed,
    notify_booking_confirmed,
    notify_booking_created,
    notify_booking_rejected,
)

from .models import Booking
from .selectors import has_active_event_booking, has_booking_conflict


def check_service_bookable(*, event, service):
    if not Service.objects.public().filter(pk=service.pk).exists():
        raise ValidationError("هذه الخدمة غير متاحة للحجز.")
    validate_service_availability(service=service, date=event.date)


def build_price_snapshot(*, event, service, requested_quantity=None):
    validate_service_capacity(service=service, guests_count=event.guests_count)
    quantity = resolve_quantity(
        service=service,
        guests_count=event.guests_count,
        requested_quantity=requested_quantity,
    )
    unit_price = service.base_price
    total_price = calculate_service_total(unit_price=unit_price, quantity=quantity)
    return {
        "unit_price": unit_price,
        "pricing_unit": service.pricing_unit,
        "quantity": quantity,
        "total_price": total_price,
    }


def build_venue_snapshot(*, event):
    if event.venue_choice == "private":
        location = (event.location or "").strip()
        if not location:
            raise ValidationError("حدد موقع المناسبة قبل إرسال الطلبات.")
        return {
            "venue_choice": "private",
            "venue_name": "",
            "venue_location": location,
        }

    if event.venue_choice == "platform":
        selection = (
            event.selected_services.select_related("service")
            .filter(service__category__slug__in=VENUE_SLUGS)
            .first()
        )
        if selection is None:
            raise ValidationError("اختر قاعة قبل إرسال الطلبات.")
        hall = selection.service
        location = (hall.address or hall.city or "").strip()
        if not location:
            raise ValidationError("عنوان القاعة غير متوفر.")
        return {
            "venue_choice": "platform",
            "venue_name": hall.name[:120],
            "venue_location": location[:255],
        }

    raise ValidationError("اختر مكان المناسبة قبل إرسال الطلبات.")


def _check_customer(actor, event):
    if not getattr(actor, "is_customer", False):
        raise PermissionDenied
    if event.owner_id != actor.pk:
        raise Http404("المناسبة غير موجودة.")


def submit_event_bookings(*, actor, event, submission_id, review_token):
    from .review_token import verify_review_token

    _check_customer(actor, event)

    with transaction.atomic():
        existing = list(
            Booking.objects.filter(event=event, submission_id=submission_id)
        )
        if existing:
            return existing

        verify_review_token(
            actor=actor,
            event=event,
            submission_id=submission_id,
            review_token=review_token,
        )

        selections = list(
            event.selected_services.select_related(
                "service", "service__provider"
            ).order_by("service_id")
        )
        if not selections:
            raise ValidationError("اختر خدمة واحدة على الأقل قبل الإرسال.")

        venue = build_venue_snapshot(event=event)
        bookings = []

        for selection in selections:
            service = selection.service
            check_service_bookable(event=event, service=service)
            if has_active_event_booking(event=event, service=service):
                raise DuplicateBookingError()
            if has_booking_conflict(service=service, date=event.date):
                raise BookingConflictError()

            snapshot = build_price_snapshot(
                event=event,
                service=service,
                requested_quantity=selection.quantity,
            )
            try:
                with transaction.atomic():
                    booking = Booking.objects.create(
                        event=event,
                        service=service,
                        submission_id=submission_id,
                        event_date=event.date,
                        event_city=event.city,
                        guests_count=event.guests_count,
                        service_name=service.name[:120],
                        provider_name=service.provider.business_name[:120],
                        cancellation_terms=service.cancellation_terms,
                        **snapshot,
                        **venue,
                    )
            except IntegrityError:
                raise DuplicateBookingError()
            bookings.append(booking)
            notify_booking_created(booking)

        return bookings







from django.utils import timezone

from .exceptions import InvalidBookingTransition
from .selectors import get_booking_for_actor, get_competing_pending_bookings


def _provider_booking(actor, booking_id):
    if not getattr(actor, "is_provider", False):
        raise PermissionDenied
    booking = get_booking_for_actor(actor=actor, booking_id=booking_id)
    if booking.service.provider.user_id != actor.pk:
        raise PermissionDenied
    return booking


def reject_conflicting_pending_bookings(
    *, actor, service, date, exclude_booking_id, reason
):
    if (
        not getattr(actor, "is_provider", False)
        or service.provider.user_id != actor.pk
    ):
        raise PermissionDenied
    if not (reason or "").strip():
        raise ValidationError("سبب الرفض مطلوب.")
    now = timezone.now()
    competing = list(
        get_competing_pending_bookings(
            service=service, date=date, exclude_booking_id=exclude_booking_id
        )
    )
    for booking in competing:
        booking.status = Booking.Status.REJECTED
        booking.rejection_reason = reason.strip()
        booking.rejected_at = now
        booking.save(
            update_fields=["status", "rejection_reason", "rejected_at", "updated_at"]
        )
    for booking in competing:
        notify_booking_rejected(booking)
    return competing


def confirm_booking(*, actor, booking_id):
    if not getattr(actor, "is_provider", False):
        raise PermissionDenied
    return run_write_transaction(lambda: _confirm_booking(actor, booking_id))


def _confirm_booking(actor, booking_id):
    booking = _provider_booking(actor, booking_id)
    booking = Booking.objects.select_related("service", "service__provider").get(
        pk=booking.pk
    )
    if booking.status != Booking.Status.PENDING:
        raise InvalidBookingTransition()
    if not Service.objects.public().filter(pk=booking.service_id).exists():
        raise ValidationError("هذه الخدمة غير متاحة حالياً.")
    validate_service_availability(
        service=booking.service,
        date=booking.event_date,
        exclude_booking_id=booking.pk,
    )
    if has_booking_conflict(
        service=booking.service,
        date=booking.event_date,
        exclude_booking_id=booking.pk,
    ):
        raise BookingConflictError()

    now = timezone.now()
    try:
        with transaction.atomic():
            updated = Booking.objects.filter(
                pk=booking.pk, status=Booking.Status.PENDING
            ).update(
                status=Booking.Status.CONFIRMED,
                confirmed_at=now,
                updated_at=now,
            )
    except IntegrityError:
        raise BookingConflictError()
    if not updated:
        raise InvalidBookingTransition()

    booking.refresh_from_db()
    notify_booking_confirmed(booking)
    reject_conflicting_pending_bookings(
        actor=actor,
        service=booking.service,
        date=booking.event_date,
        exclude_booking_id=booking.pk,
        reason="تم حجز هذه الخدمة لطلب آخر في نفس اليوم.",
    )
    return booking




def reject_booking(*, actor, booking_id, reason):
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("سبب الرفض مطلوب.")
    booking = _provider_booking(actor, booking_id)
    now = timezone.now()
    with transaction.atomic():
        updated = Booking.objects.filter(
            pk=booking.pk, status=Booking.Status.PENDING
        ).update(
            status=Booking.Status.REJECTED,
            rejection_reason=reason,
            rejected_at=now,
            updated_at=now,
        )
        if not updated:
            raise InvalidBookingTransition()
        booking.refresh_from_db()
        notify_booking_rejected(booking)
    return booking


def complete_booking(*, actor, booking_id):
    booking = _provider_booking(actor, booking_id)
    if booking.event_date > timezone.localdate():
        raise ValidationError("لا يمكن إكمال الحجز قبل تاريخ المناسبة.")
    now = timezone.now()
    with transaction.atomic():
        updated = Booking.objects.filter(
            pk=booking.pk, status=Booking.Status.CONFIRMED
        ).update(
            status=Booking.Status.COMPLETED,
            completed_at=now,
            updated_at=now,
        )
        if not updated:
            raise InvalidBookingTransition()
        booking.refresh_from_db()
        notify_booking_completed(booking)
    return booking


def cancel_booking(*, actor, booking_id, reason):
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("سبب الإلغاء مطلوب.")
    booking = get_booking_for_actor(actor=actor, booking_id=booking_id)
    is_admin = getattr(actor, "is_platform_admin", False)
    is_customer_owner = (
        getattr(actor, "is_customer", False) and booking.event.owner_id == actor.pk
    )
    if not (is_admin or is_customer_owner):
        raise PermissionDenied
    if (
        is_customer_owner
        and booking.status == Booking.Status.CONFIRMED
        and booking.event_date <= timezone.localdate()
    ):
        raise ValidationError("لا يمكن إلغاء حجز مؤكد في يوم المناسبة أو بعده.")
    now = timezone.now()
    with transaction.atomic():
        updated = Booking.objects.filter(
            pk=booking.pk,
            status__in=[Booking.Status.PENDING, Booking.Status.CONFIRMED],
        ).update(
            status=Booking.Status.CANCELLED,
            cancellation_reason=reason,
            cancelled_by=actor,
            cancelled_at=now,
            updated_at=now,
        )
        if not updated:
            raise InvalidBookingTransition()
        booking.refresh_from_db()
        notify_booking_cancelled(booking)
    return booking








import time

from django.db import OperationalError, connection
from django.db.models import F

from .exceptions import BookingBusyError

WRITE_RETRY_ATTEMPTS = 4
WRITE_RETRY_DELAY = 0.05


def _is_busy_error(error):
    message = str(error).lower()
    return "locked" in message or "busy" in message


def _acquire_write_lock():
    if connection.vendor == "sqlite":
        Booking.objects.filter(pk=0).update(status=F("status"))


def run_write_transaction(operation):
    attempts = 1 if connection.in_atomic_block else WRITE_RETRY_ATTEMPTS
    delay = WRITE_RETRY_DELAY
    for attempt in range(1, attempts + 1):
        try:
            with transaction.atomic():
                _acquire_write_lock()
                return operation()
        except OperationalError as error:
            if not _is_busy_error(error):
                raise
            if attempt == attempts:
                raise BookingBusyError() from error
            time.sleep(delay)
            delay *= 2