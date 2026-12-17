
import uuid

from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.utils import timezone

from apps.bookings.services import run_write_transaction
from apps.notifications.models import Notification
from apps.notifications.services import create_notification
from apps.services.models import Service


# ==========================================
# MODERATION CONSTANTS
# ==========================================

ModerationStatus = Service.ModerationStatus

TOKEN_SALT = "yemnak.dashboard.service.moderation.v1"

TOKEN_MAX_AGE = 1800

MAX_REASON_LENGTH = 1000


ACTION_SUSPEND = "suspend"

ACTION_REACTIVATE = "reactivate"


MODERATION_ACTIONS = {

    ACTION_SUSPEND: {

        "source": ModerationStatus.ACTIVE,

        "target": ModerationStatus.SUSPENDED,

        "label": "إيقاف الخدمة إدارياً",

        "notification_title": "تم إيقاف خدمتك إدارياً",

    },

    ACTION_REACTIVATE: {

        "source": ModerationStatus.SUSPENDED,

        "target": ModerationStatus.ACTIVE,

        "label": "رفع الإيقاف الإداري عن الخدمة",

        "notification_title": "تم رفع الإيقاف الإداري عن خدمتك",

    },

}


# ==========================================
# MODERATION EXCEPTIONS
# ==========================================

class ServiceModerationError(ValidationError):

    pass


class InvalidServiceModerationTransition(
    ServiceModerationError
):

    def __init__(self, message=None):

        super().__init__(

            message or (
                "لا يمكن تنفيذ الإجراء وفق الحالة "
                "الرقابية الحالية للخدمة."
            ),

            code="invalid_moderation_transition",

        )


class StaleServiceModerationError(
    ServiceModerationError
):

    def __init__(self, message=None):

        super().__init__(

            message or (
                "تغيرت بيانات الخدمة منذ فتح الصفحة. "
                "حدّث الصفحة وراجع البيانات ثم أعد المحاولة."
            ),

            code="stale_moderation_decision",

        )


# ==========================================
# ADMIN AUTHORIZATION
# ==========================================

def _validate_admin(actor):

    if (
        actor is None
        or not getattr(
            actor,
            "is_authenticated",
            False,
        )
        or actor.pk is None
        or not getattr(
            actor,
            "is_platform_admin",
            False,
        )
    ):

        raise PermissionDenied(
            "هذا الإجراء متاح لمدير المنصة فقط."
        )


def _get_current_admin(actor):

    _validate_admin(actor)

    User = get_user_model()

    current_actor = User.objects.filter(

        pk=actor.pk,

        is_active=True,

    ).first()

    if current_actor is None:

        raise PermissionDenied(
            "حساب المسؤول غير متاح."
        )

    _validate_admin(current_actor)

    return current_actor


# ==========================================
# ACTION VALIDATION
# ==========================================

def _get_action(action):

    if not isinstance(action, str):

        raise ServiceModerationError(
            "الإجراء الرقابي غير صالح."
        )

    configuration = MODERATION_ACTIONS.get(action)

    if configuration is None:

        raise ServiceModerationError(
            "الإجراء الرقابي غير معروف."
        )

    return configuration


def _normalize_reason(reason):

    if not isinstance(reason, str):

        raise ServiceModerationError(
            "يجب إدخال سبب القرار الرقابي."
        )

    reason = reason.strip()

    if not reason:

        raise ServiceModerationError(
            "سبب القرار الرقابي إلزامي."
        )

    if len(reason) > MAX_REASON_LENGTH:

        raise ServiceModerationError(

            f"سبب القرار لا يتجاوز "
            f"{MAX_REASON_LENGTH} حرفاً."

        )

    if "\x00" in reason:

        raise ServiceModerationError(
            "سبب القرار يحتوي على محارف غير صالحة."
        )

    return reason


# ==========================================
# SERVICE STATE FINGERPRINT
# ==========================================

