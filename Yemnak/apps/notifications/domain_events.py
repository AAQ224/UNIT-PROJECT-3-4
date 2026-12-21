
from uuid import UUID

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.urls import NoReverseMatch, reverse

from .models import Notification
from .services import create_notification


# ==========================================
# SHARED HELPERS
# ==========================================

def normalize_transition_id(transition_id):
    """
    Validate a stable transition UUID.
    The same transition must reuse the same ID.
    """

    try:
        return str(UUID(str(transition_id)))
    except (ValueError, TypeError, AttributeError):
        raise ValidationError("معرف العملية غير صالح.")


def get_optional_notification_route(
    url_name,
    url_kwargs=None,
):
    """
    Allow notification creation before the target
    application finishes implementing its URLs.
    """

    try:
        reverse(url_name, kwargs=url_kwargs)
    except NoReverseMatch:
        return {
            "url_name": None,
            "url_kwargs": None,
        }

    return {
        "url_name": url_name,
        "url_kwargs": url_kwargs,
    }


def validate_saved_object(obj):
    if getattr(obj, "pk", None) is None:
        raise ValidationError(
            "يجب حفظ السجل قبل إنشاء الإشعار."
        )


def validate_booking_status(booking, expected_status):
    validate_saved_object(booking)

    if booking.status != expected_status:
        raise ValidationError(
            "حالة الحجز لا تتوافق مع نوع الإشعار."
        )


def get_booking_participants(booking):
    customer = booking.event.owner
    provider = booking.service.provider.user

    validate_saved_object(customer)
    validate_saved_object(provider)

    if customer.pk == provider.pk:
        raise ValidationError(
            "لا يمكن أن يكون العميل والمزود الحساب نفسه."
        )

    return customer, provider


def get_booking_service_name(booking):
    return booking.service_name or booking.service.name


def get_booking_notification_route(
    booking,
    recipient_type,
):
    if recipient_type == "provider":
        return get_optional_notification_route(
            "providers:booking_detail",
            {"pk": booking.pk},
        )

    if recipient_type == "customer":
        if getattr(booking.event, "coordinated_booking", False):
            return get_optional_notification_route("events:event_detail", {"pk": booking.event_id})
        return get_optional_notification_route(
            "bookings:detail",
            {"pk": booking.pk},
        )

    raise ValidationError(
        "نوع مستلم إشعار الحجز غير صالح."
    )


def append_booking_reason(message, reason, label):
    """
    Include a saved booking reason when available.
    """

    if not isinstance(reason, str):
        return message

    reason = reason.strip()

    if not reason:
        return message

    return f"{message} {label}: {reason}"


def create_booking_event_notification(
    *,
    booking,
    event,
    recipient,
    recipient_type,
    sender,
    title,
    message,
):
    return create_notification(
        recipient=recipient,
        sender=sender,
        title=title,
        message=message,
        notification_type=Notification.Type.BOOKING,
        deduplication_key=(
            f"booking:{booking.pk}:{event}"
        ),
        **(
            get_optional_notification_route("reviews:create", {"booking_pk": booking.pk})
            if event == "completed" and recipient_type == "customer"
            else get_booking_notification_route(booking, recipient_type)
        ),
    )


# ==========================================
# PROVIDER VERIFICATION SUBMITTED
# ==========================================

@transaction.atomic
def notify_provider_submitted(provider, transition_id):
    User = get_user_model()

    admins = User.objects.filter(
        is_active=True,
        is_superuser=True,
    )

    notifications = []

    for admin in admins:
        notification = create_notification(
            recipient=admin,
            sender=provider.user,
            title="طلب اعتماد مزود خدمة",
            message=(
                f"قدم مزود الخدمة "
                f"{provider.business_name} "
                f"طلبًا جديدًا للاعتماد."
            ),
            notification_type=Notification.Type.PROVIDER,
            url_name="dashboard:provider_approval_detail",
            url_kwargs={"pk": provider.pk},
            deduplication_key=(
                f"provider:{provider.pk}:"
                f"submitted:{transition_id}"
            ),
        )

        notifications.append(notification)

    return notifications


