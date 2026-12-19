from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounts.decorators import customer_required
from apps.bookings.exceptions import BookingError
from apps.bookings.models import Booking

from .forms import ReviewForm
from .models import Review
from .services import (
    ReviewError,
    can_review_booking,
    create_review,
    update_review,
)


@customer_required
def review_create(request, booking_pk):
    booking = get_object_or_404(
        Booking.objects.select_related("event"),
        pk=booking_pk,
        event__owner=request.user,
    )

    if not can_review_booking(actor=request.user, booking=booking):
        messages.error(request, "لا يمكن تقييم هذا الحجز.")
        return redirect("bookings:detail", pk=booking.pk)

    form = ReviewForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        try:
            create_review(
                actor=request.user,
                booking_id=booking.pk,
                rating=form.cleaned_data["rating"],
                comment=form.cleaned_data["comment"],
            )
        except (ReviewError, BookingError) as error:
            messages.error(request, error.message)
        else:
            messages.success(request, "تم إرسال تقييمك. شكرًا لك.")
            return redirect("bookings:detail", pk=booking.pk)

    return render(
        request,
        "reviews/form.html",
        {
            "form": form,
            "booking": booking,
            "page_title": "تقييم الخدمة",
        },
    )


@customer_required
def review_update(request, pk):
    review = get_object_or_404(
        Review.objects.select_related("booking__event"),
        pk=pk,
        booking__event__owner=request.user,
    )
    booking = review.booking

    if not review.is_visible:
        messages.error(request, "لا يمكن تعديل هذا التقييم.")
        return redirect("bookings:detail", pk=booking.pk)

    if request.method == "POST":
        form = ReviewForm(request.POST)
    else:
        form = ReviewForm(
            initial={
                "rating": review.rating,
                "comment": review.comment,
            }
        )

    if request.method == "POST" and form.is_valid():
        try:
            update_review(
                actor=request.user,
                review_id=review.pk,
                rating=form.cleaned_data["rating"],
                comment=form.cleaned_data["comment"],
            )
        except (ReviewError, BookingError) as error:
            messages.error(request, error.message)
        else:
            messages.success(request, "تم تعديل تقييمك.")
            return redirect("bookings:detail", pk=booking.pk)

    return render(
        request,
        "reviews/form.html",
        {
            "form": form,
            "booking": booking,
            "page_title": "تعديل التقييم",
        },
    )