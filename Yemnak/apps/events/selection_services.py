from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404

from apps.bookings.selectors import has_active_event_booking
from apps.services.availability import validate_service_availability
from apps.services.models import Service
from apps.services.pricing import resolve_quantity, validate_service_capacity

from .category_mapping import VENUE_SLUGS, is_venue_category
from .models import EventService


def _check_owner(actor, event):
    if (
        not actor.is_authenticated
        or actor.is_staff
        or actor.is_superuser
        or getattr(actor, "role", None) != "customer"
    ):
        raise PermissionDenied
    if event.owner_id != actor.pk:
        raise Http404("المناسبة غير موجودة.")


def add_event_service(*, actor, event, service, quantity=None):
    _check_owner(actor, event)

    if not Service.objects.public().filter(pk=service.pk).exists():
        raise ValidationError("هذه الخدمة غير متاحة.")

    validate_service_availability(service=service, date=event.date)
    validate_service_capacity(service=service, guests_count=event.guests_count)
    final_quantity = resolve_quantity(
        service=service,
        guests_count=event.guests_count,
        requested_quantity=quantity,
    )

    with transaction.atomic():
        if has_active_event_booking(event=event, service=service):
            raise ValidationError("يوجد طلب حجز نشط لهذه الخدمة في هذه المناسبة.")

        if is_venue_category(service.category):
            has_venue = event.selected_services.filter(
                service__category__slug__in=VENUE_SLUGS
            ).exists()
            if has_venue:
                raise ValidationError("يمكن اختيار قاعة واحدة فقط لكل مناسبة.")

        try:
            with transaction.atomic():
                return EventService.objects.create(
                    event=event, service=service, quantity=final_quantity
                )
        except IntegrityError:
            raise ValidationError("هذه الخدمة مختارة مسبقاً.")





def _owned_selection(actor, selection):
    try:
        selection = EventService.objects.select_related("event", "service").get(
            pk=selection.pk
        )
    except EventService.DoesNotExist:
        raise Http404("الاختيار غير موجود.")
    _check_owner(actor, selection.event)
    return selection


def update_event_service_quantity(*, actor, selection, quantity):
    selection = _owned_selection(actor, selection)
    event = selection.event
    service = selection.service
    if has_active_event_booking(event=event, service=service):
        raise ValidationError("لا يمكن تعديل خدمة عليها طلب حجز نشط.")
    selection.quantity = resolve_quantity(
        service=service,
        guests_count=event.guests_count,
        requested_quantity=quantity,
    )
    selection.save(update_fields=["quantity", "updated_at"])
    return selection


def remove_event_service(*, actor, selection):
    selection = _owned_selection(actor, selection)
    with transaction.atomic():
        if has_active_event_booking(event=selection.event, service=selection.service):
            raise ValidationError("لا يمكن حذف خدمة عليها طلب حجز نشط.")
        selection.delete()





from dataclasses import dataclass
from decimal import Decimal

from apps.services.pricing import calculate_service_total


@dataclass
class CostItem:
    selection: object
    service: object
    pricing_unit: str
    quantity: int
    unit_price: Decimal
    total_price: Decimal
    is_eligible: bool
    reason: str


@dataclass
class EventCostSummary:
    items: list
    estimated_total: Decimal
    budget: object
    remaining_budget: object
    is_over_budget: bool
    unavailable_services: list
    requires_price_confirmation: bool


def get_event_cost_summary(*, actor, event):
    _check_owner(actor, event)
    selections = event.selected_services.select_related(
        "service", "service__category", "service__provider"
    ).order_by("service_id")

    items = []
    unavailable = []
    total = Decimal("0.00")

    for selection in selections:
        service = selection.service
        eligible = True
        reason = ""

        try:
            if not Service.objects.public().filter(pk=service.pk).exists():
                raise ValidationError("هذه الخدمة غير متاحة.")
            validate_service_availability(service=service, date=event.date)
            validate_service_capacity(service=service, guests_count=event.guests_count)
        except ValidationError as error:
            eligible = False
            reason = " ".join(error.messages)

        try:
            quantity = resolve_quantity(
                service=service,
                guests_count=event.guests_count,
                requested_quantity=selection.quantity,
            )
            line_total = calculate_service_total(
                unit_price=service.base_price, quantity=quantity
            )
        except ValidationError as error:
            eligible = False
            reason = reason or " ".join(error.messages)
            quantity = selection.quantity
            line_total = Decimal("0.00")

        items.append(
            CostItem(
                selection=selection,
                service=service,
                pricing_unit=service.pricing_unit,
                quantity=quantity,
                unit_price=service.base_price,
                total_price=line_total,
                is_eligible=eligible,
                reason=reason,
            )
        )
        if eligible:
            total += line_total
        else:
            unavailable.append(service)

    budget = event.budget
    remaining = (budget - total) if budget is not None else None
    is_over = remaining is not None and remaining < 0

    return EventCostSummary(
        items=items,
        estimated_total=total,
        budget=budget,
        remaining_budget=remaining,
        is_over_budget=is_over,
        unavailable_services=unavailable,
        requires_price_confirmation=is_over,
    )