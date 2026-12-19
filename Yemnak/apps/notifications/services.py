
import hashlib

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from .models import Notification, NotificationBroadcast
from .email_delivery import queue_notification_email, queue_broadcast_email


# ==========================================
# SAFE NOTIFICATION URL
# ==========================================

def is_safe_notification_url(url):

    return (
        isinstance(url, str)
        and url.startswith("/")
        and not url.startswith("//")
        and "\\" not in url
        and url_has_allowed_host_and_scheme(
            url,
            allowed_hosts=set(),
        )
    )


# ==========================================
# NORMALIZE DEDUPLICATION KEY
# ==========================================

def normalize_deduplication_key(key):

    if key is None:
        return None

    if not isinstance(key, str):
        raise ValidationError(
            "مفتاح منع التكرار غير صالح."
        )

    key = key.strip()

    if not key:
        return None

    if len(key) > 180:
        raise ValidationError(
            "مفتاح منع التكرار يتجاوز الحد المسموح."
        )

    return key


# ==========================================
# CREATE SINGLE NOTIFICATION
# ==========================================

def create_notification(
    *,
    recipient,
    title,
    message,
    notification_type=Notification.Type.GENERAL,
    sender=None,
    url_name=None,
    url_kwargs=None,
    deduplication_key=None,
):

    deduplication_key = normalize_deduplication_key(
        deduplication_key
    )

    target_url = ""

    if url_name:

        target_url = reverse(
            url_name,
            kwargs=url_kwargs,
        )

        if not is_safe_notification_url(target_url):

            raise ValueError(
                "Invalid notification URL."
            )

    notification = Notification(
        recipient=recipient,
        sender=sender,
        title=title,
        message=message,
        notification_type=notification_type,
        target_url=target_url,
        deduplication_key=deduplication_key,
    )

    # Validate notification content.
    # Deduplication is enforced by the database constraint.

    notification.full_clean(
        validate_constraints=False,
    )

    # Normal notifications without a deduplication key.

    if deduplication_key is None:

        notification.save()
        queue_notification_email(notification.pk)

        return notification

    # Return an existing notification if already created.

    existing = Notification.objects.filter(
        recipient=recipient,
        deduplication_key=deduplication_key,
    ).first()

    if existing is not None:

        return existing

    # Create the notification inside an isolated transaction.

    try:

        with transaction.atomic():

            notification.save(
                force_insert=True,
            )

    except IntegrityError:

        # Another operation may have created the
        # same notification concurrently.

        existing = Notification.objects.filter(
            recipient=recipient,
            deduplication_key=deduplication_key,
        ).first()

        if existing is not None:

            return existing

        # Do not hide unrelated database errors.

        raise

    queue_notification_email(notification.pk)
    return notification


# ==========================================
# UNREAD NOTIFICATIONS COUNT
# ==========================================

def get_unread_count(user):

    return Notification.objects.filter(
        recipient=user,
        is_read=False,
    ).count()


# ==========================================
# MARK SINGLE NOTIFICATION AS READ
# ==========================================

def mark_as_read(notification):

    read_at = timezone.now()

    updated = Notification.objects.filter(
        pk=notification.pk,
        is_read=False,
    ).update(
        is_read=True,
        read_at=read_at,
    )

    if updated:

        notification.is_read = True

        notification.read_at = read_at

    else:

        notification.refresh_from_db(
            fields=["is_read", "read_at"]
        )

    return notification


# ==========================================
# MARK ALL NOTIFICATIONS AS READ
# ==========================================

def mark_all_as_read(user):

    return Notification.objects.filter(
        recipient=user,
        is_read=False,
    ).update(
        is_read=True,
        read_at=timezone.now(),
    )


# ==========================================
# ELIGIBLE BROADCAST USERS
# ==========================================

def get_eligible_users():

    User = get_user_model()

    return User.objects.filter(
        is_active=True,
        is_superuser=False,
        is_staff=False,
        role__in=["customer", "provider"],
    )


# ==========================================
# BROADCAST RECIPIENTS
# ==========================================

def get_broadcast_recipients(
    audience,
    target_users=None,
):

    users = get_eligible_users()

    if audience == NotificationBroadcast.Audience.ALL:

        return users

    if audience == NotificationBroadcast.Audience.CUSTOMERS:

        return users.filter(
            role="customer"
        )

    if audience == NotificationBroadcast.Audience.PROVIDERS:

        return users.filter(
            role="provider"
        )

    if audience == NotificationBroadcast.Audience.INDIVIDUAL:

        if target_users is None:

            return users.none()

        selected_ids = [
            user.pk
            for user in target_users
        ]

        return users.filter(
            pk__in=selected_ids
        )

    return users.none()


