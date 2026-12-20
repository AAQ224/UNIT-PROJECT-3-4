from dataclasses import dataclass
from decimal import Decimal

from django import forms
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db.models import prefetch_related_objects
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from apps.accounts.decorators import customer_required
from apps.events.category_mapping import get_category_slugs_for_need
from apps.events.models import Event, EventNeed, NEEDS_BY_EVENT_TYPE
from apps.services.availability import get_available_services, today_in_riyadh
from apps.services.models import Service
from apps.services.pricing import calculate_service_total, resolve_quantity, validate_service_capacity

from . import gemini_client
from .ai_plan_transfer import make_quote

PRIORITY = ("venue", "catering", "hospitality", "photography", "decoration", "sound_lighting", "flowers", "folk_band")
LABELS = dict(EventNeed.CATEGORIES)


class PlannerForm(forms.Form):
    event_type = forms.ChoiceField(label="نوع المناسبة", choices=Event.EVENT_TYPES)
    date = forms.DateField(label="تاريخ المناسبة", widget=forms.DateInput(attrs={"type": "date"}))
    guests = forms.IntegerField(label="عدد الضيوف", min_value=1, max_value=10000)
    budget = forms.DecimalField(label="الميزانية (ر.س)", min_value=Decimal("1"), max_digits=10, decimal_places=2)
    venue = forms.ChoiceField(label="موقع المناسبة", choices=(("platform", "أحتاج قاعة أو شاليه"), ("private", "عندي موقع")))
    hours = forms.IntegerField(label="مدة المناسبة بالساعات", min_value=1, max_value=24, initial=4)

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("venue") == "platform" and cleaned.get("event_type") and "venue" not in NEEDS_BY_EVENT_TYPE.get(cleaned["event_type"], []):
            self.add_error("venue", "هذا النوع لا يدعم اختيار قاعة في رحلة المناسبة الحالية.")
        return cleaned

    def clean_date(self):
        day = self.cleaned_data["date"]
        if day < today_in_riyadh():
            raise forms.ValidationError("اختر اليوم أو تاريخًا مستقبليًا.")
        return day


@dataclass(frozen=True)
class Option:
    service: object
    need: str
    quantity: int
    total: Decimal

    def api_data(self):
        return {"id": self.service.pk, "need": self.need, "name": self.service.name[:120],
                "total": str(self.total), "quantity": self.quantity}

    @property
    def label(self):
        return LABELS[self.need]

    @property
    def cents(self):
        return int(self.total * 100)

    @property
    def formatted_total(self):
        return f"{self.total:,.2f}"


def collect_options(data):
    unit = Service.PricingUnit
    allowed = NEEDS_BY_EVENT_TYPE.get(data["event_type"], [])
    needs = [n for n in PRIORITY if n in allowed and (n != "venue" or data["venue"] == "platform")]
    candidates = []
    for need in needs:
        qs = Service.objects.public().filter(
            city__iexact="الرياض", category__slug__in=get_category_slugs_for_need(need),
            base_price__lte=data["budget"],
        ).select_related("category", "provider")
        qs = get_available_services(queryset=qs, date=data["date"])
        if need == "venue":
            qs = qs.exclude(address="")
        matching = []
        # Bound the size of catalog queries and the data sent to Gemini.
        for service in qs.order_by("base_price", "pk")[:100]:
            # Item-priced services may require different quantities; don't guess.
            if service.pricing_unit == unit.PER_ITEM:
                continue
            try:
                validate_service_capacity(service=service, guests_count=data["guests"])
                qty = resolve_quantity(service=service, guests_count=data["guests"],
                                       requested_quantity=data["hours"] if service.pricing_unit == unit.PER_HOUR else None)
                total = calculate_service_total(unit_price=service.base_price, quantity=qty)
            except ValidationError:
                continue
            if total <= data["budget"]:
                matching.append(Option(service, need, qty, total))
        candidates.extend(sorted(matching, key=lambda o: (o.total, o.service.pk))[:5])
    prefetch_related_objects([option.service for option in candidates], "images")
    return needs, candidates


