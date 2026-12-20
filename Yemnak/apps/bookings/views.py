import uuid

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.decorators import customer_required
from apps.events.models import Event
from apps.reviews.models import Review
from apps.reviews.services import can_review_booking

from .exceptions import BookingError, PriceChangedError
from .models import Booking
from .selectors import get_booking_for_actor, get_customer_bookings
from .services import cancel_booking, submit_event_bookings


@customer_required
@require_POST
def submit(request, pk):
    event = get_object_or_404(Event, pk=pk, owner=request.user)
    from django.urls import reverse
    review_url = reverse("events:journey_review", args=[event.pk])
    try:
        direct_service = int(request.POST.get("direct_service", ""))
    except (ValueError, TypeError):
        direct_service = None
    if direct_service is not None:
        review_url += f"?direct_service={direct_service}"

    try:
        submission_id = uuid.UUID(request.POST.get("submission_id", ""))
    except ValueError:
        messages.error(request, "انتهت صلاحية المراجعة، راجع الطلب من جديد.")
        return redirect(review_url)

    review_token = request.POST.get("review_token", "")
    acknowledged_token = request.POST.get("acknowledged_token", "")
    if request.POST.get("acknowledge_over_budget") == "on" and acknowledged_token:
        review_token = acknowledged_token

    try:
        submit_event_bookings(
            actor=request.user,
            event=event,
            submission_id=submission_id,
            review_token=review_token,
        )
    except PriceChangedError as error:
        messages.warning(request, error.message)
        return redirect(review_url)
    except BookingError as error:
        messages.error(request, error.message)
        return redirect(review_url)
    except ValidationError as error:
        for message in error.messages:
            messages.error(request, message)
        return redirect(review_url)

    messages.success(request, "تم إرسال طلبات الحجز للمزودين.")
    if event.coordinated_booking:
        return redirect("events:event_detail", pk=event.pk)
    return redirect("bookings:list")




@customer_required
def booking_list(request):
    bookings = get_customer_bookings(request.user).select_related("demo_payment")

    current_status = request.GET.get("status", "")
    if current_status in Booking.Status.values:
        bookings = bookings.filter(status=current_status)
    else:
        current_status = ""

    context = {
        "bookings": bookings,
        "statuses": Booking.Status.choices,
        "current_status": current_status,
    }

    return render(request, "bookings/list.html", context)







@customer_required
def booking_detail(request, pk):
    booking = get_booking_for_actor(actor=request.user, booking_id=pk)

    can_cancel = booking.status == Booking.Status.PENDING or (
        booking.status == Booking.Status.CONFIRMED
        and booking.event_date > timezone.localdate()
    )

    is_review_owner = booking.event.owner_id == request.user.pk
    review = Review.objects.filter(booking=booking).first()

    if review is not None and not review.is_visible and not is_review_owner:
        review = None

    context = {
        "booking": booking,
        "can_cancel": can_cancel,
        "review": review,
        "is_review_owner": is_review_owner,
        "can_review": can_review_booking(
            actor=request.user, booking=booking
        ),
    }

    return render(request, "bookings/detail.html", context)







@customer_required
@require_POST
def booking_cancel(request, pk):
    reason = request.POST.get("reason", "").strip()

    if not reason:
        messages.error(request, "اكتب سبب الإلغاء.")
        return redirect("bookings:detail", pk=pk)

    try:
        cancel_booking(
            actor=request.user,
            booking_id=pk,
            reason=reason,
        )
    except BookingError as error:
        messages.error(request, error.message)
    except ValidationError as error:
        for message in error.messages:
            messages.error(request, message)
    else:
        messages.success(request, "تم إلغاء الحجز.")

    return redirect("bookings:detail", pk=pk)