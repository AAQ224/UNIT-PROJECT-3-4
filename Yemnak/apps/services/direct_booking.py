"""Prepare one service for the existing event review and booking submission."""
from django import forms
from django.contrib import messages
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from apps.accounts.decorators import customer_required
from apps.bookings.exceptions import BookingError
from apps.bookings.models import Booking
from apps.bookings.selectors import ACTIVE_STATUSES
from apps.bookings.services import build_venue_snapshot, run_write_transaction
from apps.events.category_mapping import VENUE_SLUGS, get_category_slugs_for_need, is_venue_category
from apps.events.event_services import _get_current_customer, _get_owned_event
from apps.events.models import Event, EventNeed, NEEDS_BY_EVENT_TYPE
from apps.events.needs import ensure_event_needs
from apps.events.selection_services import add_event_service, update_event_service_quantity

from .availability import get_available_services, today_in_riyadh, validate_service_availability
from .event_maps import validate_event_maps_url
from .models import Service, ServiceImage
from .pricing import (
    MAX_CAPACITY, MAX_QUANTITY, MAX_HOURS, calculate_service_total,
    get_effective_capacity, resolve_quantity, validate_service_capacity,
)
from .public_calendar import get_own_day_bookings, parse_booking_date


DRAFT_SALT = "services.direct-venue"
DRAFT_MAX_AGE = 30 * 60


def booking_city(service):
    return (service.city or "").strip() or "الرياض"


def eligible_events(actor, day, service):
    base = Event.objects.filter(
        owner=actor, date=day,
        city__iexact=booking_city(service),
    )
    if is_venue_category(service.category):
        return base.filter(venue_choice="platform", bookings__isnull=True)
    private_ids = base.filter(venue_choice="private").exclude(location="", location_maps_url="").values("pk")
    platform_ids = base.filter(
        venue_choice="platform",
        bookings__service__category__slug__in=VENUE_SLUGS,
        bookings__status__in=[Booking.Status.CONFIRMED, Booking.Status.COMPLETED],
    ).values("pk")
    from django.db.models import Q
    return base.filter(Q(pk__in=private_ids) | Q(pk__in=platform_ids)).order_by("title", "pk")


def venue_options(*, day, city, guests):
    queryset = Service.objects.public().filter(
        category__slug__in=VENUE_SLUGS, city__iexact=city
    ).exclude(address="").select_related("category", "provider").prefetch_related(
        Prefetch("images", queryset=ServiceImage.objects.order_by("-is_cover", "order", "id"), to_attr="venue_images")
    )
    result = []
    for venue in get_available_services(queryset=queryset, date=day):
        try:
            validate_service_capacity(service=venue, guests_count=guests)
        except ValidationError:
            continue
        units = Service.PricingUnit
        venue.quantity_kind = {
            units.PER_HOUR: "hour",
            units.PER_ITEM: "item",
            units.PER_GUEST: "guest",
        }.get(venue.pricing_unit, "fixed")
        venue.quantity_limit = MAX_HOURS if venue.quantity_kind == "hour" else MAX_QUANTITY
        venue.unit_cents = int(venue.base_price * 100)
        venue.effective_capacity = get_effective_capacity(service=venue)
        venue.card_image = venue.venue_images[0] if venue.venue_images else None
        result.append(venue)
    return result


def render_venue_step(request, *, service, day, data, options, draft, selected_venue_id=None):
    quantity = resolve_quantity(
        service=service, guests_count=data["guests_count"], requested_quantity=data.get("quantity")
    )
    service_total = calculate_service_total(unit_price=service.base_price, quantity=quantity)
    return render(request, "services/direct_venue.html", {
        "service": service, "day": day, "venues": options, "draft": draft,
        "city": data["city"], "guests": data["guests_count"],
        "service_total": service_total, "service_cents": int(service_total * 100),
        "has_manual_venues": any(v.quantity_kind in ("hour", "item") for v in options),
        "selected_venue_id": selected_venue_id,
    })


