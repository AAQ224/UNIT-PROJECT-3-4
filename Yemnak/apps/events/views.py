
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.accounts.decorators import customer_required
from apps.bookings.exceptions import BookingBusyError

from .event_services import (
    DELETE_BLOCKED_MESSAGE,
    delete_event,
    save_event_update,
)
from .forms import EventForm
from .journey_forms import JourneyDetailsForm, JourneyLocationForm
from .models import Event, EventNeed, NEEDS_BY_EVENT_TYPE
from .needs import ensure_event_needs


# ==================================================
# FORM ERROR HANDLING
# ==================================================

def _add_event_save_error(form, error):

    if isinstance(error, ValidationError):

        for message in error.messages:
            form.add_error(None, message)

    else:

        form.add_error(None, str(error))


# ==================================================
# START JOURNEY
# ==================================================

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
                "event_type": occasion_slug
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


# ==================================================
# JOURNEY LOCATION
# ==================================================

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


# ==================================================
# JOURNEY NEEDS
# ==================================================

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

    if request.method == "POST":

        ensure_event_needs(event)

        needs = event.needs.filter(
            category__in=categories
        )

        for need in needs:

            status = request.POST.get(
                f"need_{need.pk}"
            )

            if status in valid_statuses:

                need.status = status

                need.save()

        messages.success(
            request,
            "تم حفظ احتياجات المناسبة.",
        )

        return redirect(
            "events:event_detail",
            pk=event.pk,
        )

    needs = event.needs.filter(
        category__in=categories
    )

    context = {
        "event": event,
        "needs": needs,
        "statuses": EventNeed.STATUS_CHOICES,
    }

    return render(
        request,
        "events/journey/needs.html",
        context,
    )


# ==================================================
# CUSTOMER DASHBOARD
# ==================================================

@customer_required
def dashboard(request):

    today = timezone.localdate()

    events = request.user.events.all()

    upcoming = events.filter(
        date__gte=today
    )

    context = {
        "total_count": events.count(),
        "upcoming_count": upcoming.count(),
        "total_budget": (
            events.aggregate(
                total=Sum("budget")
            )["total"]
            or 0
        ),
        "next_event": upcoming.first(),
    }

    return render(
        request,
        "events/dashboard.html",
        context,
    )


# ==================================================
# EVENT LIST
# ==================================================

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


# ==================================================
# EVENT DETAIL
# ==================================================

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

    context = {
        "event": event,
        "days_left": days_left,
        "needs": event.needs.all(),
    }

    return render(
        request,
        "events/event_detail.html",
        context,
    )


# ==================================================
# CREATE EVENT
# ==================================================

@customer_required
def event_create(request):

    if request.method == "POST":

        form = EventForm(request.POST)

        if form.is_valid():

            event = form.save(commit=False)

            event.owner = request.user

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


# ==================================================
# UPDATE EVENT
# ==================================================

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


# ==================================================
# DELETE EVENT
# ==================================================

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

                error_message = str(error)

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