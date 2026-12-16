from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Notification
from .services import create_notification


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
            url_name="dashboard:provider_detail",
            url_kwargs={
                "pk": provider.pk,
            },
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
            "يمكنك الآن نشر خدماتك وفق شروط المنصة."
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