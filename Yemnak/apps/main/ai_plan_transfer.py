"""Accept a signed quote using the existing event and selection services."""
from decimal import Decimal
from uuid import uuid4

from django import forms
from django.contrib import messages
from django.core import signing
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from apps.accounts.decorators import customer_required
from apps.bookings.exceptions import BookingError
from apps.bookings.services import build_venue_snapshot, run_write_transaction
from apps.events.category_mapping import get_category_slugs_for_need
from apps.events.event_services import _get_current_customer
from apps.events.models import Event, NEEDS_BY_EVENT_TYPE
from apps.events.needs import ensure_event_needs
from apps.events.selection_services import add_event_service
from apps.services.availability import today_in_riyadh
from apps.services.event_maps import validate_event_maps_url
from apps.services.models import Service
from apps.services.pricing import calculate_service_total, resolve_quantity, validate_service_capacity

SALT = "yemnak.ai.planner.quote.v1"
MAX_AGE = 1800


def make_quote(actor, data, options):
    return signing.dumps({
        "nonce": uuid4().hex, "owner": actor.pk,
        "event_type": data["event_type"], "date": data["date"].isoformat(),
        "guests": data["guests"], "budget": str(data["budget"]),
        "venue": data["venue"], "hours": data["hours"],
        "options": [{
            "id": o.service.pk, "need": o.need, "quantity": o.quantity,
            "unit": o.service.pricing_unit, "price": str(o.service.base_price),
            "total": str(o.total), "provider": o.service.provider_id,
        } for o in options],
    }, salt=SALT, compress=True)


class AcceptanceForm(forms.Form):
    title = forms.CharField(label="اسم المناسبة", max_length=150)
    location = forms.CharField(label="عنوان المناسبة", max_length=200, required=False)
    location_maps_url = forms.URLField(label="رابط خرائط قوقل", max_length=2048, required=False,
                                        validators=[validate_event_maps_url], assume_scheme="https")

    def __init__(self, *args, venue, **kwargs):
        super().__init__(*args, **kwargs)
        if venue != "private":
            self.fields.pop("location")
            self.fields.pop("location_maps_url")
        else:
            self.fields["location_maps_url"].required = True


def selected_quotes(quote, posted):
    options = {row["id"]: row for row in quote["options"]}
    chosen = []
    seen = set()
    for need in NEEDS_BY_EVENT_TYPE.get(quote["event_type"], []):
        if need == "venue" and quote["venue"] != "platform":
            continue
        values = posted.getlist(f"choice_{need}")
        if len(values) > 1:
            raise ValidationError("اختر خدمة واحدة لكل احتياج.")
        value = values[0] if values else ""
        if not value:
            continue
        if not value.isascii() or not value.isdigit() or len(value) > 20:
            raise ValidationError("اختيار غير صالح.")
        pk = int(value)
        item = options.get(pk)
        if not item or item["need"] != need or pk in seen:
            raise ValidationError("أحد الاختيارات ليس ضمن الخطة المراجعة.")
        seen.add(pk)
        chosen.append(item)
    if not chosen:
        raise ValidationError("اختر خدمة واحدة على الأقل.")
    if quote["venue"] == "platform" and not any(r["need"] == "venue" for r in chosen):
        raise ValidationError("اختر قاعة أو شاليهاً قبل اعتماد الخطة، أو أعد التخطيط بموقع خاص.")
    if sum((Decimal(r["total"]) for r in chosen), Decimal("0")) > Decimal(quote["budget"]):
        raise ValidationError("الاختيارات تتجاوز الميزانية. عدّل الخطة.")
    return chosen