# ==========================================
# PROVIDER VERIFICATION CHANGED
# ==========================================

@transaction.atomic
def notify_provider_verification_changed(
    provider,
    transition_id,
):
    status = provider.verification_status

    if status == "approved":
        event = "approved"
        title = "تم اعتماد حسابك"
        message = (
            "تم اعتماد ملفك التجاري بنجاح. "
            "يمكنك نشر خدماتك وفق شروط المنصة "
            "وحالة نشاط حسابك."
        )

    elif status == "rejected":
        event = "rejected"
        title = "لم يتم اعتماد ملفك التجاري"
        message = (
            "تم رفض طلب اعتماد ملفك التجاري. "
            "يرجى مراجعة ملفك لمعرفة السبب "
            "وتحديث البيانات المطلوبة."
        )

    elif status == "pending":
        event = "reverification"
        title = "مطلوب إعادة اعتماد ملفك التجاري"
        message = (
            "يحتاج ملفك التجاري إلى مراجعة جديدة. "
            "يرجى مراجعة بياناتك وإعادة تقديم "
            "طلب الاعتماد."
        )

    else:
        raise ValidationError(
            "حالة اعتماد المزود غير صالحة."
        )

    notification = create_notification(
        recipient=provider.user,
        sender=provider.verification_updated_by,
        title=title,
        message=message,
        notification_type=Notification.Type.PROVIDER,
        url_name="providers:profile",
        deduplication_key=(
            f"provider:{provider.pk}:"
            f"{event}:{transition_id}"
        ),
    )

    return [notification]


# ==========================================
# PROVIDER STATUS CHANGED
# ==========================================

@transaction.atomic
def notify_provider_status_changed(
    provider,
    transition_id,
):
    status = provider.status

    if status == "suspended":
        event = "suspended"
        title = "تم إيقاف حساب مزود الخدمة"
        message = (
            "تم إيقاف نشاط حسابك على المنصة مؤقتًا. "
            "يرجى مراجعة ملفك التجاري لمعرفة التفاصيل."
        )

    elif status == "active":
        event = "reactivated"
        title = "تم رفع إيقاف حسابك"
        message = (
            "تم رفع إيقاف نشاط حسابك على المنصة. "
            "تخضع إمكانية نشر الخدمات لحالة اعتماد "
            "ملفك التجاري وأهلية حسابك."
        )

    else:
        raise ValidationError(
            "حالة نشاط المزود غير صالحة."
        )

    notification = create_notification(
        recipient=provider.user,
        sender=provider.status_updated_by,
        title=title,
        message=message,
        notification_type=Notification.Type.PROVIDER,
        url_name="providers:profile",
        deduplication_key=(
            f"provider:{provider.pk}:"
            f"{event}:{transition_id}"
        ),
    )

    return [notification]


# ==========================================
# BOOKING CREATED
# ==========================================

@transaction.atomic
def notify_booking_created(booking):
    validate_booking_status(booking, "pending")

    customer, provider = get_booking_participants(
        booking
    )

    service_name = get_booking_service_name(booking)

    notification = create_booking_event_notification(
        booking=booking,
        event="created",
        recipient=provider,
        recipient_type="provider",
        sender=customer,
        title="طلب حجز جديد",
        message=(
            f"لديك طلب حجز جديد رقم "
            f"#{booking.pk} "
            f"لخدمة {service_name}. "
            "يرجى مراجعة الطلب واتخاذ الإجراء المناسب."
        ),
    )

    return [notification]


# ==========================================
# BOOKING CONFIRMED
# ==========================================

