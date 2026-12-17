
import calendar

from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db.models import Count
from django.utils.http import urlencode

from apps.bookings.models import Booking
from apps.bookings.selectors import BLOCKING_STATUSES
from apps.services.availability import (
    blocked_dates,
    today_in_riyadh,
)
from apps.services.models import Service
from apps.services.pricing import (
    CAPACITY_REQUIRED_SLUGS,
    CURRENCY,
    MAX_CAPACITY,
    MAX_HOURS,
    MAX_QUANTITY,
    calculate_service_total,
    get_effective_capacity,
    resolve_capacity,
    resolve_quantity,
)


# ==========================================
# PRICING REPORT
# ==========================================

PRICING_RULES = {
    Service.PricingUnit.PER_EVENT: (
        "السعر لكل مناسبة، والكمية ثابتة على 1."
    ),
    Service.PricingUnit.PER_DAY: (
        "السعر لكل يوم، والكمية ثابتة على 1."
    ),
    Service.PricingUnit.PER_GUEST: (
        f"السعر لكل ضيف، والكمية تعتمد على عدد الضيوف "
        f"من 1 إلى {MAX_QUANTITY:,}."
    ),
    Service.PricingUnit.PER_HOUR: (
        f"السعر لكل ساعة، من 1 إلى {MAX_HOURS} ساعة."
    ),
    Service.PricingUnit.PER_ITEM: (
        f"السعر لكل قطعة، من 1 إلى {MAX_QUANTITY:,}."
    ),
}


def get_service_pricing_report(service):
    unit = service.pricing_unit
    errors = []
    examples = []

    example_quantities = {
        Service.PricingUnit.PER_EVENT: [1],
        Service.PricingUnit.PER_DAY: [1],
        Service.PricingUnit.PER_GUEST: [10, 50, 100],
        Service.PricingUnit.PER_HOUR: [1, 4, 8],
        Service.PricingUnit.PER_ITEM: [1, 5, 10],
    }

    if unit not in PRICING_RULES:
        errors.append("وحدة التسعير غير صالحة.")

    elif service.base_price < 0:
        errors.append("السعر الأساسي لا يمكن أن يكون سالبًا.")

    else:
        capacity = get_service_capacity_report(service)
        effective_capacity = capacity["effective_capacity"]

        for requested in example_quantities[unit]:

            if unit == Service.PricingUnit.PER_GUEST:
                if (
                    effective_capacity is not None
                    and requested > effective_capacity
                ):
                    continue

            try:
                quantity = resolve_quantity(
                    service=service,
                    guests_count=requested,
                    requested_quantity=requested,
                )

                total = calculate_service_total(
                    unit_price=service.base_price,
                    quantity=quantity,
                )

            except ValidationError as error:
                errors.extend(error.messages)
                continue

            examples.append({
                "quantity": quantity,
                "total": total,
                "formatted_total": f"{total:,.2f}",
            })

    return {
        "currency": CURRENCY,
        "currency_label": "ر.س",
        "base_price": service.base_price,
        "formatted_price": f"{service.base_price:,.2f}",
        "pricing_unit": unit,
        "pricing_unit_label": (
            service.get_pricing_unit_display()
        ),
        "pricing_rule": PRICING_RULES.get(
            unit,
            "وحدة تسعير غير معروفة.",
        ),
        "examples": examples,
        "is_valid": not errors,
        "errors": errors,
    }


# ==========================================
# CAPACITY REPORT
# ==========================================

