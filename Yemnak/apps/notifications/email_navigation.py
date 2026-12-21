"""Resolve context-sensitive, read-only email navigation links."""
import re
from urllib.parse import urlsplit

from django.urls import Resolver404, resolve, reverse

from .models import Notification
from .services import is_safe_notification_url

_COMPLETED = re.compile(r"booking:([1-9][0-9]{0,18}):completed")
_SUBMITTED = re.compile(r"provider:([1-9][0-9]{0,18}):submitted:.+")

_LABELS = {
    "dashboard:provider_approval_detail": "مراجعة طلب الاعتماد",
    "dashboard:provider_detail": "عرض ملف المزود",
    "dashboard:settings": "عرض إعدادات المنصة",
    "main:index": "زيارة يمناك",
    "providers:services": "إدارة خدماتي",
    "dashboard:notifications_list": "عرض الإشعارات",
    "providers:profile": "عرض الملف التجاري",
    "providers:booking_detail": "عرض تفاصيل الحجز",
    "bookings:detail": "عرض تفاصيل الحجز",
    "bookings:demo_payment": "عرض إيصال الدفع التجريبي",
    "bookings:event_payment_receipt": "عرض الإيصال الموحد",
    "events:event_detail": "متابعة المناسبة",
    "reviews:create": "قيّم تجربتك",
    "reviews:update": "عرض التقييم وتعديله",
    "notifications:list": "عرض الإشعارات",
}


def navigation_for_notification(notification):
    """Never create a privileged link based only on notification text."""
    target = notification.target_url or ""
    recipient = notification.recipient
    key = notification.deduplication_key or ""

    if not notification.broadcast_id:
        if notification.notification_type == Notification.Type.BOOKING:
            match = _COMPLETED.fullmatch(key)
            if match and recipient.is_customer:
                from apps.bookings.models import Booking
                from apps.reviews.services import can_review_booking

                booking = Booking.objects.select_related("event").filter(
                    pk=int(match.group(1)), event__owner_id=recipient.pk,
                    status=Booking.Status.COMPLETED,
                ).first()
                if booking is not None:
                    if can_review_booking(actor=recipient, booking=booking):
                        return reverse("reviews:create", kwargs={"booking_pk": booking.pk}), "قيّم تجربتك"
                    return reverse("bookings:detail", kwargs={"pk": booking.pk}), "عرض تفاصيل الحجز"
                # Do not expose a stale/forged rating link as a CTA.
                return reverse("notifications:list"), "عرض الإشعارات"

        if notification.notification_type == Notification.Type.PROVIDER:
            match = _SUBMITTED.fullmatch(key)
            if match and recipient.is_platform_admin:
                from apps.providers.models import ProviderProfile

                provider = ProviderProfile.objects.filter(
                    pk=int(match.group(1)), user_id=notification.sender_id,
                ).first()
                if provider is not None:
                    return reverse("dashboard:provider_approval_detail", kwargs={"pk": provider.pk}), "مراجعة طلب الاعتماد"

    if not is_safe_notification_url(target):
        return reverse("notifications:list"), "عرض الإشعارات"

    try:
        name = resolve(urlsplit(target).path).view_name
    except (Resolver404, ValueError):
        return reverse("notifications:list"), "عرض الإشعارات"

    # Avoid describing a generic broadcast link as a signed action.
    return target, _LABELS.get(name, "عرض التفاصيل في يمناك")