def import_event(*, actor, quote, chosen, details):
    def operation():
        customer = _get_current_customer(actor)
        from datetime import date
        day = date.fromisoformat(quote["date"])
        if day < today_in_riyadh():
            raise ValidationError("انتهى تاريخ المناسبة.")
        event = Event(
            owner=customer, title=details["title"], event_type=quote["event_type"],
            date=day, city="الرياض", guests_count=quote["guests"],
            budget=Decimal(quote["budget"]), venue_choice=quote["venue"], coordinated_booking=True,
            location=(details.get("location") or "موقع محدد في خرائط قوقل") if quote["venue"] == "private" else "",
            location_maps_url=details.get("location_maps_url", "") if quote["venue"] == "private" else "",
        )
        event.full_clean()
        event.save()
        ensure_event_needs(event)
        total = Decimal("0")
        for row in chosen:
            service = Service.objects.public().select_related("category", "provider").filter(pk=row["id"]).first()
            if service is None or service.city.strip().lower() != event.city.strip().lower():
                raise ValidationError("إحدى الخدمات لم تعد متاحة. أعد التخطيط.")
            if service.category.slug not in get_category_slugs_for_need(row["need"]):
                raise ValidationError("تغير تصنيف إحدى الخدمات. أعد التخطيط.")
            validate_service_capacity(service=service, guests_count=event.guests_count)
            if service.pricing_unit == Service.PricingUnit.PER_ITEM:
                raise ValidationError("تغيرت وحدة التسعير. أعد التخطيط.")
            qty = resolve_quantity(service=service, guests_count=event.guests_count,
                                   requested_quantity=quote["hours"] if service.pricing_unit == Service.PricingUnit.PER_HOUR else None)
            line = calculate_service_total(unit_price=service.base_price, quantity=qty)
            if (qty != row["quantity"] or service.pricing_unit != row["unit"]
                or service.base_price != Decimal(row["price"]) or line != Decimal(row["total"])
                or service.provider_id != row["provider"]):
                raise ValidationError("تغير سعر أو بيانات إحدى الخدمات. أعد التخطيط لمراجعة السعر الجديد.")
            if event.needs.filter(category=row["need"]).update(status="needed") != 1:
                raise ValidationError("احتياج غير صالح للمناسبة.")
            add_event_service(actor=customer, event=event, service=service, quantity=qty)
            total += line
        if total > event.budget:
            raise ValidationError("تجاوزت الخطة الميزانية.")
        # Ensure location is compatible with the real booking review before committing.
        build_venue_snapshot(event=event)
        return event
    return run_write_transaction(operation)


@customer_required
@require_POST
def accept_plan(request):
    try:
        quote = signing.loads(request.POST.get("quote", ""), salt=SALT, max_age=MAX_AGE)
        if quote["owner"] != request.user.pk:
            raise ValidationError("هذه الخطة لا تخص حسابك.")
        key = f"yemnak-ai-accepted:{request.user.pk}:{quote['nonce']}"
        cached = cache.get(key)
        if isinstance(cached, int) and cached > 0 and Event.objects.filter(pk=cached, owner=request.user).exists():
            return redirect("events:journey_services", pk=cached)
        form = AcceptanceForm(request.POST, venue=quote["venue"])
        if not form.is_valid():
            raise ValidationError([str(e) for errors in form.errors.values() for e in errors])
        chosen = selected_quotes(quote, request.POST)
        if not cache.add(key, "processing", timeout=MAX_AGE):
            raise ValidationError("يتم اعتماد الخطة الآن أو سبق اعتمادها.")
        try:
            event = import_event(actor=request.user, quote=quote, chosen=chosen, details=form.cleaned_data)
        except Exception:
            cache.delete(key)
            raise
        cache.set(key, event.pk, timeout=MAX_AGE)
        messages.success(request, "تم حفظ خطتك كمناسبة. راجع الخدمات ثم أرسل طلبات الحجز بنفسك.")
        return redirect("events:journey_services", pk=event.pk)
    except signing.BadSignature:
        messages.error(request, "انتهت صلاحية الخطة أو تغيرت. أنشئ اقتراحاً جديداً.")
    except ValidationError as error:
        for message in error.messages:
            messages.error(request, message)
    except BookingError as error:
        messages.error(request, error.message)
    return redirect("main:ai_planner")
