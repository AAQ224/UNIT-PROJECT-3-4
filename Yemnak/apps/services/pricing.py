from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError

from .models import Service

CURRENCY = "SAR"
CENT = Decimal("0.01")
MAX_QUANTITY = 999_999
MAX_HOURS = 24
Unit = Service.PricingUnit


def _as_int(value, label):
    """عدد صحيح فقط: يرفض الكسري والسالب والصفر والنص العشري وقيم bool."""
    if isinstance(value, bool):
        raise ValidationError(f"{label} غير صالحة.")
    if isinstance(value, int):
        number = value
    elif isinstance(value, Decimal) and value == value.to_integral_value():
        number = int(value)
    elif isinstance(value, float) and value.is_integer():
        number = int(value)
    elif isinstance(value, str) and value.strip().isdigit():
        number = int(value.strip())
    else:
        raise ValidationError(f"{label} يجب أن تكون عدداً صحيحاً.")
    return number


def _check_range(number, low, high, label):
    if number < low or number > high:
        raise ValidationError(f"{label} يجب أن تكون بين {low} و{high}.")
    return number


def resolve_quantity(*, service, guests_count, requested_quantity=None):
    """الكمية المعتمدة للخدمة حسب وحدة التسعير. القيمة القادمة من المتصفح لا تتجاوز المشتق."""
    unit = service.pricing_unit

    if unit in (Unit.PER_EVENT, Unit.PER_DAY):
        return 1

    if unit == Unit.PER_GUEST:
        guests = _as_int(guests_count, "عدد الضيوف")
        return _check_range(guests, 1, MAX_QUANTITY, "عدد الضيوف")

    if requested_quantity is None:
        raise ValidationError("الكمية مطلوبة لهذه الخدمة.")
    quantity = _as_int(requested_quantity, "الكمية")

    if unit == Unit.PER_HOUR:
        return _check_range(quantity, 1, MAX_HOURS, "عدد الساعات")
    if unit == Unit.PER_ITEM:
        return _check_range(quantity, 1, MAX_QUANTITY, "الكمية")
    raise ValidationError("وحدة التسعير غير معروفة.")


def calculate_service_total(*, unit_price, quantity):
    """الإجمالي بالريال مقرّباً إلى منزلتين (ROUND_HALF_UP)."""
    price = unit_price if isinstance(unit_price, Decimal) else Decimal(str(unit_price))
    count = _as_int(quantity, "الكمية")
    if price < 0:
        raise ValidationError("السعر لا يمكن أن يكون سالباً.")
    if count < 1:
        raise ValidationError("الكمية يجب أن تكون 1 على الأقل.")
    return (price * count).quantize(CENT, rounding=ROUND_HALF_UP)


def get_effective_capacity(*, service):
    """سعة الضيوف: Service.capacity أولاً، ثم details["max_guests"] للقاعات القديمة."""
    if service.capacity:
        return service.capacity
    value = (service.details or {}).get("max_guests")
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    return None


def validate_service_capacity(*, service, guests_count):
    guests = _as_int(guests_count, "عدد الضيوف")
    if guests < 1:
        raise ValidationError("عدد الضيوف يجب أن يكون 1 على الأقل.")
    capacity = get_effective_capacity(service=service)
    if capacity is not None and guests > capacity:
        raise ValidationError(
            f"عدد الضيوف ({guests}) يتجاوز سعة الخدمة ({capacity})."
        )
