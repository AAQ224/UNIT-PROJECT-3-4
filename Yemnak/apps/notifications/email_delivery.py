"""Optional SMTP or Gmail API email delivery for committed notifications."""

import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, parseaddr
from urllib.parse import urlsplit

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.template.loader import render_to_string

from .models import Notification
from . import gmail_transport


logger = logging.getLogger(__name__)


class EmailDeliveryError(Exception):
    pass


def _enabled():
    return os.getenv(
        "YEMNAK_EMAIL_ENABLED", "0"
    ).strip().lower() in {"1", "true", "yes"}


def _valid_address(value):
    value = (value or "").strip()

    try:
        validate_email(value)
    except ValidationError:
        return ""

    return value


def _sender():
    return _valid_address(
        os.getenv("EMAIL_HOST_USER", "")
    )


# ==========================================
# RECIPIENT PERMISSIONS
# ==========================================

def _all_users_enabled():
    return os.getenv(
        "YEMNAK_EMAIL_ALLOWED_RECIPIENTS", ""
    ).strip() == "*"


def _allowed():
    raw = os.getenv(
        "YEMNAK_EMAIL_ALLOWED_RECIPIENTS",
        _sender(),
    )

    return {
        address.casefold()
        for item in raw.split(",")
        if (address := _valid_address(item))
    }


def _transport():
    return os.getenv("YEMNAK_EMAIL_TRANSPORT", "smtp").strip().lower()


def status():
    transport = _transport()
    if transport == "gmail_api":
        configured = bool(_sender() and gmail_transport.configured())
    elif transport == "smtp":
        configured = bool(_sender() and os.getenv("EMAIL_HOST_PASSWORD", "").strip())
    else:
        configured = False
    return {
        "configured": configured,
        "enabled": _enabled(),
        "allowed_count": len(_allowed()),
        "all_users": _all_users_enabled(),
    }


def _permitted(address):
    address = _valid_address(address)

    if not address:
        return False

    # Allow delivery to all active registered users.
    if _all_users_enabled():
        if address.casefold() == _sender().casefold():
            return True

        User = get_user_model()

        return User.objects.filter(
            email__iexact=address,
            is_active=True,
        ).exists()

    # Restricted testing mode.
    return address.casefold() in _allowed()


# ==========================================
# NOTIFICATION URL
# ==========================================

def _absolute_url(path):
    from .services import is_safe_notification_url

    base = os.getenv(
        "YEMNAK_PUBLIC_BASE_URL",
        "http://127.0.0.1:8000",
    ).strip()

    try:
        parsed = urlsplit(base)

        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path not in ("", "/")
        ):
            return ""

    except ValueError:
        return ""

    if not is_safe_notification_url(path):
        return ""

    return base.rstrip("/") + path


# ==========================================
# EMAIL DELIVERY
# ==========================================

def _deliver(
    *,
    recipient,
    title,
    message,
    kind,
    target_url="",
    target_label="عرض التفاصيل في يمناك",
    booking=None,
    actions=(),
    payment_url="",
    coordination=None,
):
    recipient = _valid_address(recipient)

    if not _permitted(recipient):
        raise EmailDeliveryError(
            "البريد الإلكتروني غير مسموح بالإرسال إليه."
        )

    if not status()["configured"]:
        raise EmailDeliveryError(
            "إعدادات البريد غير مكتملة."
        )

    sender = _sender()

    password = "".join(
        os.getenv(
            "EMAIL_HOST_PASSWORD", ""
        ).split()
    )

    name, from_address = parseaddr(
        os.getenv("DEFAULT_FROM_EMAIL", "")
    )

    if from_address.casefold() != sender.casefold():
        name = ""

    name = name or "يمناك | YEMNAK"

    try:
        mail = EmailMessage()

        mail["From"] = formataddr(
            (name, sender),
            charset="utf-8",
        )

        mail["To"] = recipient

        mail["Subject"] = (
            "يمناك | " + " ".join(title.split())
        )

        context = {
            "title": title,
            "message": message,
            "kind": kind,
            "target_url": _absolute_url(target_url),
            "target_label": target_label,
            "booking": booking,
            "actions": actions,
            "payment_url": payment_url,
            "coordination": coordination,
        }

        plain = f"يمناك | {title}\n\n{message}"

        if context["target_url"]:
            plain += (
                "\n\n" + target_label + ": "
                + context["target_url"]
            )

        if booking:
            plain += (
                f"\n\nرقم الحجز: #{booking['number']}"
                f"\nالخدمة: {booking['service']}"
                f"\nالتاريخ: {booking['date']}"
                f" | المدينة: {booking['city']}"
                f"\nعدد الضيوف: {booking['guests']}"
                f" | الإجمالي: {booking['total']} ر.س"
            )

        for item in actions:
            plain += (
                f"\n\n{item['label']}: {item['url']}"
            )

        if actions:
            plain += (
                "\nالرابط خاص بالمستلم وصالح لمدة "
                "24 ساعة ما دام الطلب بانتظار الموافقة."
            )

        if coordination:
            plain += "\n\n" + coordination["title"]

            for row in coordination["rows"]:
                plain += (
                    "\n"
                    + row["name"]
                    + ": "
                    + row["label"]
                )

            for label, key in (
                ("متابعة المناسبة", "event_url"),
                ("اختيار قاعة بديلة", "services_url"),
                ("استخدام موقع خاص", "location_url"),
                ("مراجعة الطلبات المتبقية", "review_url"),
            ):
                if coordination.get(key):
                    plain += (
                        "\n"
                        + label
                        + ": "
                        + coordination[key]
                    )

        if payment_url:
            plain += (
                "\n\nالدفع التجريبي (لا خصم حقيقي): "
                + payment_url
            )

        plain += "\n\nهذه رسالة آلية من منصة يمناك."

        mail.set_content(plain)

        mail.add_alternative(
            render_to_string(
                "notifications/email/notification.html",
                context,
            ),
            subtype="html",
        )

        if _transport() == "gmail_api":
            gmail_transport.send(mail, sender)
        else:
            with smtplib.SMTP(
                "smtp.gmail.com",
                587,
                timeout=8,
            ) as smtp:

                smtp.ehlo()

                smtp.starttls(
                    context=ssl.create_default_context()
                )

                smtp.ehlo()

                smtp.login(sender, password)

                refused = smtp.send_message(
                    mail,
                    from_addr=sender,
                    to_addrs=[recipient],
                )

                if refused:
                    raise EmailDeliveryError(
                        "تعذر تسليم البريد."
                    )

    except Exception:
        # Never log credentials or message content.
        raise EmailDeliveryError(
            "تعذر إرسال البريد. "
            "تحقق من إعدادات وسيلة الإرسال والاتصال."
        ) from None


