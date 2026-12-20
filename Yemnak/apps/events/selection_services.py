from dataclasses import dataclass
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404

from apps.bookings.selectors import has_active_event_booking
from apps.bookings.services import run_write_transaction
from apps.services.availability import validate_service_availability
from apps.services.models import Service
from apps.services.pricing import (
    calculate_service_total,
    resolve_quantity,
    validate_service_capacity,
)

from .category_mapping import (
    VENUE_SLUGS,
    get_category_slugs_for_need,
    is_venue_category,
)
from .event_services import _get_current_customer, _get_owned_event
from .models import NEEDS_BY_EVENT_TYPE, EventService


def _check_owner(actor, event):
    if not getattr(actor, "is_customer", False):
        raise PermissionDenied
    if event.owner_id != actor.pk:
        raise Http404("المناسبة غير موجودة.")


def _get_public_service(service):
    current_service = (
        Service.objects.public()
        .select_related("category", "provider")
        .filter(pk=service.pk)
        .first()
    )

    if current_service is None:
        raise ValidationError("هذه الخدمة غير متاحة.")

    return current_service




def validate_service_fits_event(*, event, service):
    if event.city and service.city:
        if service.city.strip().lower() != event.city.strip().lower():
            raise ValidationError("هذه الخدمة لا تخدم مدينة المناسبة.")

    need_codes = [
        code
        for code in NEEDS_BY_EVENT_TYPE.get(event.event_type, [])
        if service.category.slug in get_category_slugs_for_need(code)
    ]

    if not need_codes:
        raise ValidationError("هذه الخدمة لا تناسب نوع المناسبة.")

    needs = {
        need.category: need
        for need in event.needs.filter(category__in=need_codes)
    }

    for code in need_codes:
        need = needs.get(code)

        if need is None:
            continue

        if code == "venue":
            if event.venue_choice == "platform":
                return
        elif need.status == "needed":
            return

    if need_codes == ["venue"]:
        raise ValidationError(
            "اختيار القاعة من المنصة غير مفعّل لهذه المناسبة."
        )

    raise ValidationError("هذه الخدمة غير مطلوبة ضمن احتياجات المناسبة.")











def _get_owned_selection(*, actor, selection_id):
    selection = (
        EventService.objects.select_related("event", "service")
        .filter(pk=selection_id, event__owner_id=actor.pk)
        .first()
    )

    if selection is None:
        raise Http404("الاختيار غير موجود.")

    return selection


def add_event_service(*, actor, event, service, quantity=None):
    def operation():
        current_actor = _get_current_customer(actor)
        current_event = _get_owned_event(
            actor=current_actor,
            event_id=event.pk,
        )
        current_service = _get_public_service(service)
        validate_service_fits_event(
            event=current_event,
            service=current_service,
        )

        validate_service_availability(
            service=current_service,
            date=current_event.date,
        )
        validate_service_capacity(
            service=current_service,
            guests_count=current_event.guests_count,
        )
        final_quantity = resolve_quantity(
            service=current_service,
            guests_count=current_event.guests_count,
            requested_quantity=quantity,
        )

        if has_active_event_booking(
            event=current_event,
            service=current_service,
        ):
            raise ValidationError(
                "يوجد طلب حجز نشط لهذه الخدمة في هذه المناسبة."
            )

        if is_venue_category(current_service.category):
            has_venue = current_event.selected_services.filter(
                service__category__slug__in=VENUE_SLUGS
            ).exists()

            if has_venue:
                raise ValidationError(
                    "يمكن اختيار قاعة واحدة فقط لكل مناسبة."
                )

        try:
            with transaction.atomic():
                return EventService.objects.create(
                    event=current_event,
                    service=current_service,
                    quantity=final_quantity,
                )
        except IntegrityError:
            raise ValidationError("هذه الخدمة مختارة مسبقاً.")

    return run_write_transaction(operation)


