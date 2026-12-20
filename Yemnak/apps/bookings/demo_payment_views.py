from django.contrib import messages
from django.shortcuts import redirect, render
from django.http import Http404
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from apps.accounts.decorators import customer_required
from .demo_payment import DemoPaymentError, simulate_payment
from .exceptions import BookingError
from .models import Booking, DemoPayment
from .selectors import get_booking_for_actor


@customer_required
@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def checkout(request, pk):
    booking = get_booking_for_actor(actor=request.user, booking_id=pk)
    if request.method == "POST":
        try:
            _, created = simulate_payment(actor=request.user, booking_id=booking.pk)
        except DemoPaymentError as error:
            messages.error(request, str(error))
        except BookingError:
            messages.error(request, "تعذر تسجيل المحاكاة الآن. حاول مجددًا.")
        else:
            messages.success(
                request, "تم تسجيل محاكاة الدفع." if created else "سبق تسجيل محاكاة هذا الحجز."
            )
        return redirect("bookings:demo_payment", pk=booking.pk)
    receipt = DemoPayment.objects.filter(booking=booking).first()
    if booking.event.coordinated_booking:
        if receipt and receipt.event_payment_id:
            return redirect("bookings:event_payment_receipt", pk=receipt.event_payment_id)
        return redirect("bookings:event_payment", pk=booking.event_id)
    if request.GET.get("print") == "1":
        if receipt is None:
            raise Http404("لا يوجد إيصال تجريبي لهذا الحجز.")
        return render(request, "bookings/demo_receipt_print.html", {
            "booking": booking, "receipt": receipt,
            "back_url": reverse("bookings:demo_payment", args=[booking.pk]),
        })
    return render(request, "bookings/demo_payment.html", {
        "booking": booking, "receipt": receipt,
        "can_pay": receipt is None and not booking.event.coordinated_booking and booking.status == Booking.Status.CONFIRMED,
    })