# ==========================================
# TEST EMAIL
# ==========================================

def send_test_email(recipient=None):
    _deliver(
        recipient=recipient or _sender(),
        title="اختبار البريد الإلكتروني",
        message=(
            "تم إرسال هذه الرسالة التجريبية من منصة يمناك. "
            "إذا وصلتك الرسالة فالاتصال بالبريد يعمل."
        ),
        kind="رسالة اختبار",
        target_url="/",
        target_label="زيارة يمناك",
    )


# ==========================================
# SEND NOTIFICATION
# ==========================================

def _send_notification(notification):
    if not _enabled():
        return

    user = notification.recipient
    recipient = _valid_address(user.email)

    if not user.is_active or not _permitted(recipient):
        return

    try:
        from apps.bookings.demo_payment import (
            checkout_path_for_notification,
        )
        from .email_actions import links_for_notification
        from .email_navigation import navigation_for_notification
        from apps.events.coordination import coordination_email

        coordination = coordination_email(notification)

        if coordination:
            coordination["event_url"] = _absolute_url(
                coordination["event_path"]
            )

            if coordination["venue_failed"]:
                coordination["services_url"] = _absolute_url(
                    coordination["services_path"]
                )

                coordination["location_url"] = _absolute_url(
                    coordination["location_path"]
                )

            if coordination["can_review"]:
                coordination["review_url"] = _absolute_url(
                    coordination["review_path"]
                )

        booking, links = links_for_notification(
            notification
        )

        actions = []

        for link in links:
            url = _absolute_url(link["url"])

            if url:
                actions.append({
                    **link,
                    "url": url,
                })

        target_url, target_label = navigation_for_notification(notification)

        _deliver(
            recipient=recipient,
            title=notification.title,
            message=notification.message,
            kind=notification.get_notification_type_display(),
            target_url=target_url,
            target_label=target_label,
            booking=booking,
            actions=actions,
            payment_url=_absolute_url(
                checkout_path_for_notification(notification)
            ),
            coordination=coordination,
        )

    except EmailDeliveryError:
        logger.warning(
            "Yemnak email delivery failed for notification %s",
            notification.pk,
        )


# ==========================================
# SEND BY NOTIFICATION ID
# ==========================================

def _send_by_id(pk):
    notification = (
        Notification.objects
        .select_related("recipient")
        .filter(pk=pk)
        .first()
    )

    if notification:
        _send_notification(notification)


# ==========================================
# BROADCAST EMAIL
# ==========================================

def _send_broadcast(pk):
    sent_addresses = set()

    notifications = (
        Notification.objects
        .select_related("recipient")
        .filter(
            broadcast_id=pk,
            recipient__is_active=True,
        )
    )

    for notification in notifications.iterator():
        address = _valid_address(
            notification.recipient.email
        ).casefold()

        if (
            not _permitted(address)
            or address in sent_addresses
        ):
            continue

        sent_addresses.add(address)

        _send_notification(notification)


# ==========================================
# TRANSACTION COMMIT QUEUES
# ==========================================

def queue_notification_email(pk):
    if _enabled():
        transaction.on_commit(
            lambda: _send_by_id(pk),
            robust=True,
        )


def queue_broadcast_email(pk):
    if _enabled():
        transaction.on_commit(
            lambda: _send_broadcast(pk),
            robust=True,
        )
