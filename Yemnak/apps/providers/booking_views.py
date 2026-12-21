from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.decorators import provider_required
from apps.bookings.exceptions import BookingError
from apps.bookings.models import Booking
from apps.reviews.models import Review
from apps.bookings.selectors import (
    ACTIVE_STATUSES,
    OPEN_STATUSES,
    get_booking_for_actor,
    get_provider_bookings,
)
from apps.bookings.services import complete_booking, confirm_booking, reject_booking
from apps.events.category_mapping import VENUE_SLUGS

PAGE_SIZE = 10
STATUS_ORDER = ("pending", "confirmed", "completed", "rejected", "cancelled")

MSG_CONFIRMED = "\u062a\u0645 \u062a\u0623\u0643\u064a\u062f \u0627\u0644\u062d\u062c\u0632."
MSG_REJECTED = "\u062a\u0645 \u0631\u0641\u0636 \u0627\u0644\u062d\u062c\u0632."
MSG_COMPLETED = "\u062a\u0645 \u0625\u0643\u0645\u0627\u0644 \u0627\u0644\u062d\u062c\u0632."


@provider_required
def bookings(request):
    queryset = get_provider_bookings(request.user)
    counts = {
        row["status"]: row["n"]
        for row in queryset.order_by().values("status").annotate(n=Count("id"))
    }
    status = request.GET.get("status", "")
    if status not in STATUS_ORDER:
        status = ""
    filtered = queryset.filter(status=status) if status else queryset
    page = Paginator(filtered, PAGE_SIZE).get_page(request.GET.get("page"))
    context = {
        "page": page,
        "status": status,
        "total": sum(counts.values()),
        "tabs": [
            {
                "value": value,
                "label": Booking.Status(value).label,
                "count": counts.get(value, 0),
            }
            for value in STATUS_ORDER
        ],
    }
    return render(request, "providers/bookings.html", context)


def venue_context(booking):
    """Read-only look at how the venue request of this event stands.

    A hall or chalet provider only gets a count of the other open requests of
    the event; a provider of any other service sees the venue booking status.
    """
    others = Booking.objects.filter(event_id=booking.event_id).exclude(pk=booking.pk)
    if booking.service.category.slug in VENUE_SLUGS:
        return {
            "is_venue": True,
            "linked_count": others.filter(status__in=OPEN_STATUSES).count(),
            "venue_booking": None,
        }
    venues = others.filter(service__category__slug__in=VENUE_SLUGS).order_by("-created_at")
    if booking.event.coordinated_booking and booking.event.venue_choice == "platform":
        venues = venues.filter(venue_location=booking.venue_location, venue_maps_url=booking.venue_maps_url)
    venue = (venues.filter(status__in=[Booking.Status.CONFIRMED, Booking.Status.COMPLETED]).first()
             or venues.filter(status__in=ACTIVE_STATUSES).first() or venues.first())
    return {"is_venue": False, "linked_count": 0, "venue_booking": venue}


@provider_required
def booking_detail(request, pk):
    # Other providers' bookings give 404, never a hint that they exist.
    booking = get_booking_for_actor(actor=request.user, booking_id=pk)
    venue_info = venue_context(booking)
    requires_venue = (
        booking.event.coordinated_booking
        and booking.event.venue_choice == "platform"
        and booking.service.category.slug not in VENUE_SLUGS
    )
    awaiting_venue = requires_venue and not booking.event.bookings.filter(
        service__category__slug__in=VENUE_SLUGS,
        status__in=[Booking.Status.CONFIRMED, Booking.Status.COMPLETED],
        venue_location=booking.venue_location,
        venue_maps_url=booking.venue_maps_url,
    ).exists()
    context = {
        "booking": booking,
        "awaiting_venue": awaiting_venue,
        "visible_review": Review.objects.filter(booking=booking, is_visible=True).first(),
        "can_complete": booking.event_date <= timezone.localdate(),
        "venue_info": venue_info,
    }
    return render(request, "providers/booking_detail.html", context)


def _run_action(request, pk, action, success_message, **kwargs):
    try:
        action(actor=request.user, booking_id=pk, **kwargs)
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    except BookingError as error:
        messages.error(request, error.message)
    else:
        messages.success(request, success_message)
    return redirect("providers:booking_detail", pk=pk)


@provider_required
@require_POST
def booking_confirm(request, pk):
    return _run_action(request, pk, confirm_booking, MSG_CONFIRMED)


@provider_required
@require_POST
def booking_reject(request, pk):
    return _run_action(
        request, pk, reject_booking, MSG_REJECTED,
        reason=request.POST.get("reason", ""),
    )


@provider_required
@require_POST
def booking_complete(request, pk):
    return _run_action(request, pk, complete_booking, MSG_COMPLETED)
