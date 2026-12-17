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


MAX_CAPACITY = 100_000
# Hall categories must have a positive capacity to be published (contract).
CAPACITY_REQUIRED_SLUGS = ("wedding-halls", "chalets")

MSG_BAD_CAPACITY = "\u0627\u0644\u0633\u0639\u0629 \u064a\u062c\u0628 \u0623\u0646 \u062a\u0643\u0648\u0646 \u0639\u062f\u062f\u0627\u064b \u0635\u062d\u064a\u062d\u0627\u064b \u0645\u0648\u062c\u0628\u0627\u064b \u0644\u0627 \u064a\u062a\u062c\u0627\u0648\u0632 {max}."
MSG_BAD_MAX_GUESTS = "\u0627\u0644\u062d\u062f \u0627\u0644\u0623\u0642\u0635\u0649 \u0644\u0644\u0636\u064a\u0648\u0641 \u064a\u062c\u0628 \u0623\u0646 \u064a\u0643\u0648\u0646 \u0639\u062f\u062f\u0627\u064b \u0635\u062d\u064a\u062d\u0627\u064b \u0645\u0648\u062c\u0628\u0627\u064b \u0644\u0627 \u064a\u062a\u062c\u0627\u0648\u0632 {max}."
MSG_CAPACITY_CONFLICT = "\u0627\u0644\u0633\u0639\u0629 \u064a\u062c\u0628 \u0623\u0646 \u062a\u0633\u0627\u0648\u064a \u0627\u0644\u062d\u062f \u0627\u0644\u0623\u0642\u0635\u0649 \u0644\u0644\u0636\u064a\u0648\u0641."
MSG_CAPACITY_REQUIRED = "\u0627\u0644\u0633\u0639\u0629 \u0645\u0637\u0644\u0648\u0628\u0629 \u0644\u0646\u0634\u0631 \u0647\u0630\u0647 \u0627\u0644\u062e\u062f\u0645\u0629."


def _positive_capacity(value):
    """int in 1..MAX_CAPACITY, otherwise None (rejects bool, str, float, 0, negatives)."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if 1 <= value <= MAX_CAPACITY else None


def get_effective_capacity(*, service):
    """Guest capacity: Service.capacity first, then details["max_guests"] (legacy halls)."""
    capacity = _positive_capacity(service.capacity)
    if capacity:
        return capacity
    return _positive_capacity((service.details or {}).get("max_guests"))


def resolve_capacity(*, capacity, max_guests, required=False):
    """Single capacity rule for forms and models. Returns the effective capacity or None.

    Raises ValidationError keyed by "capacity" or "max_guests".
    """
    errors = {}
    if capacity not in (None, "") and _positive_capacity(capacity) is None:
        errors["capacity"] = [MSG_BAD_CAPACITY.format(max=MAX_CAPACITY)]
    if max_guests not in (None, "") and _positive_capacity(max_guests) is None:
        errors["max_guests"] = [MSG_BAD_MAX_GUESTS.format(max=MAX_CAPACITY)]
    if errors:
        raise ValidationError(errors)

    cap = _positive_capacity(capacity)
    guests = _positive_capacity(max_guests)
    if cap and guests and cap != guests:
        raise ValidationError({"capacity": [MSG_CAPACITY_CONFLICT]})
    effective = cap or guests
    if required and not effective:
        raise ValidationError({"capacity": [MSG_CAPACITY_REQUIRED]})
    return effective


def validate_service_capacity(*, service, guests_count):
    guests = _as_int(guests_count, "عدد الضيوف")
    if guests < 1:
        raise ValidationError("عدد الضيوف يجب أن يكون 1 على الأقل.")
    capacity = get_effective_capacity(service=service)
    if capacity is not None and guests > capacity:
        raise ValidationError(
            f"عدد الضيوف ({guests}) يتجاوز سعة الخدمة ({capacity})."
        )
