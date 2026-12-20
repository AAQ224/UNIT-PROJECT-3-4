import uuid

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError, Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date

from apps.accounts.decorators import customer_required
from apps.bookings.exceptions import BookingBusyError, BookingError
from apps.bookings.models import Booking
from apps.bookings.event_payment import checkout_state
from apps.bookings.review_token import build_review_payload, sign_review_payload
from apps.services.availability import get_available_services
from apps.services.models import Service
from apps.events.dashboard_services import get_customer_dashboard

from .category_mapping import get_category_slugs_for_need
from .event_services import (
    DELETE_BLOCKED_MESSAGE,
    delete_event,
    save_event_update,
)
from .forms import EventForm
from .journey_forms import JourneyDetailsForm, JourneyLocationForm
from .models import Event, EventNeed, EventService, NEEDS_BY_EVENT_TYPE
from .needs import ensure_event_needs
from .coordination import event_progress
from .need_services import save_event_needs
from .selection_services import (
    add_event_service,
    get_event_cost_summary,
    remove_event_service,
    replace_rejected_venue,
    update_event_service_quantity,
)


def _add_event_save_error(form, error):

    if isinstance(error, ValidationError):

        for message in error.messages:
            form.add_error(None, message)

    else:

        form.add_error(None, str(error))


def _to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


@customer_required
def start_journey(request, occasion_slug):

    occasion_name = dict(
        Event.EVENT_TYPES
    ).get(occasion_slug)

    if occasion_name is None:

        raise Http404(
            "نوع المناسبة غير موجود"
        )

    if request.method == "POST":

        form = JourneyDetailsForm(
            request.POST
        )

        if form.is_valid():

            event = form.save(commit=False)

            event.owner = request.user
            event.coordinated_booking = True

            event.save()

            ensure_event_needs(event)

            messages.success(
                request,
                "تم حفظ تفاصيل مناسبتك.",
            )

            return redirect(
                "events:journey_location",
                pk=event.pk,
            )

    else:

        form = JourneyDetailsForm(
            initial={
                "event_type": occasion_slug,
                "city": "الرياض",
            }
        )

    context = {
        "form": form,
        "occasion_name": occasion_name,
        "occasion_slug": occasion_slug,
    }

    return render(
        request,
        "events/journey/details.html",
        context,
    )


@customer_required
def journey_location(request, pk):

    event = get_object_or_404(
        Event,
        pk=pk,
        owner=request.user,
    )

    if request.method == "POST":

        form = JourneyLocationForm(
            request.POST,
            instance=event,
        )

        if form.is_valid():

            try:

                event = save_event_update(
                    actor=request.user,
                    form=form,
                )

            except (
                ValidationError,
                BookingBusyError,
            ) as error:

                _add_event_save_error(
                    form,
                    error,
                )

            else:

                messages.success(
                    request,
                    "تم حفظ موقع المناسبة.",
                )

                return redirect(
                    "events:journey_needs",
                    pk=event.pk,
                )

    else:

        form = JourneyLocationForm(
            instance=event
        )

    context = {
        "form": form,
        "event": event,
    }

    return render(
        request,
        "events/journey/location.html",
        context,
    )


@customer_required
def journey_needs(request, pk):

    event = get_object_or_404(
        Event,
        pk=pk,
        owner=request.user,
    )

    categories = NEEDS_BY_EVENT_TYPE.get(
        event.event_type,
        [],
    )

    valid_statuses = [
        value
        for value, label in EventNeed.STATUS_CHOICES
    ]

    needs = list(
        event.needs.filter(category__in=categories)
    )
    removals = []

    if request.method == "POST":

        ensure_event_needs(event)

        needs = list(
            event.needs.filter(category__in=categories)
        )

        statuses = {
            need.pk: request.POST.get(f"need_{need.pk}")
            for need in needs
        }

        try:

            result = save_event_needs(
                actor=request.user,
                event_id=event.pk,
                statuses=statuses,
                categories=categories,
                confirm_removal=(
                    request.POST.get("confirm_removal") == "on"
                ),
                confirmed_selection_ids=[
                    value
                    for value in request.POST.getlist("removal_ids")
                    if value.isdigit()
                ],
            )

        except (
            ValidationError,
            BookingBusyError,
        ) as error:

            if isinstance(error, ValidationError):

                for message in error.messages:
                    messages.error(request, message)

            else:

                messages.error(request, str(error))

            return redirect(
                "events:journey_needs",
                pk=event.pk,
            )

        if result.saved:

            messages.success(
                request,
                "تم حفظ احتياجات المناسبة.",
            )

            return redirect(
                "events:journey_services",
                pk=event.pk,
            )

        removals = result.removals

        for need in needs:

            if statuses.get(need.pk) in valid_statuses:
                need.status = statuses[need.pk]

        if result.stale_confirmation:
            messages.warning(
                request,
                "تغيّرت الخدمات المتأثرة بعد المراجعة. "
                "راجع القائمة الجديدة ثم أكّد الإزالة من جديد.",
            )
        else:
            messages.warning(
                request,
                "تغيير هذي الاحتياجات يزيل خدمات مختارة. "
                "أكّد الإزالة للمتابعة.",
            )

    context = {
        "event": event,
        "needs": needs,
        "statuses": EventNeed.STATUS_CHOICES,
        "removals": removals,
    }

    return render(
        request,
        "events/journey/needs.html",
        context,
    )