@transaction.atomic
def notify_booking_confirmed(booking):
    validate_booking_status(booking, "confirmed")

    customer, provider = get_booking_participants(
        booking
    )

    service_name = get_booking_service_name(booking)

    notification = create_booking_event_notification(
        booking=booking,
        event="confirmed",
        recipient=customer,
        recipient_type="customer",
        sender=provider,
        title="تم قبول طلب الحجز",
        message=(
            f"تم قبول طلب حجزك رقم "
            f"#{booking.pk} "
            f"لخدمة {service_name}. "
            "يمكنك مراجعة تفاصيل الحجز."
        ),
    )

    return [notification]


# ==========================================
# BOOKING REJECTED
# ==========================================

@transaction.atomic
def notify_booking_rejected(
    booking,
    *,
    automatic=None,
):
    """
    automatic=False:
        Manual rejection by the service provider.

    automatic=True:
        Automatic rejection caused by a booking conflict.

    automatic=None:
        Legacy generic rejection notification.

    All modes share the same deduplication key.
    """

    validate_booking_status(booking, "rejected")

    if automatic is not None and not isinstance(
        automatic, bool
    ):
        raise ValidationError(
            "نوع رفض الحجز غير صالح."
        )

    customer, provider = get_booking_participants(
        booking
    )

    service_name = get_booking_service_name(booking)

    reason = getattr(
        booking,
        "rejection_reason",
        "",
    )

    # Automatic rejection

    if automatic is True:
        sender = None

        title = "تعذر حجز الخدمة في الموعد المحدد"

        message = (
            f"تم رفض طلب حجزك رقم #{booking.pk} "
            f"لخدمة {service_name} تلقائيًا بسبب "
            "وجود حجز آخر مؤكد أو مكتمل للخدمة "
            "في اليوم نفسه."
        )

    # Manual provider rejection

    elif automatic is False:
        sender = provider

        title = "رفض المزود طلب الحجز"

        message = (
            f"لم يقبل مزود الخدمة طلب حجزك "
            f"رقم #{booking.pk} "
            f"لخدمة {service_name}."
        )

    # Backward-compatible generic rejection

    else:
        sender = None

        title = "لم يتم قبول طلب الحجز"

        message = (
            f"لم يتم قبول طلب حجزك رقم "
            f"#{booking.pk} "
            f"لخدمة {service_name}."
        )

    message = append_booking_reason(
        message,
        reason,
        "سبب الرفض",
    )

    message += (
        " يمكنك مراجعة تفاصيل الحجز."
    )

    notification = create_booking_event_notification(
        booking=booking,
        event="rejected",
        recipient=customer,
        recipient_type="customer",
        sender=sender,
        title=title,
        message=message,
    )

    return [notification]


# ==========================================
# BOOKING CANCELLED
# ==========================================

@transaction.atomic
def notify_booking_cancelled(booking):
    validate_booking_status(booking, "cancelled")

    customer, provider = get_booking_participants(
        booking
    )

    actor = booking.cancelled_by

    service_name = get_booking_service_name(booking)

    reason = getattr(
        booking,
        "cancellation_reason",
        "",
    )

    notifications = []

    # Customer Cancellation

    if (
        actor is not None
        and actor.pk == customer.pk
    ):
        message = (
            f"ألغى العميل الحجز رقم "
            f"#{booking.pk} "
            f"لخدمة {service_name}."
        )

        message = append_booking_reason(
            message,
            reason,
            "سبب الإلغاء",
        )

        message += (
            " يمكنك مراجعة تفاصيل الحجز."
        )

        notification = create_booking_event_notification(
            booking=booking,
            event="cancelled",
            recipient=provider,
            recipient_type="provider",
            sender=actor,
            title="تم إلغاء الحجز من العميل",
            message=message,
        )

        notifications.append(notification)

    # Administrative Cancellation

    elif (
        actor is not None
        and getattr(actor, "is_platform_admin", False)
    ):
        recipients = [
            (customer, "customer"),
            (provider, "provider"),
        ]

        message = (
            f"تم إلغاء الحجز رقم "
            f"#{booking.pk} "
            f"لخدمة {service_name} "
            "بواسطة إدارة المنصة."
        )

        message = append_booking_reason(
            message,
            reason,
            "سبب الإلغاء",
        )

        message += (
            " يرجى مراجعة تفاصيل الحجز."
        )

        for recipient, recipient_type in recipients:
            notification = create_booking_event_notification(
                booking=booking,
                event="cancelled",
                recipient=recipient,
                recipient_type=recipient_type,
                sender=actor,
                title="تم إلغاء الحجز إداريًا",
                message=message,
            )

            notifications.append(notification)

    else:
        raise ValidationError(
            "منفذ عملية إلغاء الحجز غير صالح."
        )

    return notifications


