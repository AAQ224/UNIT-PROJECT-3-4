"""Short-lived, action-specific capabilities for provider booking email links."""
import json
import os
import re
from urllib.parse import quote

from django.core import signing
from django.urls import reverse
from django.utils.crypto import constant_time_compare, salted_hmac

from .models import Notification

MAX_AGE = 24 * 60 * 60
SALT = "yemnak.provider-email-booking.v1"
ACTIONS = {"confirm": "قبول الطلب", "reject": "رفض الطلب"}
CREATED_KEY = re.compile(r"booking:([1-9][0-9]{0,18}):created")


class EmailActionError(Exception):
    pass


def _secret():
    value = os.getenv("YEMNAK_EMAIL_ACTION_SECRET", "").strip()
    return value if re.fullmatch(r"[0-9a-fA-F]{64}", value) else ""


def enabled():
    return bool(_secret()) and os.getenv(
        "YEMNAK_EMAIL_ACTIONS_ENABLED", "0"
    ).strip().lower() in {"1", "true", "yes"}


def _signer():
    if not enabled():
        raise EmailActionError
    return signing.TimestampSigner(key=_secret(), salt=SALT, fallback_keys=[])


def _fingerprint(user, booking):
    # Salted HMAC binds the capability to the current recipient identity.
    # The email address and password hash are NOT embedded in the token.
    material = json.dumps([
        user.pk, user.email, user.password, booking.pk, str(booking.submission_id),
        booking.service_id, booking.created_at.isoformat(),
    ], ensure_ascii=False, separators=(",", ":"))
    return salted_hmac(SALT + ".identity", material, secret=_secret(),
                       algorithm="sha256").hexdigest()


def _booking_for_notification(notification, *, lock=False):
    from apps.bookings.models import Booking
    from .email_delivery import _permitted, _valid_address

    if notification.notification_type != Notification.Type.BOOKING or notification.broadcast_id:
        raise EmailActionError
    match = CREATED_KEY.fullmatch(notification.deduplication_key or "")
    if not match:
        raise EmailActionError
    bookings = Booking.objects.filter(pk=int(match.group(1)))
    if lock:
        bookings = bookings.select_for_update()
    booking = bookings.first()
    if booking is None or booking.status != Booking.Status.PENDING:
        raise EmailActionError
    user = notification.recipient
    if (not user.is_active or not user.is_provider
            or booking.service.provider.user_id != user.pk
            or not _permitted(_valid_address(user.email))):
        raise EmailActionError
    return booking, user


def links_for_notification(notification):
    """Return a booking snapshot and two relative links, only for new requests."""
    if not enabled():
        return None, []
    try:
        booking, user = _booking_for_notification(notification)
    except EmailActionError:
        return None, []
    signer = _signer()
    links = []
    for action, label in ACTIONS.items():
        token = signer.sign_object({
            "n": notification.pk, "b": booking.pk, "a": action,
            "identity": _fingerprint(user, booking),
        })
        path = reverse("notifications:email_booking_action", kwargs={
            "booking_id": booking.pk, "action": action,
        })
        # Fragments are not sent to the server when the link is opened.
        # The confirmation form submits the capability in the POST body.
        links.append({"label": label, "action": action,
                      "url": path + "#token=" + quote(token, safe="")})
    snapshot = {
        "number": booking.pk,
        "service": booking.service_name,
        "date": booking.event_date.isoformat(),
        "city": booking.event_city,
        "guests": booking.guests_count,
        "total": format(booking.total_price, ".2f"),
    }
    return snapshot, links


def apply_action(*, token, action, booking_id, request_user, reason=""):
    from django.contrib.admin.models import CHANGE, LogEntry
    from django.contrib.auth import get_user_model
    from django.contrib.contenttypes.models import ContentType
    from apps.bookings.models import Booking
    from apps.bookings.services import confirm_booking, reject_booking, run_write_transaction

    if action not in ACTIONS or not isinstance(token, str) or len(token) > 2048:
        raise EmailActionError
    if action == "reject" and (not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 500):
        raise EmailActionError
    try:
        payload = _signer().unsign_object(token, max_age=MAX_AGE)
        if (not isinstance(payload, dict) or payload.get("a") != action
                or payload.get("b") != booking_id or type(payload.get("n")) is not int
                or not isinstance(payload.get("identity"), str)):
            raise EmailActionError
    except (signing.BadSignature, ValueError, TypeError, UnicodeError):
        raise EmailActionError from None

    def operation():
        notification = Notification.objects.filter(pk=payload["n"]).first()
        if notification is None:
            raise EmailActionError
        # Refresh and lock the account and booking in the same transaction.
        user = get_user_model().objects.select_for_update().filter(
            pk=notification.recipient_id
        ).first()
        if user is None:
            raise EmailActionError
        notification.recipient = user
        booking, user = _booking_for_notification(notification, lock=True)
        if (booking.pk != booking_id
                or not constant_time_compare(payload["identity"], _fingerprint(user, booking))):
            raise EmailActionError
        if request_user.is_authenticated and request_user.pk != user.pk:
            raise EmailActionError
        if action == "confirm":
            updated = confirm_booking(actor=user, booking_id=booking.pk)
        else:
            updated = reject_booking(actor=user, booking_id=booking.pk, reason=reason)
        # Successful transitions are terminal for both email action links.
        LogEntry.objects.create(
            user_id=user.pk, content_type=ContentType.objects.get_for_model(Booking),
            object_id=str(updated.pk), object_repr=str(updated)[:200],
            action_flag=CHANGE,
            change_message=f"{ACTIONS[action]} عبر رابط البريد الإلكتروني.",
        )
        return updated

    return run_write_transaction(operation)
