"""Atomic, simulated event checkout using booked prices only."""
from decimal import Decimal
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.urls import reverse

from apps.events.models import Event
from apps.events.coordination import event_progress, ACTIVE, ACCEPTED
from .demo_payment import DemoPaymentError
from .models import Booking, DemoPayment, EventDemoPayment
from .services import run_write_transaction

SALT = "bookings.event-demo-payment.v1"


def checkout_state(event):
    active = list(event.bookings.filter(status__in=ACTIVE).select_related("demo_payment").order_by("pk"))
    selected = set(event.selected_services.values_list("service_id", flat=True))
    unpaid = [b for b in active if not hasattr(b, "demo_payment")]
    ready = bool(
        event.coordinated_booking and active and
        {b.service_id for b in active} == selected and
        all(b.status in ACCEPTED for b in active) and event_progress(event)["all_accepted"]
    )
    total = sum((b.total_price for b in active), Decimal("0.00"))
    amount = sum((b.total_price for b in unpaid), Decimal("0.00"))
    return {
        "ready": ready, "can_pay": ready and bool(unpaid), "bookings": active,
        "unpaid": unpaid, "total": total, "amount": amount, "paid": total - amount,
    }


def _snapshot(event, state):
    return {
        "event": event.pk, "customer": event.owner_id,
        "lines": [[b.pk, str(b.total_price), hasattr(b, "demo_payment")] for b in state["bookings"]],
    }


def payment_token(event, state):
    if not state["can_pay"]:
        return ""
    return signing.dumps({**_snapshot(event, state), "reference": str(uuid4())}, salt=SALT)


def simulate_event_payment(*, actor, event_id, token):
    from apps.notifications.models import Notification
    from apps.notifications.services import create_notification

    def operation():
        if not getattr(actor, "is_authenticated", False) or actor.pk is None:
            raise PermissionDenied
        customer = get_user_model().objects.select_for_update().filter(pk=actor.pk, is_active=True).first()
        if not customer or not customer.is_customer:
            raise PermissionDenied
        event = Event.objects.select_for_update().filter(pk=event_id, owner=customer, coordinated_booking=True).first()
        if event is None:
            raise Http404("المناسبة غير موجودة.")
        try:
            saved = signing.loads(token, salt=SALT, max_age=1800)
        except (signing.BadSignature, TypeError, ValueError):
            raise DemoPaymentError("انتهت صلاحية المراجعة. راجع المبلغ وحاول مجددًا.") from None
        if saved.get("event") != event.pk or saved.get("customer") != customer.pk:
            raise DemoPaymentError("مراجعة الدفع لا تخص هذه المناسبة.")
        existing = EventDemoPayment.objects.filter(event=event, reference=saved["reference"]).first()
        if existing:
            return existing, False
        # The project's SQLite write transaction serializes booking and selection writes.
        list(event.bookings.select_for_update().values_list("pk", flat=True))
        state = checkout_state(event)
        if not state["can_pay"]:
            raise DemoPaymentError("الدفع متاح بعد قبول جميع الخدمات المختارة فقط.")
        if any(saved.get(key) != value for key, value in _snapshot(event, state).items()):
            raise DemoPaymentError("تغيرت الطلبات أو المبالغ. راجع البيانات قبل المحاكاة.")
        receipt = EventDemoPayment.objects.create(
            event=event, event_title=event.title, event_date=event.date,
            amount=state["amount"], reference=saved["reference"],
        )
        for booking in state["unpaid"]:
            line = DemoPayment.objects.create(
                booking=booking, amount=booking.total_price, event_payment=receipt,
            )
            create_notification(
                recipient=booking.service.provider.user, title="تمت محاكاة دفع الحجز",
                message=f"تم تسجيل محاكاة دفع الحجز #{booking.pk} بمبلغ {line.amount:.2f} ر.س. لا خصم حقيقي.",
                notification_type=Notification.Type.BOOKING,
                url_name="providers:booking_detail", url_kwargs={"pk": booking.pk},
                deduplication_key=f"demo-payment:{line.pk}:provider",
            )
        create_notification(
            recipient=customer, title="تمت محاكاة دفع المناسبة",
            message=f"تم تسجيل محاكاة دفع {receipt.event_title} بمبلغ {receipt.amount:.2f} ر.س. يمكنك طباعة الإيصال الموحد. لا خصم حقيقي.",
            notification_type=Notification.Type.BOOKING,
            url_name="bookings:event_payment_receipt", url_kwargs={"pk": receipt.pk},
            deduplication_key=f"event-demo-payment:{receipt.pk}:customer",
        )
        return receipt, True

    return run_write_transaction(operation)


def event_checkout_path(booking):
    if booking.event.coordinated_booking and checkout_state(booking.event)["can_pay"]:
        return reverse("bookings:event_payment", args=[booking.event_id])
    return ""