# ==========================================
# BOOKING COMPLETED
# ==========================================

@transaction.atomic
def notify_booking_completed(booking):
    validate_booking_status(booking, "completed")

    customer, provider = get_booking_participants(
        booking
    )

    service_name = get_booking_service_name(booking)

    notification = create_booking_event_notification(
        booking=booking,
        event="completed",
        recipient=customer,
        recipient_type="customer",
        sender=provider,
        title="تم تنفيذ الخدمة بنجاح",
        message=(
            f"تم إنهاء تنفيذ خدمة {service_name} "
            f"للحجز رقم #{booking.pk}. "
            "شاركنا تقييم تجربتك بعد تنفيذ الخدمة."
        ),
    )

    return [notification]


# ==========================================
# REVIEW CREATED
# ==========================================

@transaction.atomic
def notify_review_created(review):
    validate_saved_object(review)

    booking = review.booking

    validate_booking_status(booking, "completed")

    customer, provider = get_booking_participants(
        booking
    )

    service_name = get_booking_service_name(booking)

    notification = create_notification(
        recipient=provider,
        sender=customer,
        title="تقييم جديد لخدمتك",
        message=(
            f"أضاف العميل تقييمًا جديدًا "
            f"لخدمة {service_name} "
            f"المرتبطة بالحجز رقم #{booking.pk}. "
            "يمكنك مراجعة تفاصيل الحجز."
        ),
        notification_type=Notification.Type.REVIEW,
        deduplication_key=(
            f"review:{review.pk}:created"
        ),
        **get_booking_notification_route(
            booking,
            "provider",
        ),
    )

    return [notification]


# ==========================================
# REVIEW MODERATED
# ==========================================

@transaction.atomic
def notify_review_moderated(
    review,
    transition_id,
):
    validate_saved_object(review)

    transition_id = normalize_transition_id(
        transition_id
    )

    booking = review.booking

    validate_booking_status(booking, "completed")

    customer, provider = get_booking_participants(
        booking
    )

    moderator = review.moderated_by

    if (
        moderator is None
        or not moderator.is_superuser
    ):
        raise ValidationError(
            "منفذ إجراء الرقابة غير صالح."
        )

    service_name = get_booking_service_name(booking)

    if review.is_visible:
        event = "restored"
        title = "تمت استعادة تقييمك"
        message = (
            f"تمت استعادة ظهور تقييمك "
            f"لخدمة {service_name} "
            "بعد مراجعة إدارة المنصة."
        )

    else:
        event = "hidden"
        title = "تم إخفاء تقييمك"
        message = (
            f"تم إخفاء تقييمك "
            f"لخدمة {service_name} "
            "بواسطة إدارة المنصة. "
            "يرجى مراجعة تفاصيل التقييم."
        )

    notification = create_notification(
        recipient=customer,
        sender=moderator,
        title=title,
        message=message,
        notification_type=Notification.Type.REVIEW,
        deduplication_key=(
            f"review:{review.pk}:"
            f"{event}:{transition_id}"
        ),
        **get_booking_notification_route(
            booking,
            "customer",
        ),
    )

    return [notification]