class DirectBookingForm(forms.Form):
    event = forms.ModelChoiceField(
        label="مناسبة موجودة (اختياري)",
        queryset=Event.objects.none(), required=False,
        empty_label="إنشاء مناسبة جديدة",
    )
    title = forms.CharField(label="اسم المناسبة", max_length=150, required=False)
    event_type = forms.ChoiceField(label="نوع المناسبة", choices=Event.EVENT_TYPES, required=False)
    venue_choice = forms.ChoiceField(
        label="أين ستكون المناسبة؟", choices=[("private", "عندي موقع"), ("platform", "أحتاج قاعة أو شاليه")],
        widget=forms.RadioSelect, required=False,
    )
    location = forms.CharField(label="عنوان الموقع (اختياري)", max_length=200, required=False)
    location_maps_url = forms.URLField(
        label="رابط خرائط قوقل", max_length=2048, required=False, validators=[validate_event_maps_url],
        assume_scheme="https",
    )
    guests_count = forms.IntegerField(label="عدد الضيوف", min_value=1, max_value=MAX_CAPACITY, required=False)
    quantity = forms.IntegerField(label="الكمية", min_value=1, max_value=MAX_QUANTITY, required=False)

    def __init__(self, *args, actor, service, day, **kwargs):
        super().__init__(*args, **kwargs)
        self.service = service
        self.fields["event"].queryset = eligible_events(actor, day, service)
        self.is_venue = is_venue_category(service.category)
        units = Service.PricingUnit
        if self.is_venue:
            for name in ("location", "location_maps_url", "venue_choice"):
                self.fields.pop(name)
        if service.pricing_unit == units.PER_HOUR:
            self.fields["quantity"].label = "عدد الساعات"
            self.fields["quantity"].max_value = MAX_HOURS
            self.fields["quantity"].validators.append(MaxValueValidator(MAX_HOURS))
            self.fields["quantity"].required = True
        elif service.pricing_unit == units.PER_ITEM:
            self.fields["quantity"].label = "عدد القطع"
            self.fields["quantity"].required = True
        else:
            self.fields.pop("quantity")
        for field in self.fields.values():
            if not isinstance(field.widget, forms.RadioSelect):
                field.widget.attrs["class"] = "pv-input"

    def clean(self):
        data = super().clean()
        data["city"] = booking_city(self.service)
        if not data.get("event") and not self.errors.get("event"):
            required = ["title", "event_type", "guests_count"]
            if not self.is_venue:
                required.append("venue_choice")
                if data.get("venue_choice") == "private":
                    required.append("location_maps_url")
                if data.get("venue_choice") == "platform" and "venue" not in NEEDS_BY_EVENT_TYPE.get(data.get("event_type"), []):
                    self.add_error("venue_choice", "نوع المناسبة لا يدعم اختيار قاعة.")
            for name in required:
                if not data.get(name) and name not in self.errors:
                    self.add_error(name, "هذا الحقل مطلوب للمناسبة الجديدة.")
        return data


def mark_needed(event, service):
    codes = [
        code for code in NEEDS_BY_EVENT_TYPE.get(event.event_type, [])
        if service.category.slug in get_category_slugs_for_need(code)
    ]
    if not codes:
        raise ValidationError("هذه الخدمة لا تناسب نوع المناسبة المحدد.")
    for code in codes:
        EventNeed.objects.update_or_create(
            event=event, category=code, defaults={"status": "needed"}
        )


def prepare_direct_booking(*, actor, service_id, day, data, venue_id=None, venue_quantity=1):
    def operation():
        customer = _get_current_customer(actor)
        service = get_object_or_404(
            Service.objects.public().select_related("category", "provider"), pk=service_id
        )
        validate_service_availability(service=service, date=day)
        if get_own_day_bookings(actor=customer, service=service, day=day).filter(
            status__in=ACTIVE_STATUSES
        ).exists():
            raise ValidationError("لديك حجز نشط لهذه الخدمة في هذا التاريخ.")

        existing = bool(data.get("event"))
        is_venue = is_venue_category(service.category)
        if existing:
            event = _get_owned_event(actor=customer, event_id=data["event"].pk)
            if not eligible_events(customer, day, service).filter(pk=event.pk).exists() or event.date != day:
                raise ValidationError("تغيرت المناسبة أو لم يعد موقعها مؤكداً.")
        else:
            choice = "platform" if is_venue else data["venue_choice"]
            event = Event(
                owner=customer, title=data["title"], event_type=data["event_type"],
                date=day, city=booking_city(service), guests_count=data["guests_count"],
                venue_choice=choice,
                coordinated_booking=(choice == "platform" and not is_venue),
                location=data.get("location", "") if choice == "private" else "",
                location_maps_url=data.get("location_maps_url", "") if choice == "private" else "",
            )
            if choice == "private" and not event.location_maps_url:
                raise ValidationError("أدخل رابط موقع المناسبة.")
            if choice == "private" and not event.location:
                event.location = "موقع محدد في خرائط قوقل"
            event.full_clean()
            event.save()
            ensure_event_needs(event)
            if choice == "platform" and not is_venue:
                venue = Service.objects.public().select_related("category", "provider").filter(
                    pk=venue_id, category__slug__in=VENUE_SLUGS, city__iexact=event.city
                ).first()
                if venue is None:
                    raise ValidationError("اختر قاعة أو شاليهاً متاحاً في مدينة المناسبة.")
                mark_needed(event, venue)
                add_event_service(actor=customer, event=event, service=venue, quantity=venue_quantity)

        mark_needed(event, service)
        selected = event.selected_services.filter(service=service).first()
        if selected:
            update_event_service_quantity(
                actor=customer, selection=selected, quantity=data.get("quantity")
            )
        else:
            add_event_service(
                actor=customer, event=event, service=service, quantity=data.get("quantity")
            )
        build_venue_snapshot(event=event)
        return event

    return run_write_transaction(operation)