# ==========================================
# RECIPIENTS FINGERPRINT
# ==========================================

def recipients_fingerprint(user_ids):

    normalized_ids = sorted(
        set(
            int(user_id)
            for user_id in user_ids
        )
    )

    value = ",".join(
        str(user_id)
        for user_id in normalized_ids
    )

    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


# ==========================================
# CREATE ADMIN BROADCAST
# ==========================================

@transaction.atomic
def create_broadcast(
    *,
    sender,
    audience,
    title,
    message,
    notification_type,
    confirmation_id,
    expected_fingerprint,
    target_users=None,
):

    # Protect Broadcast Service

    if not sender.is_platform_admin:

        raise PermissionDenied

    # Validate Audience

    if audience not in NotificationBroadcast.Audience.values:

        raise ValidationError(
            "الفئة المستهدفة غير صالحة."
        )

    # Validate Notification Type

    if notification_type not in Notification.Type.values:

        raise ValidationError(
            "نوع الإشعار غير صالح."
        )

    # Validate Notification Content

    title = title.strip()

    message = message.strip()

    if not title or len(title) > 150:

        raise ValidationError(
            "عنوان الإشعار غير صالح."
        )

    if not message or len(message) > 2000:

        raise ValidationError(
            "محتوى الإشعار غير صالح."
        )

    # Validate Confirmation ID

    if confirmation_id is None:

        raise ValidationError(
            "معرف تأكيد الإرسال غير صالح."
        )

    # Prevent Duplicate Broadcasts

    existing = NotificationBroadcast.objects.filter(
        confirmation_id=confirmation_id
    ).first()

    if existing:

        if existing.sender_id != sender.pk:

            raise PermissionDenied

        return existing

    # Get Eligible Recipients

    recipient_ids = list(
        get_broadcast_recipients(
            audience=audience,
            target_users=target_users,
        ).values_list(
            "pk",
            flat=True,
        )
    )

    # Remove Duplicate IDs

    recipient_ids = sorted(
        set(recipient_ids)
    )

    # Validate Recipients

    if not recipient_ids:

        raise ValidationError(
            "لا يوجد مستخدمون مؤهلون لاستلام الإشعار."
        )

    # Validate Selected Users

    if audience == NotificationBroadcast.Audience.INDIVIDUAL:

        selected_ids = {
            user.pk
            for user in (target_users or [])
        }

        if selected_ids != set(recipient_ids):

            raise ValidationError(
                "أحد المستخدمين المحددين لم يعد مؤهلًا لاستلام الإشعار."
            )

    # Verify Recipient Fingerprint

    actual_fingerprint = recipients_fingerprint(
        recipient_ids
    )

    if actual_fingerprint != expected_fingerprint:

        raise ValidationError(
            "تغيرت قائمة المستلمين. يرجى إعادة المعاينة."
        )

    # Legacy Single User Support

    target_user_id = None

    if (
        audience == NotificationBroadcast.Audience.INDIVIDUAL
        and len(recipient_ids) == 1
    ):

        target_user_id = recipient_ids[0]

    # Prepare Broadcast Data

    broadcast_data = {
        "sender": sender,
        "audience": audience,
        "target_user_id": target_user_id,
        "title": title,
        "message": message,
        "notification_type": notification_type,
        "recipients_count": len(recipient_ids),
    }

    # Validate Broadcast

    candidate = NotificationBroadcast(
        confirmation_id=confirmation_id,
        **broadcast_data,
    )

    candidate.full_clean(
        validate_unique=False,
    )

    # Create Broadcast Once

    broadcast, created = (
        NotificationBroadcast.objects.get_or_create(
            confirmation_id=confirmation_id,
            defaults=broadcast_data,
        )
    )

    # Protect Confirmation Ownership

    if broadcast.sender_id != sender.pk:

        raise PermissionDenied

    # Already Sent

    if not created:

        return broadcast

    # Prepare Individual Notifications

    notifications = [

        Notification(
            recipient_id=user_id,
            sender=sender,
            broadcast=broadcast,
            title=title,
            message=message,
            notification_type=notification_type,
        )

        for user_id in recipient_ids

    ]

    # Bulk Create Notifications

    Notification.objects.bulk_create(
        notifications,
        batch_size=500,
    )

    queue_broadcast_email(broadcast.pk)
    return broadcast