def update_event_service_quantity(*, actor, selection, quantity):
    def operation():
        current_actor = _get_current_customer(actor)
        current_selection = _get_owned_selection(
            actor=current_actor,
            selection_id=selection.pk,
        )
        current_event = current_selection.event
        current_service = current_selection.service

        if has_active_event_booking(
            event=current_event,
            service=current_service,
        ):
            raise ValidationError(
                "لا يمكن تعديل خدمة عليها طلب حجز نشط."
            )

        _get_public_service(current_service)

        validate_service_availability(
            service=current_service,
            date=current_event.date,
        )
        validate_service_capacity(
            service=current_service,
            guests_count=current_event.guests_count,
        )

        current_selection.quantity = resolve_quantity(
            service=current_service,
            guests_count=current_event.guests_count,
            requested_quantity=quantity,
        )
        current_selection.save(update_fields=["quantity", "updated_at"])

        return current_selection

    return run_write_transaction(operation)


def remove_event_service(*, actor, selection):
    def operation():
        current_actor = _get_current_customer(actor)
        current_selection = _get_owned_selection(
            actor=current_actor,
            selection_id=selection.pk,
        )

        if has_active_event_booking(
            event=current_selection.event,
            service=current_selection.service,
        ):
            raise ValidationError(
                "لا يمكن حذف خدمة عليها طلب حجز نشط."
            )

        current_selection.delete()

    return run_write_transaction(operation)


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

    booked = {}
    if event.coordinated_booking:
        from apps.bookings.models import Booking
        booked = {b.service_id: b for b in event.bookings.filter(
            status__in=[Booking.Status.PENDING, Booking.Status.CONFIRMED, Booking.Status.COMPLETED]
        )}

    for selection in selections:
        service = selection.service
        snapshot = booked.get(service.pk)
        if snapshot is not None:
            items.append(CostItem(
                selection=selection, service=service, pricing_unit=snapshot.pricing_unit,
                quantity=snapshot.quantity, unit_price=snapshot.unit_price,
                total_price=snapshot.total_price, is_eligible=True, reason="",
            ))
            total += snapshot.total_price
            continue
        eligible = True
        reason = ""

        try:
            if not Service.objects.public().filter(pk=service.pk).exists():
                raise ValidationError("هذه الخدمة غير متاحة.")
            validate_service_availability(service=service, date=event.date)
            validate_service_capacity(
                service=service, guests_count=event.guests_count
            )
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

def replace_rejected_venue(*, actor, event, service, quantity=1):
    """Replace a failed venue only, atomically retaining all other selections."""
    from apps.bookings.models import Booking
    def operation():
        customer = _get_current_customer(actor)
        current = _get_owned_event(actor=customer, event_id=event.pk)
        if not current.coordinated_booking or current.venue_choice != "platform":
            raise ValidationError("اختر موقع المناسبة أولاً.")
        old = current.selected_services.filter(service__category__slug__in=VENUE_SLUGS).first()
        if old is None or old.service_id == service.pk:
            raise ValidationError("اختر قاعة بديلة مختلفة.")
        last = current.bookings.filter(service_id=old.service_id).order_by("-pk").first()
        if last is None or last.status not in (Booking.Status.REJECTED, Booking.Status.CANCELLED):
            raise ValidationError("الاستبدال متاح بعد رفض أو إلغاء طلب القاعة.")
        if current.bookings.filter(status__in=[Booking.Status.PENDING, Booking.Status.CONFIRMED, Booking.Status.COMPLETED]).exists():
            raise ValidationError("توجد حجوزات مرتبطة بالموقع؛ راجعها أولاً.")
        current_service = _get_public_service(service)
        if not is_venue_category(current_service.category):
            raise ValidationError("اختر قاعة أو استراحة.")
        # A failed addition rolls back deletion of the old selection.
        old.delete()
        return add_event_service(actor=customer, event=current, service=current_service, quantity=quantity)
    return run_write_transaction(operation)