def review_redirect(event, service, *, existing):
    url = reverse("events:journey_review", args=[event.pk])
    if existing:
        url += f"?direct_service={service.pk}"
    return redirect(url)


@customer_required
@require_http_methods(["GET", "POST"])
def direct_booking(request, pk):
    service = get_object_or_404(
        Service.objects.public().select_related("category", "provider"), pk=pk
    )
    day = parse_booking_date(request.GET.get("date"))
    if day is None or day < today_in_riyadh():
        messages.error(request, "اختر تاريخاً صالحاً من تقويم الخدمة.")
        return redirect("services:detail", pk=pk)
    try:
        validate_service_availability(service=service, date=day)
    except (ValidationError, BookingError):
        messages.error(request, "هذا التاريخ غير متاح للحجز.")
        return redirect("services:detail", pk=pk)

    own = get_own_day_bookings(actor=request.user, service=service, day=day).filter(status__in=ACTIVE_STATUSES).first()
    if own:
        return redirect("bookings:detail", pk=own.pk)

    # The venue step carries only the new event details in a signed POST token.
    # No event is written until the customer chooses the venue.
    if request.method == "POST" and request.POST.get("stage") == "venue":
        try:
            draft = signing.loads(request.POST.get("draft", ""), salt=DRAFT_SALT, max_age=DRAFT_MAX_AGE)
            if draft["actor"] != request.user.pk or draft["service"] != pk or draft["day"] != day.isoformat():
                raise signing.BadSignature
        except (signing.BadSignature, KeyError, TypeError):
            messages.error(request, "انتهت صلاحية اختيار المكان. أعد إدخال البيانات.")
            return redirect(request.path + "?date=" + day.isoformat())
        form = DirectBookingForm(draft["data"], actor=request.user, service=service, day=day)
        if not form.is_valid() or form.cleaned_data.get("event") or form.cleaned_data.get("venue_choice") != "platform":
            messages.error(request, "راجع بيانات المناسبة.")
            return redirect(request.path + "?date=" + day.isoformat())
        data = form.cleaned_data
        options = venue_options(day=day, city=data["city"], guests=data["guests_count"])
        venue_id = None
        try:
            venue_id = int(request.POST.get("venue_id", ""))
            selected_venue = next((item for item in options if item.pk == venue_id), None)
            if selected_venue is None:
                raise ValueError
            quantity = resolve_quantity(
                service=selected_venue,
                guests_count=data["guests_count"],
                requested_quantity=request.POST.get("venue_quantity"),
            )
            event = prepare_direct_booking(
                actor=request.user, service_id=pk, day=day, data=data,
                venue_id=venue_id, venue_quantity=quantity,
            )
        except (ValueError, TypeError):
            messages.error(request, "اختر مكاناً متاحاً وكمية صحيحة.")
        except (ValidationError, BookingError) as error:
            messages.error(request, " ".join(error.messages) if isinstance(error, ValidationError) else error.message)
        else:
            return review_redirect(event, service, existing=False)
        return render_venue_step(
            request, service=service, day=day, data=data, options=options,
            draft=request.POST.get("draft"), selected_venue_id=venue_id,
        )

    form = DirectBookingForm(
        request.POST if request.method == "POST" else None,
        actor=request.user, service=service, day=day,
        initial={"event_type": "other", "quantity": 1, "venue_choice": "private"},
    )
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        if not data.get("event") and not form.is_venue and data["venue_choice"] == "platform":
            draft = signing.dumps({
                "actor": request.user.pk, "service": pk, "day": day.isoformat(),
                "data": {key: value for key, value in data.items() if key != "event"},
            }, salt=DRAFT_SALT)
            return render_venue_step(
                request, service=service, day=day, data=data,
                options=venue_options(day=day, city=data["city"], guests=data["guests_count"]),
                draft=draft,
            )
        try:
            event = prepare_direct_booking(actor=request.user, service_id=pk, day=day, data=data)
        except (ValidationError, BookingError) as error:
            for message in error.messages if isinstance(error, ValidationError) else [error.message]:
                form.add_error(None, message)
        else:
            messages.success(request, "تم اختيار الخدمة. راجع التكلفة ثم أرسل طلب الحجز.")
            return review_redirect(event, service, existing=bool(data.get("event")))
    return render(request, "services/direct_booking.html", {
        "service": service, "day": day, "form": form,
        "has_events": form.fields["event"].queryset.exists(),
    })
