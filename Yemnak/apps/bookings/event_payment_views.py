from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods, require_safe

from apps.accounts.decorators import customer_required
from apps.events.models import Event
from .demo_payment import DemoPaymentError
from .event_payment import checkout_state, payment_token, simulate_event_payment
from .exceptions import BookingError
from .models import EventDemoPayment


@customer_required
@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def checkout(request, pk):
    event = get_object_or_404(Event, pk=pk, owner=request.user, coordinated_booking=True)
    if request.method == "POST":
        try:
            receipt, created = simulate_event_payment(actor=request.user, event_id=event.pk, token=request.POST.get("token", ""))
        except (DemoPaymentError, BookingError) as error:
            messages.error(request, str(error) if isinstance(error, DemoPaymentError) else "تعذر تسجيل المحاكاة الآن. حاول مجددًا.")
            return redirect("bookings:event_payment", pk=event.pk)
        messages.success(request, "تم تسجيل محاكاة الدفع." if created else "سبق تسجيل هذه المحاكاة.")
        return redirect("bookings:event_payment_receipt", pk=receipt.pk)
    state = checkout_state(event)
    return render(request, "bookings/event_payment.html", {
        "event": event, "payment": state, "token": payment_token(event, state),
        "receipts": event.demo_payments.order_by("-pk"),
    })


@customer_required
@never_cache
@require_safe
def receipt(request, pk):
    payment = get_object_or_404(EventDemoPayment.objects.select_related("event"), pk=pk, event__owner=request.user)
    return render(request, "bookings/event_payment_receipt.html", {
        "receipt": payment, "lines": payment.lines.select_related("booking").order_by("booking_id"),
        "back_url": reverse("events:event_detail", args=[payment.event_id]),
    })
