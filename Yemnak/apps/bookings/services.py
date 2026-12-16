from apps.services.pricing import (
    calculate_service_total,
    resolve_quantity,
    validate_service_capacity,
)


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