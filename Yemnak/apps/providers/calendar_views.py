from datetime import date

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.urls import reverse

from apps.accounts.decorators import provider_required
from apps.bookings.models import Booking
from apps.services.availability import set_service_availability, today_in_riyadh
from apps.services.models import Service, ServiceAvailability
from apps.services.provider_views import visibility_note

from .calendar_grid import (
    AVAILABLE,
    BLOCKED,
    BOOKED,
    INELIGIBLE,
    PAST,
    build_month,
    day_bookings,
    is_eligible,
    month_label,
    month_value,
    parse_month,
    shift_month,
)
from .models import ProviderProfile

State = ServiceAvailability.State

MSG_BLOCKED = "\u062a\u0645 \u062d\u0638\u0631 \u0627\u0644\u064a\u0648\u0645."
MSG_OPENED = "\u062a\u0645 \u0641\u062a\u062d \u0627\u0644\u064a\u0648\u0645."
MSG_BAD_DATE = "\u062a\u0627\u0631\u064a\u062e \u063a\u064a\u0631 \u0635\u0627\u0644\u062d."
MSG_NO_SERVICE = "\u0627\u0644\u062e\u062f\u0645\u0629 \u063a\u064a\u0631 \u0645\u0648\u062c\u0648\u062f\u0629."

STATE_LABELS = {
    AVAILABLE: "متاح",
    BOOKED: "محجوز",
    BLOCKED: "محظور",
    PAST: "سابق",
    INELIGIBLE: "غير مؤهل",
}
STATE_NOTES = {
    AVAILABLE: "هذا اليوم متاح للحجز.",
    BOOKED: "هذا اليوم محجوز.",
    BLOCKED: "هذا اليوم محظور يدوياً.",
    PAST: "يوم سابق.",
    INELIGIBLE: "الخدمة غير مؤهلة للحجز.",
}


def _owned_services(user):
    profile = ProviderProfile.objects.filter(user=user).first()
    if profile is None:
        return Service.objects.none()
    return (
        Service.objects.filter(provider=profile)
        .exclude(status=Service.Status.ARCHIVED)
        .order_by("name")
    )


def _calendar_url(service, month, day=None):
    url = f"{reverse('providers:calendar')}?service={service.pk}&month={month}"
    if day is not None:
        url += f"&day={day.isoformat()}"
    return url


def _selected_day(raw, first, today):
    try:
        day = date.fromisoformat(raw)
    except (TypeError, ValueError):
        day = None
    if day is None or (day.year, day.month) != (first.year, first.month):
        same_month = (today.year, today.month) == (first.year, first.month)
        day = today if same_month else first
    return day


def _find_cell(rows, day):
    for row in rows:
        for cell in row:
            if cell["date"] == day and cell["in_month"]:
                return cell
    return None


def _selected_panel(service, rows, day):
    cell = _find_cell(rows, day)
    state = cell["state"] if cell else AVAILABLE
    bookings = day_bookings(service=service, day=day)
    pending = sum(1 for b in bookings if b.status == Booking.Status.PENDING)
    can_toggle = state in (AVAILABLE, BLOCKED, INELIGIBLE)
    return {
        "iso": day.isoformat(),
        "state": state,
        "label": STATE_LABELS[state],
        "note": STATE_NOTES[state],
        "bookings": bookings,
        "pending": pending,
        "can_toggle": can_toggle,
        "next_state": State.AVAILABLE if state == BLOCKED else State.BLOCKED,
    }


@provider_required
def calendar(request):
    services = _owned_services(request.user)

    if request.method == "POST":
        return _handle_post(request, services)

    raw = request.GET.get("service", "")
    service = None
    if raw.isdigit():
        service = services.filter(pk=int(raw)).first()
    if service is None:
        service = services.first()

    today = today_in_riyadh()
    first = parse_month(request.GET.get("month"))
    context = {
        "services": services,
        "service": service,
        "rows": [],
        "month_label": month_label(first),
        "month_value": month_value(first),
        "prev_month": month_value(shift_month(first, -1)),
        "next_month": month_value(shift_month(first, 1)),
        "today_month": month_value(today.replace(day=1)),
        "today_iso": today.isoformat(),
    }
    if service is not None:
        rows = build_month(service=service, first=first)
        eligible = is_eligible(service)
        selected_day = _selected_day(request.GET.get("day"), first, today)
        context.update({
            "rows": rows,
            "eligible": eligible,
            "ineligible_reason": "" if eligible else visibility_note(service),
            "selected": _selected_panel(service, rows, selected_day),
            "selected_iso": selected_day.isoformat(),
            "preview_url": reverse("providers:service_preview", args=[service.pk]),
        })
    return render(request, "providers/calendar.html", context)


def _handle_post(request, services):
    raw = request.POST.get("service", "")
    # Only the provider's own services are accepted: never fall back to another one.
    service = services.filter(pk=int(raw)).first() if raw.isdigit() else None
    if service is None:
        messages.error(request, MSG_NO_SERVICE)
        return redirect("providers:calendar")

    try:
        day = date.fromisoformat(request.POST.get("date", ""))
    except ValueError:
        messages.error(request, MSG_BAD_DATE)
        return redirect(_calendar_url(service, month_value(parse_month(None))))

    state = request.POST.get("state")
    try:
        set_service_availability(
            actor=request.user, service=service, date=day, state=state
        )
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    else:
        messages.success(
            request, MSG_BLOCKED if state == State.BLOCKED else MSG_OPENED
        )
    return redirect(_calendar_url(service, month_value(day.replace(day=1)), day))