def _service_fingerprint(service):

    """
    Bind a moderation decision to the version
    of the service reviewed by the administrator.
    """

    return {

        "service_id": str(service.pk),

        "provider_id": str(service.provider_id),

        "category_id": str(service.category_id),

        "publication_status": service.status,

        "moderation_status": (
            service.moderation_status
        ),

        "updated_at": (
            service.updated_at.isoformat()
            if service.updated_at
            else None
        ),

        "moderated_at": (
            service.moderated_at.isoformat()
            if service.moderated_at
            else None
        ),

    }


# ==========================================
# CREATE SIGNED DECISION TOKEN
# ==========================================

def make_service_moderation_token(
    *,
    actor,
    service,
    action,
):

    current_actor = _get_current_admin(actor)

    configuration = _get_action(action)

    if service.pk is None:

        raise ServiceModerationError(
            "الخدمة غير محفوظة."
        )

    if (
        service.moderation_status
        != configuration["source"]
    ):

        raise InvalidServiceModerationTransition()

    payload = {

        "version": 1,

        "actor_id": str(current_actor.pk),

        "action": action,

        "fingerprint": (
            _service_fingerprint(service)
        ),

    }

    return signing.dumps(

        payload,

        salt=TOKEN_SALT,

        compress=True,

    )


# ==========================================
# VALIDATE SIGNED DECISION TOKEN
# ==========================================

def _validate_decision_token(
    *,
    actor,
    service,
    action,
    token,
):

    if (
        not isinstance(token, str)
        or not token.strip()
        or len(token) > 4096
    ):

        raise StaleServiceModerationError(
            "رمز تأكيد القرار غير صالح."
        )

    try:

        payload = signing.loads(

            token,

            salt=TOKEN_SALT,

            max_age=TOKEN_MAX_AGE,

        )

    except signing.SignatureExpired as error:

        raise StaleServiceModerationError(

            "انتهت صلاحية تأكيد القرار. "
            "حدّث الصفحة وأعد المحاولة."

        ) from error

    except (
        signing.BadSignature,
        ValueError,
        TypeError,
    ) as error:

        raise StaleServiceModerationError(

            "تعذر التحقق من رمز القرار الرقابي."

        ) from error

    expected = {

        "version": 1,

        "actor_id": str(actor.pk),

        "action": action,

        "fingerprint": (
            _service_fingerprint(service)
        ),

    }

    if payload != expected:

        raise StaleServiceModerationError()


# ==========================================
# ADMINISTRATIVE AUDIT LOG
# ==========================================

def _record_moderation_log(
    *,
    actor,
    service,
    action,
    reason,
    previous_status,
    transition_id,
):

    configuration = _get_action(action)

    content_type = ContentType.objects.get_for_model(
        Service,
    )

    change_message = (

        f"{configuration['label']}\n"

        f"Service ID: {service.pk}\n"

        f"Previous moderation status: "
        f"{previous_status}\n"

        f"New moderation status: "
        f"{service.moderation_status}\n"

        f"Publication status: {service.status}\n"

        f"Transition ID: {transition_id}\n"

        f"السبب: {reason}"

    )

    return LogEntry.objects.create(

        user=actor,

        content_type=content_type,

        object_id=str(service.pk),

        object_repr=str(service)[:200],

        action_flag=CHANGE,

        change_message=change_message,

    )


# ==========================================
# PROVIDER MODERATION NOTIFICATION
# ==========================================

def _notify_service_moderation(
    *,
    actor,
    service,
    action,
    reason,
    transition_id,
):

    configuration = _get_action(action)

    if action == ACTION_SUSPEND:

        message = (

            f"تم إيقاف خدمة «{service.name}» إدارياً.\n"

            f"السبب: {reason}\n"

            "لن تظهر الخدمة للعملاء ولن تستقبل "
            "حجوزات جديدة حتى يتم رفع الإيقاف.\n"

            "يمكنك مراجعة بيانات الخدمة وتعديلها "
            "لمعالجة سبب القرار."

        )

    else:

        message = (

            f"تم رفع الإيقاف الإداري عن خدمة "
            f"«{service.name}».\n"

            f"السبب: {reason}\n"

            "تعود الخدمة للظهور عند استيفاء "
            "جميع شروط النشر والظهور."

        )

    return create_notification(

        recipient=service.provider.user,

        sender=actor,

        title=configuration[
            "notification_title"
        ],

        message=message,

        notification_type=(
            Notification.Type.PROVIDER
        ),

        url_name="providers:services",

        deduplication_key=(

            f"service:{service.pk}:"

            f"moderation:{action}:"

            f"{transition_id}"

        ),

    )