def validate_selection(ids, options, budget):
    """The model may choose IDs, never prices, quantities, or arbitrary services."""
    if not isinstance(ids, list) or any(type(pk) is not int for pk in ids):
        raise gemini_client.GeminiError("اقتراح غير صالح.")
    by_id = {o.service.pk: o for o in options}
    selected = []
    used = set()
    for pk in ids:
        option = by_id.get(pk)
        if option is None or option.need in used:
            raise gemini_client.GeminiError("اقتراح يحتوي على خدمات غير مناسبة أو مكررة.")
        selected.append(option)
        used.add(option.need)
    if sum((o.total for o in selected), Decimal("0")) > budget:
        raise gemini_client.GeminiError("اقتراح تجاوز الميزانية.")
    if not selected and options:
        raise gemini_client.GeminiError("لم يقترح Gemini خدمات مناسبة.")
    return sorted(selected, key=lambda o: PRIORITY.index(o.need))


def local_selection(options, budget):
    selected = []
    remaining = budget
    for need in PRIORITY:
        match = min((o for o in options if o.need == need and o.total <= remaining),
                    key=lambda o: (o.total, o.service.pk), default=None)
        if match is not None:
            selected.append(match)
            remaining -= match.total
    return selected


@customer_required
@require_http_methods(["GET", "POST"])
def planner(request):
    initial = {"date": today_in_riyadh()}
    occasion = request.GET.get("occasion")
    if occasion in dict(Event.EVENT_TYPES):
        initial["event_type"] = occasion
    form = PlannerForm(request.POST if request.method == "POST" else None, initial=initial)
    context = {"form": form, "configured": gemini_client.configured()}
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        needs, options = collect_options(data)
        selected = []
        source = "catalog"
        notice = ""
        if not options:
            notice = "لم نجد خدمات مطابقة في الرياض بهذا التاريخ والميزانية."
        elif context["configured"] and cache.add(f"yemnak-ai-user:{request.user.pk}", 1, timeout=20):
            try:
                ids = gemini_client.choose_services(
                    occasion=dict(Event.EVENT_TYPES)[data["event_type"]],
                    guests=data["guests"], budget=data["budget"],
                    options=[o.api_data() for o in options],
                )
                selected = validate_selection(ids, options, data["budget"])
                source = "gemini"
            except gemini_client.GeminiError as error:
                notice = str(error) + " تم استخدام اقتراح محلي بدلًا منه."
                selected = local_selection(options, data["budget"])
        else:
            notice = ("انتظر قليلًا قبل طلب اقتراح AI جديد." if context["configured"]
                      else "Gemini غير مضبوط؛ تم استخدام اقتراح محلي.")
            selected = local_selection(options, data["budget"])
        total = sum((o.total for o in selected), Decimal("0"))
        used = {o.need for o in selected}
        context.update({
            "generated": True, "selected": selected, "source": source, "notice": notice,
            "total": total, "remaining": data["budget"] - total, "budget": data["budget"],
            "missing": [LABELS[n] for n in needs if n not in used],
            "occasion_slug": data["event_type"],
            "occasion_name": dict(Event.EVENT_TYPES)[data["event_type"]],
            "quote": make_quote(request.user, data, options) if options else "",
            "groups": [{"need": n, "label": LABELS[n], "options": [o for o in options if o.need == n],
                        "selected_id": next((o.service.pk for o in selected if o.need == n), None)}
                       for n in needs],
            "private_venue": data["venue"] == "private",
            "budget_cents": int(data["budget"] * 100),
            "budget_display": f"{data['budget']:,.2f}",
            "total_display": f"{total:,.2f}",
            "remaining_display": f"{data['budget'] - total:,.2f}",
        })
    return render(request, "main/ai_planner.html", context)