@customer_required
def journey_services(request, pk):
    event = get_object_or_404(Event, pk=pk, owner=request.user)

    if request.method == "POST":
        action = request.POST.get("action")

        try:
            if action == "add":
                service = get_object_or_404(
                    Service.objects.public(),
                    pk=_to_int(request.POST.get("service_id")),
                )
                add_event_service(actor=request.user, event=event, service=service, quantity=request.POST.get("quantity"))
                messages.success(request, "تمت إضافة الخدمة.")

            elif action == "replace_venue":
                service = get_object_or_404(Service.objects.public(), pk=_to_int(request.POST.get("service_id")))
                replace_rejected_venue(actor=request.user, event=event, service=service, quantity=request.POST.get("quantity", 1))
                messages.success(request, "تم اختيار القاعة البديلة. راجع الطلب قبل الإرسال.")

            elif action == "update":
                selection = get_object_or_404(
                    EventService,
                    pk=_to_int(request.POST.get("selection_id")),
                    event=event,
                )
                quantity = _to_int(request.POST.get("quantity"))
                if quantity is None:
                    raise ValidationError("الكمية غير صحيحة.")
                update_event_service_quantity(
                    actor=request.user,
                    selection=selection,
                    quantity=quantity,
                )
                messages.success(request, "تم تحديث الكمية.")

            elif action == "remove":
                selection = get_object_or_404(
                    EventService,
                    pk=_to_int(request.POST.get("selection_id")),
                    event=event,
                )
                remove_event_service(actor=request.user, selection=selection)
                messages.success(request, "تمت إزالة الخدمة.")

            else:
                messages.error(request, "إجراء غير معروف.")

        except ValidationError as error:
            for message in error.messages:
                messages.error(request, message)

        return redirect("events:journey_services", pk=event.pk)

    categories = NEEDS_BY_EVENT_TYPE.get(event.event_type, [])
    needs = event.needs.filter(category__in=categories)
    selections = event.selected_services.select_related(
        "service", "service__provider", "service__category"
    )
    selected_ids = [selection.service_id for selection in selections]

    sections = []
    for need in needs:
        if need.category == "venue":
            if event.venue_choice != "platform":
                continue
        elif need.status != "needed":
            continue

        slugs = get_category_slugs_for_need(need.category)
        available = (
            Service.objects.public()
            .filter(category__slug__in=slugs)
            .exclude(pk__in=selected_ids)
            .select_related("category", "provider")
            .prefetch_related("images")
        )
        if event.city:
            available = available.filter(Q(city__iexact=event.city) | Q(city=""))
        available = get_available_services(queryset=available, date=event.date)

        sections.append(
            {
                "need": need,
                "selected": [
                    selection
                    for selection in selections
                    if selection.service.category.slug in slugs
                ],
                "available": available,
            }
        )

    context = {
        "event": event,
        "sections": sections,
        "summary": get_event_cost_summary(actor=request.user, event=event),
        "coordination": event_progress(event) if event.coordinated_booking else None,
    }

    return render(request, "events/journey/services.html", context)


@customer_required
def journey_review(request, pk):
    event = get_object_or_404(Event, pk=pk, owner=request.user)
    submission_id = uuid.uuid4()
    services_url = "events:event_detail" if event.coordinated_booking else "events:journey_services"

    try:
        direct_service = request.GET.get("direct_service")
        service_ids = None
        if direct_service is not None:
            service_id = _to_int(direct_service)
            if service_id is None:
                raise ValidationError("الخدمة غير موجودة.")
            service_ids = [service_id]
        payload = build_review_payload(
            actor=request.user,
            event=event,
            submission_id=submission_id,
            service_ids=service_ids,
        )
        if not payload["items"]:
            raise ValidationError("اختر خدمة وحدة على الأقل قبل المراجعة.")

        review_token = sign_review_payload(payload)
        acknowledged_token = ""
        if payload["is_over_budget"]:
            acknowledged_token = sign_review_payload(
                {**payload, "over_budget_acknowledged": True}
            )
    except ValidationError as error:
        for message in error.messages:
            messages.error(request, message)
        return redirect(services_url, pk=event.pk)
    except BookingError as error:
        messages.error(request, error.message)
        return redirect(services_url, pk=event.pk)

    services = Service.objects.filter(
        pk__in=[item["service_id"] for item in payload["items"]]
    ).select_related("provider")
    services_by_id = {service.pk: service for service in services}

    if len(services_by_id) != len(payload["items"]):
        messages.error(request, "بعض الخدمات لم تعد متاحة، راجع اختياراتك.")
        return redirect(services_url, pk=event.pk)

    items = [
        {
            **item,
            "service": services_by_id[item["service_id"]],
            "pricing_unit_label": Service.PricingUnit(
                item["pricing_unit"]
            ).label,
        }
        for item in payload["items"]
    ]

    context = {
        "event": event,
        "items": items,
        "payload": payload,
        "review_date": parse_date(payload["date"]),
        "submission_id": submission_id,
        "review_token": review_token,
        "acknowledged_token": acknowledged_token,
    }

    if request.GET.get("print") == "1":
        context["back_url"] = reverse("events:journey_review", args=[event.pk])
        if service_ids:
            context["back_url"] += f"?direct_service={service_ids[0]}"
        response = render(request, "events/documents/quote.html", context)
        response["Cache-Control"] = "private, no-store"
        return response
    return render(request, "events/journey/review.html", context)


