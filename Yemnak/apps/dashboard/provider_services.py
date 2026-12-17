
import hashlib
import json
from uuid import uuid4

from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.notifications.domain_events import (
    notify_provider_verification_changed,
    notify_provider_status_changed,
)

from apps.providers.models import ProviderProfile

from apps.providers.verification import (
    APPROVED,
    SUBMITTED,
    get_verification_state,
    _validate_for_submission,
)


# ==========================================
# CONSTANTS
# ==========================================

Verification = ProviderProfile.Verification

Status = ProviderProfile.Status

MAX_REASON_LENGTH = 1000

REVIEW_TOKEN_MAX_AGE = 1800

REVIEW_TOKEN_SALT = "dashboard.provider-review.v1"


# ==========================================
# ADMIN PERMISSION
# ==========================================

def validate_admin_actor(actor):

    if (
        actor is None
        or not getattr(actor, "is_authenticated", False)
        or actor.pk is None
        or not getattr(actor, "is_platform_admin", False)
    ):
        raise PermissionDenied

    User = get_user_model()

    current_actor = User.objects.filter(
        pk=actor.pk,
        is_active=True,
        is_superuser=True,
    ).first()

    if current_actor is None:
        raise PermissionDenied

    return current_actor


# ==========================================
# VALIDATE DECISION REASON
# ==========================================

def normalize_decision_reason(reason):

    if not isinstance(reason, str):

        raise ValidationError(
            "يجب إدخال سبب الإجراء."
        )

    reason = reason.strip()

    if not reason:

        raise ValidationError(
            "يجب إدخال سبب الإجراء."
        )

    if len(reason) > MAX_REASON_LENGTH:

        raise ValidationError(
            f"يجب ألا يتجاوز السبب "
            f"{MAX_REASON_LENGTH} حرف."
        )

    return reason


# ==========================================
# GET PROVIDER
# ==========================================

def get_provider_for_decision(provider_id):

    return ProviderProfile.objects.select_related(
        "user",
    ).get(
        pk=provider_id,
    )


# ==========================================
# PROVIDER REVIEW SNAPSHOT
# ==========================================

def get_provider_review_fingerprint(provider):

    provider_data = {}

    for field in provider._meta.concrete_fields:

        provider_data[field.attname] = str(
            getattr(
                provider,
                field.attname,
            )
        )

    provider_data["account"] = {

        "id": provider.user.pk,

        "role": provider.user.role,

        "is_active": provider.user.is_active,

        "is_staff": provider.user.is_staff,

        "is_superuser": provider.user.is_superuser,

        "username": provider.user.username,

        "email": provider.user.email,

    }

    serialized_data = json.dumps(
        provider_data,
        sort_keys=True,
        ensure_ascii=False,
    )

    return hashlib.sha256(
        serialized_data.encode("utf-8")
    ).hexdigest()


# ==========================================
# CREATE SIGNED REVIEW TOKEN
# ==========================================

def create_provider_review_token(provider):

    if provider.pk is None:

        raise ValidationError(
            "ملف مزود الخدمة غير محفوظ."
        )

    payload = {

        "provider_id": provider.pk,

        "fingerprint": (
            get_provider_review_fingerprint(
                provider,
            )
        ),

    }

    return signing.dumps(
        payload,
        salt=REVIEW_TOKEN_SALT,
    )


# ==========================================
# VALIDATE SIGNED REVIEW TOKEN
# ==========================================

def validate_provider_review_token(
    provider,
    review_token,
):

    if (
        not isinstance(review_token, str)
        or not review_token.strip()
    ):

        raise ValidationError(
            "رمز المراجعة غير صالح. "
            "يرجى إعادة تحميل الصفحة."
        )

    try:

        payload = signing.loads(
            review_token,
            salt=REVIEW_TOKEN_SALT,
            max_age=REVIEW_TOKEN_MAX_AGE,
        )

    except signing.SignatureExpired:

        raise ValidationError(
            "انتهت صلاحية جلسة المراجعة. "
            "يرجى إعادة تحميل الصفحة."
        )

    except signing.BadSignature:

        raise ValidationError(
            "رمز المراجعة غير صالح."
        )

    if not isinstance(payload, dict):

        raise ValidationError(
            "بيانات المراجعة غير صالحة."
        )

    if payload.get("provider_id") != provider.pk:

        raise ValidationError(
            "رمز المراجعة لا يخص هذا المزود."
        )

    current_fingerprint = (
        get_provider_review_fingerprint(
            provider,
        )
    )

    if (
        payload.get("fingerprint")
        != current_fingerprint
    ):

        raise ValidationError(
            "تغيرت بيانات مزود الخدمة منذ فتح الصفحة. "
            "يرجى مراجعة البيانات المحدثة "
            "قبل اتخاذ القرار."
        )


