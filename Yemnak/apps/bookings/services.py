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
    if (
        not actor.is_authenticated
        or actor.is_staff
        or actor.is_superuser
        or getattr(actor, "role", None) != "customer"
    ):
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

        return bookings