@customer_required
def dashboard(request):
    context = get_customer_dashboard(request.user)

    return render(
        request,
        "events/dashboard.html",
        context,
    )


@customer_required
def event_list(request):

    today = timezone.localdate()

    events = request.user.events.all()

    context = {
        "upcoming": events.filter(
            date__gte=today
        ),
        "past": events.filter(
            date__lt=today
        ).order_by("-date"),
    }

    return render(
        request,
        "events/event_list.html",
        context,
    )


@customer_required
def event_detail(request, pk):

    event = get_object_or_404(
        Event,
        pk=pk,
        owner=request.user,
    )

    days_left = (
        event.date - timezone.localdate()
    ).days

    bookings = list(event.bookings.select_related("demo_payment").order_by("-created_at"))
    active = [b for b in bookings if b.status in (Booking.Status.PENDING, Booking.Status.CONFIRMED, Booking.Status.COMPLETED)]
    accepted = [b for b in active if b.status in (Booking.Status.CONFIRMED, Booking.Status.COMPLETED)]
    total = sum((b.total_price for b in active), 0)
    context = {
        "event": event,
        "days_left": days_left,
        "needs": event.needs.all(),
        "event_bookings": bookings,
        "active_count": len(active),
        "accepted_count": len(accepted),
        "booking_total": total,
        "remaining_budget": event.budget - total if event.budget is not None else None,
        "coordination": event_progress(event) if event.coordinated_booking else None,
        "event_payment": checkout_state(event) if event.coordinated_booking else None,
        "event_receipts": event.demo_payments.order_by("-pk") if event.coordinated_booking else [],
    }

    return render(
        request,
        "events/event_detail.html",
        context,
    )


@customer_required
def event_create(request):

    if request.method == "POST":

        form = EventForm(request.POST)

        if form.is_valid():

            event = form.save(commit=False)

            event.owner = request.user
            event.coordinated_booking = True

            event.save()

            ensure_event_needs(event)

            messages.success(
                request,
                "تمت إضافة المناسبة بنجاح.",
            )

            return redirect(
                "events:event_list"
            )

    else:

        form = EventForm()

    return render(
        request,
        "events/event_form.html",
        {
            "form": form,
        },
    )


@customer_required
def event_update(request, pk):

    event = get_object_or_404(
        Event,
        pk=pk,
        owner=request.user,
    )

    if request.method == "POST":

        form = EventForm(
            request.POST,
            instance=event,
        )

        if form.is_valid():

            try:

                event = save_event_update(
                    actor=request.user,
                    form=form,
                )

            except (
                ValidationError,
                BookingBusyError,
            ) as error:

                _add_event_save_error(
                    form,
                    error,
                )

            else:

                messages.success(
                    request,
                    "تم تعديل المناسبة بنجاح.",
                )

                return redirect(
                    "events:event_list"
                )

    else:

        form = EventForm(
            instance=event
        )

    return render(
        request,
        "events/event_form.html",
        {
            "form": form,
        },
    )


@customer_required
def event_delete(request, pk):

    event = get_object_or_404(
        Event,
        pk=pk,
        owner=request.user,
    )

    if request.method == "POST":

        try:

            delete_event(
                actor=request.user,
                event_id=event.pk,
            )

        except ProtectedError:

            messages.error(
                request,
                DELETE_BLOCKED_MESSAGE,
            )

            return redirect(
                "events:event_detail",
                pk=event.pk,
            )

        except (
            ValidationError,
            BookingBusyError,
        ) as error:

            if isinstance(
                error,
                ValidationError,
            ):

                error_message = " ".join(
                    error.messages
                )

            else:

                error_message = str(
                    error
                )

            messages.error(
                request,
                error_message,
            )

            return redirect(
                "events:event_detail",
                pk=event.pk,
            )

        messages.success(
            request,
            "تم حذف المناسبة.",
        )

        return redirect(
            "events:event_list"
        )

    return render(
        request,
        "events/event_confirm_delete.html",
        {
            "event": event,
        },
    )