# ==========================================
# ADMIN AUDIT LOG
# ==========================================

def create_provider_audit_log(
    *,
    actor,
    provider,
    action,
    previous_state,
    new_state,
    transition_id,
    reason="",
):

    content_type = (
        ContentType.objects.get_for_model(
            ProviderProfile,
        )
    )

    message_parts = [

        f"الإجراء: {action}",

        f"الحالة السابقة: {previous_state}",

        f"الحالة الجديدة: {new_state}",

        f"معرف العملية: {transition_id}",

    ]

    if reason:

        message_parts.append(
            f"السبب: {reason}"
        )

    return LogEntry.objects.create(

        user_id=actor.pk,

        content_type_id=content_type.pk,

        object_id=str(provider.pk),

        object_repr=str(provider)[:200],

        action_flag=CHANGE,

        change_message="\n".join(
            message_parts
        ),

    )


# ==========================================
# CONDITIONAL PROVIDER UPDATE
# ==========================================

def update_provider_conditionally(
    *,
    provider,
    updates,
):

    updated = ProviderProfile.objects.filter(

        pk=provider.pk,

        user_id=provider.user_id,

        verification_status=(
            provider.verification_status
        ),

        verification_submitted_at=(
            provider.verification_submitted_at
        ),

        status=provider.status,

        updated_at=provider.updated_at,

    ).update(

        **updates,

    )

    if updated != 1:

        raise ValidationError(
            "تغيرت بيانات المزود أثناء تنفيذ القرار. "
            "يرجى إعادة تحميل الصفحة والمحاولة مجددًا."
        )

    return get_provider_for_decision(
        provider.pk,
    )


# ==========================================
# SHARED DECISION ENGINE
# ==========================================

