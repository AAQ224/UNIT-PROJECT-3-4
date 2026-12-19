
from dataclasses import dataclass
import uuid

from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.services import run_write_transaction
from apps.notifications.domain_events import (
    notify_review_created,
    notify_review_moderated,
)

from .models import Review


MAX_COMMENT_LENGTH = 1000


# ==========================================
# EXCEPTIONS
# ==========================================

class ReviewError(Exception):

    def __init__(self, message):
        super().__init__(message)
        self.message = message


# ==========================================
# RATING SUMMARY
# ==========================================

@dataclass(frozen=True)
class RatingSummary:

    average: float | None = None
    count: int = 0


# ==========================================
# INPUT VALIDATION
# ==========================================

def _clean_rating(rating):

    if isinstance(rating, bool):
        raise ReviewError(
            "التقييم يجب أن يكون عدداً صحيحاً من 1 إلى 5."
        )

    if isinstance(rating, int):
        value = rating

    elif isinstance(rating, str):

        rating = rating.strip()

        if not rating.isdecimal():
            raise ReviewError(
                "التقييم يجب أن يكون عدداً صحيحاً من 1 إلى 5."
            )

        try:
            value = int(rating)

        except ValueError:
            raise ReviewError(
                "التقييم غير صالح."
            )

    else:
        raise ReviewError(
            "التقييم يجب أن يكون عدداً صحيحاً من 1 إلى 5."
        )

    if not 1 <= value <= 5:
        raise ReviewError(
            "التقييم يجب أن يكون من 1 إلى 5."
        )

    return value


def _clean_comment(comment):

    if comment is None:
        comment = ""

    if not isinstance(comment, str):
        raise ReviewError(
            "التعليق غير صالح."
        )

    comment = comment.strip()

    if len(comment) > MAX_COMMENT_LENGTH:
        raise ReviewError(
            "التعليق طويل جدًا (الحد الأقصى 1000 حرف)."
        )

    return comment


# ==========================================
# CURRENT ACTOR PERMISSIONS
# ==========================================

def _get_current_actor(*, actor, permission, error_message):

    if (
        actor is None
        or not getattr(actor, "is_authenticated", False)
        or getattr(actor, "pk", None) is None
    ):
        raise ReviewError(error_message)

    User = get_user_model()

    try:
        current_actor = User.objects.get(pk=actor.pk)

    except User.DoesNotExist:
        raise ReviewError(error_message)

    if not getattr(current_actor, permission, False):
        raise ReviewError(error_message)

    return current_actor


def _get_current_customer(actor):

    return _get_current_actor(
        actor=actor,
        permission="is_customer",
        error_message="هذا الإجراء مسموح للعملاء فقط.",
    )


def _get_current_admin(actor):

    return _get_current_actor(
        actor=actor,
        permission="is_platform_admin",
        error_message="هذا الإجراء مسموح لمدير المنصة فقط.",
    )


# ==========================================
# REVIEW ELIGIBILITY
# ==========================================

def can_review_booking(*, actor, booking):

    if (
        actor is None
        or not getattr(actor, "is_authenticated", False)
        or not getattr(actor, "is_customer", False)
    ):
        return False

    if booking.event.owner_id != actor.pk:
        return False

    if booking.status != Booking.Status.COMPLETED:
        return False

    return not Review.objects.filter(
        booking=booking
    ).exists()


# ==========================================
# CREATE REVIEW
# ==========================================

def create_review(*, actor, booking_id, rating, comment=""):

    rating = _clean_rating(rating)
    comment = _clean_comment(comment)

    def operation():

        current_actor = _get_current_customer(actor)

        booking = (
            Booking.objects.select_related("event")
            .filter(pk=booking_id)
            .first()
        )

        if (
            booking is None
            or booking.event.owner_id != current_actor.pk
        ):
            raise ReviewError("الحجز غير موجود.")

        if booking.status != Booking.Status.COMPLETED:
            raise ReviewError(
                "لا يمكن تقييم الحجز إلا بعد اكتماله."
            )

        if Review.objects.filter(booking=booking).exists():
            raise ReviewError(
                "تم تقييم هذا الحجز مسبقًا."
            )

        try:

            with transaction.atomic():

                review = Review.objects.create(
                    booking=booking,
                    rating=rating,
                    comment=comment,
                )

        except IntegrityError:

            if Review.objects.filter(booking=booking).exists():
                raise ReviewError(
                    "تم تقييم هذا الحجز مسبقًا."
                )

            raise

        notify_review_created(review)

        return review

    return run_write_transaction(operation)