def get_service_capacity_report(service):
    details = service.details

    details_is_valid = isinstance(details, dict)

    max_guests = (
        details.get("max_guests")
        if details_is_valid
        else None
    )

    recorded_capacity = service.capacity

    errors = []

    effective_capacity = None

    if details_is_valid:
        effective_capacity = get_effective_capacity(
            service=service
        )
    else:
        errors.append(
            "بنية تفاصيل الخدمة غير صالحة."
        )

    is_required = (
        service.category.slug
        in CAPACITY_REQUIRED_SLUGS
    )

    try:
        resolve_capacity(
            capacity=recorded_capacity,
            max_guests=max_guests,
            required=False,
        )

    except ValidationError as error:
        errors.extend(error.messages)

    publication_errors = list(errors)

    if is_required and effective_capacity is None:
        publication_errors.append(
            "السعة مطلوبة لنشر هذه الخدمة."
        )

    if effective_capacity is None:
        source = "none"
        source_label = "غير محددة"

    elif (
        type(recorded_capacity) is int
        and recorded_capacity == effective_capacity
    ):
        source = "capacity"
        source_label = "حقل السعة الأساسي"

    else:
        source = "max_guests"
        source_label = "الحد الأقصى للضيوف في تفاصيل التصنيف"

    return {
        "recorded_capacity": recorded_capacity,
        "max_guests": max_guests,
        "effective_capacity": effective_capacity,
        "has_capacity": effective_capacity is not None,
        "source": source,
        "source_label": source_label,
        "is_required_for_publication": is_required,
        "max_allowed_capacity": MAX_CAPACITY,
        "is_valid": not errors,
        "errors": errors,
        "publication_errors": publication_errors,
        "meets_publication_requirements": (
            not publication_errors
        ),
    }


# ==========================================
# LOCATION REPORT
# ==========================================

def get_service_location_report(service):
    latitude = service.latitude
    longitude = service.longitude

    has_latitude = latitude is not None
    has_longitude = longitude is not None

    errors = []

    if has_latitude != has_longitude:
        errors.append(
            "يجب تحديد خط العرض وخط الطول معًا."
        )

    latitude_valid = (
        has_latitude
        and latitude.is_finite()
        and Decimal("-90") <= latitude <= Decimal("90")
    )

    longitude_valid = (
        has_longitude
        and longitude.is_finite()
        and Decimal("-180") <= longitude <= Decimal("180")
    )

    if has_latitude and not latitude_valid:
        errors.append("خط العرض غير صالح.")

    if has_longitude and not longitude_valid:
        errors.append("خط الطول غير صالح.")

    has_coordinates = (
        latitude_valid and longitude_valid
    )

    radius = service.coverage_radius_km

    if radius is not None and not 1 <= radius <= 500:
        errors.append("نطاق التغطية غير صالح.")

    maps_url = ""

    if has_coordinates:
        query = urlencode({
            "api": 1,
            "query": (
                f"{latitude:.6f},"
                f"{longitude:.6f}"
            ),
        })

        maps_url = (
            f"https://www.google.com/maps/search/?{query}"
        )

    return {
        "city": service.city,
        "address": service.address,
        "has_city": bool((service.city or "").strip()),
        "has_address": bool((service.address or "").strip()),
        "latitude": latitude,
        "longitude": longitude,
        "formatted_latitude": (
            f"{latitude:.6f}"
            if has_latitude
            else "—"
        ),
        "formatted_longitude": (
            f"{longitude:.6f}"
            if has_longitude
            else "—"
        ),
        "has_coordinates": has_coordinates,
        "coverage_radius_km": radius,
        "has_coverage_radius": radius is not None,
        "maps_url": maps_url,
        "is_valid": not errors,
        "errors": errors,
    }


# ==========================================
# CALENDAR CONFIGURATION
# ==========================================

MONTH_NAMES = (
    "",
    "يناير",
    "فبراير",
    "مارس",
    "أبريل",
    "مايو",
    "يونيو",
    "يوليو",
    "أغسطس",
    "سبتمبر",
    "أكتوبر",
    "نوفمبر",
    "ديسمبر",
)

WEEKDAY_NAMES = (
    "الأحد",
    "الاثنين",
    "الثلاثاء",
    "الأربعاء",
    "الخميس",
    "الجمعة",
    "السبت",
)

MIN_CALENDAR_YEAR = 1900
MAX_CALENDAR_YEAR = 2100

CALENDAR_STATUS_LABELS = {
    "available": "متاح",
    "booked": "محجوز",
    "blocked": "محظور يدويًا",
    "past": "تاريخ سابق",
    "unavailable": "الخدمة غير مؤهلة للحجز",
}


def resolve_calendar_month(*, year=None, month=None, today=None):
    today = today or today_in_riyadh()

    try:
        year = int(year)
        month = int(month)

        if not MIN_CALENDAR_YEAR <= year <= MAX_CALENDAR_YEAR:
            raise ValueError

        return date(year, month, 1)

    except (TypeError, ValueError, OverflowError):
        return today.replace(day=1)


# ==========================================
# AVAILABILITY CALENDAR
# ==========================================