@transaction.atomic
def apply_provider_decision(
    *,
    actor,
    provider_id,
    action,
    reason=None,
    review_token=None,
):

    actor = validate_admin_actor(
        actor,
    )

    provider = get_provider_for_decision(
        provider_id,
    )

    # Validate the reviewed version when supplied.
    # Dashboard POST views must require this token.

    if review_token is not None:

        validate_provider_review_token(
            provider,
            review_token,
        )

    verification_state = (
        get_verification_state(
            provider,
        )
    )

    now = timezone.now()

    transition_id = str(
        uuid4()
    )

    normalized_reason = ""

    updates = {

        "updated_at": now,

    }

    verification_changed = False

    activity_changed = False

    # ======================================
    # APPROVE PROVIDER
    # ======================================

    if action == "approve":

        if verification_state != SUBMITTED:

            raise ValidationError(
                "لا يمكن اعتماد المزود دون وجود "
                "طلب اعتماد مقدم وقيد المراجعة."
            )

        if not provider.user.is_provider:

            raise ValidationError(
                "حساب مزود الخدمة غير مؤهل للاعتماد."
            )

        # Reuse the original submission validation.
        # Do not rely only on the submission timestamp.

        _validate_for_submission(
            provider,
        )

        previous_state = (
            provider.verification_status
        )

        new_state = Verification.APPROVED

        action_label = "اعتماد مزود الخدمة"

        updates.update({

            "verification_status": (
                Verification.APPROVED
            ),

            "rejection_reason": "",

            "verification_updated_at": now,

            "verification_updated_by_id": (
                actor.pk
            ),

        })

        verification_changed = True

    # ======================================
    # REJECT PROVIDER
    # ======================================

    elif action == "reject":

        if verification_state != SUBMITTED:

            raise ValidationError(
                "لا يوجد طلب اعتماد معلق "
                "يمكن رفضه."
            )

        normalized_reason = (
            normalize_decision_reason(
                reason,
            )
        )

        previous_state = (
            provider.verification_status
        )

        new_state = Verification.REJECTED

        action_label = "رفض اعتماد مزود الخدمة"

        updates.update({

            "verification_status": (
                Verification.REJECTED
            ),

            "rejection_reason": (
                normalized_reason
            ),

            "verification_updated_at": now,

            "verification_updated_by_id": (
                actor.pk
            ),

        })

        verification_changed = True

    # ======================================
    # SUSPEND PROVIDER
    # ======================================

    elif action == "suspend":

        if provider.status != Status.ACTIVE:

            raise ValidationError(
                "مزود الخدمة ليس في حالة نشطة."
            )

        normalized_reason = (
            normalize_decision_reason(
                reason,
            )
        )

        previous_state = provider.status

        new_state = Status.SUSPENDED

        action_label = "تعليق مزود الخدمة"

        updates.update({

            "status": Status.SUSPENDED,

            "suspension_reason": (
                normalized_reason
            ),

            "status_updated_at": now,

            "status_updated_by_id": actor.pk,

        })

        activity_changed = True

    # ======================================
    # REACTIVATE PROVIDER
    # ======================================

    elif action == "reactivate":

        if provider.status != Status.SUSPENDED:

            raise ValidationError(
                "مزود الخدمة غير موقوف."
            )

        previous_state = provider.status

        new_state = Status.ACTIVE

        action_label = "إعادة تنشيط مزود الخدمة"

        updates.update({

            "status": Status.ACTIVE,

            "suspension_reason": "",

            "status_updated_at": now,

            "status_updated_by_id": actor.pk,

        })

        activity_changed = True

    # ======================================
    # REQUEST REVERIFICATION
    # ======================================

    elif action == "reverify":

        if verification_state != APPROVED:

            raise ValidationError(
                "يمكن طلب إعادة الاعتماد "
                "من المزود المعتمد فقط."
            )

        normalized_reason = (
            normalize_decision_reason(
                reason,
            )
        )

        previous_state = (
            provider.verification_status
        )

        new_state = Verification.PENDING

        action_label = (
            "طلب إعادة اعتماد مزود الخدمة"
        )

        updates.update({

            "verification_status": (
                Verification.PENDING
            ),

            "verification_submitted_at": None,

            "rejection_reason": "",

            "verification_updated_at": now,

            "verification_updated_by_id": (
                actor.pk
            ),

        })

        verification_changed = True

    # ======================================
    # INVALID ACTION
    # ======================================

    else:

        raise ValidationError(
            "الإجراء الإداري غير صالح."
        )

    # ======================================
    # SAVE PROVIDER
    # ======================================

    provider = update_provider_conditionally(

        provider=provider,

        updates=updates,

    )

    # ======================================
    # DOMAIN EVENTS
    # ======================================

    if verification_changed:

        notify_provider_verification_changed(
            provider,
            transition_id,
        )

    if activity_changed:

        notify_provider_status_changed(
            provider,
            transition_id,
        )

    # ======================================
    # ADMIN AUDIT
    # ======================================

    create_provider_audit_log(

        actor=actor,

        provider=provider,

        action=action_label,

        previous_state=previous_state,

        new_state=new_state,

        transition_id=transition_id,

        reason=normalized_reason,

    )

    return provider


# ==========================================
# PUBLIC ADMIN SERVICE INTERFACES
# ==========================================

def approve_provider(
    *,
    actor,
    provider_id,
    review_token=None,
):

    return apply_provider_decision(

        actor=actor,

        provider_id=provider_id,

        action="approve",

        review_token=review_token,

    )


def reject_provider(
    *,
    actor,
    provider_id,
    reason,
    review_token=None,
):

    return apply_provider_decision(

        actor=actor,

        provider_id=provider_id,

        action="reject",

        reason=reason,

        review_token=review_token,

    )


def suspend_provider(
    *,
    actor,
    provider_id,
    reason,
    review_token=None,
):

    return apply_provider_decision(

        actor=actor,

        provider_id=provider_id,

        action="suspend",

        reason=reason,

        review_token=review_token,

    )


def reactivate_provider(
    *,
    actor,
    provider_id,
    review_token=None,
):

    return apply_provider_decision(

        actor=actor,

        provider_id=provider_id,

        action="reactivate",

        review_token=review_token,

    )


def request_provider_reverification(
    *,
    actor,
    provider_id,
    reason,
    review_token=None,
):

    return apply_provider_decision(

        actor=actor,

        provider_id=provider_id,

        action="reverify",

        reason=reason,

        review_token=review_token,

    )
