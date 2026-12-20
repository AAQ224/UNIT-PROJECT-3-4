"""Simulated checkout. Never contacts a payment gateway or charges money."""
import re

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.urls import reverse

from .models import Booking, DemoPayment

CONFIRMED_KEY = re.compile(r"booking:([1-9][0-9]{0,18}):confirmed")


class DemoPaymentError(Exception):
    pass


def simulate_payment(*, actor, booking_id):
    from apps.notifications.models import Notification
    from apps.notifications.services import create_notification
    from .services import run_write_transaction

    def operation():
        if not getattr(actor, "is_authenticated", False) or actor.pk is None:
            raise PermissionDenied
        customer = get_user_model().objects.select_for_update().filter(pk=actor.pk, is_active=True).first()
        if not customer or not customer.is_customer:
            raise PermissionDenied
        booking = Booking.objects.select_for_update().filter(
            pk=booking_id, event__owner_id=customer.pk,
        ).first()
        if booking is None:
            raise Http404("الحجز غير موجود.")
        existing = DemoPayment.objects.filter(booking=booking).first()
        if existing:
            return existing, False
        if booking.event.coordinated_booking:
            raise DemoPaymentError("الدفع للمناسبة المتكاملة يتم من صفحة المناسبة بعد اكتمال الطلبات.")
        if booking.status != Booking.Status.CONFIRMED:
            raise DemoPaymentError("المحاكاة متاحة فقط بعد موافقة مزود الخدمة.")
        receipt = DemoPayment.objects.create(booking=booking, amount=booking.total_price)
        label = (
            f"تم تسجيل محاكاة دفع الحجز #{booking.pk} بمبلغ "
            f"{receipt.amount:.2f} ر.س. هذه محاكاة فقط، ولم يُخصم أي مبلغ حقيقي."
        )
        for recipient, url_name, suffix in (
            (customer, "bookings:demo_payment", "customer"),
            (booking.service.provider.user, "providers:booking_detail", "provider"),
        ):
            create_notification(
                recipient=recipient,
                title="تمت محاكاة الدفع",
                message=label,
                notification_type=Notification.Type.BOOKING,
                url_name=url_name,
                url_kwargs={"pk": booking.pk},
                deduplication_key=f"demo-payment:{receipt.pk}:{suffix}",
            )
        return receipt, True

    return run_write_transaction(operation)


def checkout_path_for_notification(notification):
    """Only a current booking-confirmation message to its customer gets a checkout button."""
    from apps.notifications.models import Notification

    if notification.notification_type != Notification.Type.BOOKING or notification.broadcast_id:
        return ""
    match = CONFIRMED_KEY.fullmatch(notification.deduplication_key or "")
    if not match:
        return ""
    if not notification.recipient.is_customer:
        return ""
    booking = Booking.objects.filter(
        pk=int(match.group(1)),
        event__owner_id=notification.recipient_id,
        status=Booking.Status.CONFIRMED,
    ).first()
    if booking is None:
        return ""
    if booking.event.coordinated_booking:
        from .event_payment import event_checkout_path
        return event_checkout_path(booking)
    if DemoPayment.objects.filter(booking=booking).exists():
        return ""
    return reverse("bookings:demo_payment", kwargs={"pk": booking.pk})