# ==========================================
# INTERNAL MODERATION OPERATION
# ==========================================

def _apply_moderation(
    *,
    actor,
    service_id,
    action,
    reason,
    decision_token,
    transition_id,
):

    current_actor = _get_current_admin(actor)

    configuration = _get_action(action)

    # Lock the service before evaluating its
    # latest administrative state.

    try:

        service = (
            Service.objects
            .select_for_update()
            .get(pk=service_id)
        )

    except Service.DoesNotExist as error:

        raise Http404(
            "الخدمة غير موجودة."
        ) from error

    if (
        service.moderation_status
        != configuration["source"]
    ):

        raise InvalidServiceModerationTransition()

    _validate_decision_token(

        actor=current_actor,

        service=service,

        action=action,

        token=decision_token,

    )

    previous_status = service.moderation_status

    now = timezone.now()

    # Conditional update protects against
    # unexpected concurrent state changes.

    updated = Service.objects.filter(

        pk=service.pk,

        moderation_status=previous_status,

        updated_at=service.updated_at,

        moderated_at=service.moderated_at,

    ).update(

        moderation_status=configuration["target"],

        moderation_reason=reason,

        moderated_at=now,

        moderated_by=current_actor,

        updated_at=now,

    )

    if updated != 1:

        raise StaleServiceModerationError()

    # Reload the decision after the update.

    service = (

        Service.objects.select_related(

            "provider",

            "provider__user",

            "category",

            "moderated_by",

        ).get(pk=service.pk)

    )

    # Audit and notification participate in
    # the same database transaction.

    _record_moderation_log(

        actor=current_actor,

        service=service,

        action=action,

        reason=reason,

        previous_status=previous_status,

        transition_id=transition_id,

    )

    _notify_service_moderation(

        actor=current_actor,

        service=service,

        action=action,

        reason=reason,

        transition_id=transition_id,

    )

    return service


# ==========================================
# SHARED MODERATION ENTRY POINT
# ==========================================

def _execute_moderation(
    *,
    actor,
    service_id,
    action,
    reason,
    decision_token,
):

    _validate_admin(actor)

    _get_action(action)

    reason = _normalize_reason(reason)

    # Stable identifier across transaction retries.

    transition_id = uuid.uuid4()

    return run_write_transaction(

        lambda: _apply_moderation(

            actor=actor,

            service_id=service_id,

            action=action,

            reason=reason,

            decision_token=decision_token,

            transition_id=transition_id,

        )

    )


# ==========================================
# SUSPEND SERVICE
# ==========================================

def suspend_service(
    *,
    actor,
    service_id,
    reason,
    decision_token,
):

    """
    Administratively suspend a service.

    Its publication status and existing bookings
    are not modified.
    """

    return _execute_moderation(

        actor=actor,

        service_id=service_id,

        action=ACTION_SUSPEND,

        reason=reason,

        decision_token=decision_token,

    )


# ==========================================
# REACTIVATE SERVICE
# ==========================================

def reactivate_service(
    *,
    actor,
    service_id,
    reason,
    decision_token,
):

    """
    Remove administrative suspension.

    This does not publish the service automatically.
    All public eligibility conditions still apply.
    """

    return _execute_moderation(

        actor=actor,

        service_id=service_id,

        action=ACTION_REACTIVATE,

        reason=reason,

        decision_token=decision_token,

    )


# ==========================================
# READ ADMINISTRATIVE HISTORY
# ==========================================

def get_service_moderation_history(
    *,
    actor,
    service_id,
):

    _get_current_admin(actor)

    content_type = ContentType.objects.get_for_model(
        Service,
    )

    return (

        LogEntry.objects.filter(

            content_type=content_type,

            object_id=str(service_id),

            action_flag=CHANGE,

            change_message__contains="Transition ID:",

        )

        .select_related("user")

        .order_by("-action_time", "-pk")

    )