# ==========================================
# RATING AGGREGATION
# ==========================================

def _summary(queryset):

    data = queryset.aggregate(
        average=Avg("rating"),
        count=Count("id"),
    )

    average = data["average"]

    if average is not None:
        average = round(average, 1)

    return RatingSummary(
        average=average,
        count=data["count"],
    )


def get_provider_rating_summary(provider):

    return _summary(
        Review.objects.filter(
            is_visible=True,
            booking__service__provider=provider,
        )
    )


def get_service_rating_summary(service):

    return _summary(
        Review.objects.filter(
            is_visible=True,
            booking__service=service,
        )
    )


# ==========================================
# UPDATE REVIEW
# ==========================================

def update_review(*, actor, review_id, rating, comment):

    rating = _clean_rating(rating)
    comment = _clean_comment(comment)

    def operation():

        current_actor = _get_current_customer(actor)

        review = (
            Review.objects.select_related("booking__event")
            .filter(pk=review_id)
            .first()
        )

        if (
            review is None
            or review.booking.event.owner_id != current_actor.pk
        ):
            raise ReviewError("التقييم غير موجود.")

        if review.booking.status != Booking.Status.COMPLETED:
            raise ReviewError(
                "لا يمكن تعديل تقييم حجز غير مكتمل."
            )

        updated = Review.objects.filter(
            pk=review.pk,
            is_visible=True,
        ).update(
            rating=rating,
            comment=comment,
            updated_at=timezone.now(),
        )

        if not updated:
            raise ReviewError(
                "لا يمكن تعديل تقييم مخفي."
            )

        review.refresh_from_db()

        return review

    return run_write_transaction(operation)


# ==========================================
# ADMINISTRATIVE MODERATION
# ==========================================

def _moderate_review(*, actor, review_id, reason, make_visible):

    if (
        actor is None
        or not getattr(actor, "is_authenticated", False)
        or not getattr(actor, "is_platform_admin", False)
    ):
        raise ReviewError(
            "هذا الإجراء مسموح لمدير المنصة فقط."
        )

    if not isinstance(reason, str):
        raise ReviewError("سبب القرار مطلوب.")

    reason = reason.strip()

    if not reason:
        raise ReviewError("سبب القرار مطلوب.")

    def operation():

        current_actor = _get_current_admin(actor)

        review = (
            Review.objects.select_related("booking__event")
            .filter(pk=review_id)
            .first()
        )

        if review is None:
            raise ReviewError("التقييم غير موجود.")

        now = timezone.now()

        updated = Review.objects.filter(
            pk=review.pk,
            is_visible=not make_visible,
        ).update(
            is_visible=make_visible,
            moderation_reason=reason,
            moderated_by=current_actor,
            moderated_at=now,
            updated_at=now,
        )

        if not updated:
            raise ReviewError(
                "التقييم بهذه الحالة بالفعل."
            )

        review.refresh_from_db()

        action = "استعادة" if make_visible else "إخفاء"

        transition_id = uuid.uuid4()

        LogEntry.objects.create(
            user_id=current_actor.pk,
            content_type=ContentType.objects.get_for_model(Review),
            object_id=str(review.pk),
            object_repr=f"تقييم #{review.pk}",
            action_flag=CHANGE,
            change_message=(
                f"{action} التقييم #{review.pk}. السبب: {reason}\n"
                f"Transition ID: {transition_id}"
            ),
        )

        notify_review_moderated(
            review,
            transition_id,
        )

        return review

    return run_write_transaction(operation)


# ==========================================
# HIDE REVIEW
# ==========================================

def hide_review(*, actor, review_id, reason):

    return _moderate_review(
        actor=actor,
        review_id=review_id,
        reason=reason,
        make_visible=False,
    )


# ==========================================
# RESTORE REVIEW
# ==========================================

def restore_review(*, actor, review_id, reason):

    return _moderate_review(
        actor=actor,
        review_id=review_id,
        reason=reason,
        make_visible=True,
    )
