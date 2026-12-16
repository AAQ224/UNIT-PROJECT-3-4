from django.core.exceptions import ValidationError

from apps.events.category_mapping import VENUE_SLUGS
from apps.services.availability import validate_service_availability
from apps.services.models import Service
from apps.services.pricing import (
    calculate_service_total,
    resolve_quantity,
    validate_service_capacity,
)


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