def get_service_availability_report(
    service,
    *,
    year=None,
    month=None,
    today=None,
):
    today = today or today_in_riyadh()

    first_day = resolve_calendar_month(
        year=year,
        month=month,
        today=today,
    )

    days_in_month = calendar.monthrange(
        first_day.year,
        first_day.month,
    )[1]

    last_day = first_day.replace(
        day=days_in_month
    )

    # Query 1: service eligibility.

    is_publicly_visible = (
        Service.objects.public()
        .filter(pk=service.pk)
        .exists()
    )

    # Query 2: manually blocked dates.

    manual_blocks = blocked_dates(
        service=service,
        start=first_day,
        end=last_day,
    )

    # Query 3: confirmed and completed bookings.

    occupied_dates = set(
        Booking.objects.filter(
            service=service,
            event_date__range=(first_day, last_day),
            status__in=BLOCKING_STATUSES,
        )
        .order_by()
        .values_list("event_date", flat=True)
        .distinct()
    )

    # Query 4: pending requests grouped by date.

    pending_rows = (
        Booking.objects.filter(
            service=service,
            event_date__range=(first_day, last_day),
            status=Booking.Status.PENDING,
        )
        .order_by()
        .values("event_date")
        .annotate(total=Count("pk"))
    )

    pending_counts = {
        row["event_date"]: row["total"]
        for row in pending_rows
    }

    statistics = {
        "total_days": days_in_month,
        "available_days": 0,
        "booked_days": 0,
        "blocked_days": 0,
        "past_days": 0,
        "unavailable_days": 0,
        "pending_requests": sum(
            pending_counts.values()
        ),
        "pending_days": len(pending_counts),
        "conflicting_days": len(
            manual_blocks & occupied_dates
        ),
    }

    month_calendar = calendar.Calendar(
        firstweekday=calendar.SUNDAY
    )

    weeks = []

    for week in month_calendar.monthdayscalendar(
        first_day.year,
        first_day.month,
    ):
        cells = []

        for day_number in week:

            if day_number == 0:
                cells.append({
                    "is_empty": True,
                })
                continue

            current_date = first_day.replace(
                day=day_number
            )

            is_booked = current_date in occupied_dates
            is_blocked = current_date in manual_blocks
            is_past = current_date < today

            pending_count = pending_counts.get(
                current_date,
                0,
            )

            # Bookings remain visible for historical
            # dates and hidden services.

            if is_booked:
                status = "booked"

            elif is_blocked:
                status = "blocked"

            elif is_past:
                status = "past"

            elif not is_publicly_visible:
                status = "unavailable"

            else:
                status = "available"

            statistics[f"{status}_days"] += 1

            cells.append({
                "is_empty": False,
                "date": current_date,
                "day": day_number,
                "status": status,
                "status_label": (
                    CALENDAR_STATUS_LABELS[status]
                ),
                "is_today": current_date == today,
                "is_past": is_past,
                "is_booked": is_booked,
                "is_blocked": is_blocked,
                "has_pending": pending_count > 0,
                "pending_count": pending_count,
                "has_conflict": (
                    is_booked and is_blocked
                ),
            })

        weeks.append(cells)

    previous_month = (
        first_day - timedelta(days=1)
    ).replace(day=1)

    next_month = (
        last_day + timedelta(days=1)
    ).replace(day=1)

    return {
        "year": first_day.year,
        "month": first_day.month,
        "month_name": MONTH_NAMES[first_day.month],
        "month_label": (
            f"{MONTH_NAMES[first_day.month]} "
            f"{first_day.year}"
        ),
        "first_day": first_day,
        "last_day": last_day,
        "today": today,
        "weekday_names": WEEKDAY_NAMES,
        "weeks": weeks,
        "statistics": statistics,
        "is_publicly_visible": is_publicly_visible,
        "has_conflicts": (
            statistics["conflicting_days"] > 0
        ),
        "previous_year": previous_month.year,
        "previous_month": previous_month.month,
        "next_year": next_month.year,
        "next_month": next_month.month,
        "has_previous_month": (
            previous_month.year >= MIN_CALENDAR_YEAR
        ),
        "has_next_month": (
            next_month.year <= MAX_CALENDAR_YEAR
        ),
        "current_year": today.year,
        "current_month": today.month,
        "is_current_month": (
            first_day.year == today.year
            and first_day.month == today.month
        ),
    }
