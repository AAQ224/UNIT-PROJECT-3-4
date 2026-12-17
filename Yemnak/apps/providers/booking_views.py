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
from apps.bookings.selectors import get_booking_for_actor, get_provider_bookings
from apps.bookings.services import complete_booking, confirm_booking, reject_booking

PAGE_SIZE = 15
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


@provider_required
def booking_detail(request, pk):
    # Other providers' bookings give 404, never a hint that they exist.
    booking = get_booking_for_actor(actor=request.user, booking_id=pk)
    context = {
        "booking": booking,
        "can_complete": booking.event_date <= timezone.localdate(),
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
