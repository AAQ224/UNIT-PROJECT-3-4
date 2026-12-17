from dataclasses import dataclass
import uuid

from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.utils import timezone

from django.db import IntegrityError, transaction
from django.db.models import Avg, Count

from apps.bookings.models import Booking
from apps.bookings.services import run_write_transaction
from apps.notifications.domain_events import (
    notify_review_created,
    notify_review_moderated,
)

from .models import Review

MAX_COMMENT_LENGTH = 1000


class ReviewError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class RatingSummary:
    average: float = None
    count: int = 0


def _clean_rating(rating):
    try:
        rating = int(rating)
    except (TypeError, ValueError):
        raise ReviewError("التقييم يجب أن يكون رقمًا من 1 إلى 5.")

    if rating < 1 or rating > 5:
        raise ReviewError("التقييم يجب أن يكون من 1 إلى 5.")

    return rating


def _clean_comment(comment):
    comment = (comment or "").strip()

    if len(comment) > MAX_COMMENT_LENGTH:
        raise ReviewError("التعليق طويل جدًا (الحد الأقصى 1000 حرف).")

    return comment


def can_review_booking(*, actor, booking):
    if actor is None or not actor.is_authenticated:
        return False

    if booking.event.owner_id != actor.pk:
        return False

    if booking.status != "completed":
        return False

    return not Review.objects.filter(booking=booking).exists()


def create_review(*, actor, booking_id, rating, comment=""):
    rating = _clean_rating(rating)
    comment = _clean_comment(comment)

    def operation():
        booking = (
            Booking.objects.select_related("event")
            .filter(pk=booking_id)
            .first()
        )

        if (
            booking is None
            or actor is None
            or not actor.is_authenticated
            or booking.event.owner_id != actor.pk
        ):
            raise ReviewError("الحجز غير موجود.")

        if booking.status != "completed":
            raise ReviewError("لا يمكن تقييم الحجز إلا بعد اكتماله.")

        if Review.objects.filter(booking=booking).exists():
            raise ReviewError("تم تقييم هذا الحجز مسبقًا.")

        try:
            with transaction.atomic():
                review = Review.objects.create(
                    booking=booking,
                    rating=rating,
                    comment=comment,
                )
        except IntegrityError:
            raise ReviewError("تم تقييم هذا الحجز مسبقًا.")

        notify_review_created(review)

        return review

    return run_write_transaction(operation)


def _summary(queryset):
    data = queryset.aggregate(
        average=Avg("rating"),
        count=Count("id"),
    )

    average = data["average"]

    if average is not None:
        average = round(average, 1)

    return RatingSummary(average=average, count=data["count"])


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







def update_review(*, actor, review_id, rating, comment):
    rating = _clean_rating(rating)
    comment = _clean_comment(comment)

    def operation():
        review = (
            Review.objects.select_related("booking__event")
            .filter(pk=review_id)
            .first()
        )

        if (
            review is None
            or actor is None
            or not actor.is_authenticated
            or review.booking.event.owner_id != actor.pk
        ):
            raise ReviewError("التقييم غير موجود.")

        updated = Review.objects.filter(
            pk=review.pk,
            is_visible=True,
        ).update(
            rating=rating,
            comment=comment,
            updated_at=timezone.now(),
        )

        if not updated:
            raise ReviewError("لا يمكن تعديل تقييم مخفي.")

        review.refresh_from_db()

        return review

    return run_write_transaction(operation)


def _moderate_review(*, actor, review_id, reason, make_visible):
    if (
        actor is None
        or not actor.is_authenticated
        or not actor.is_platform_admin
    ):
        raise ReviewError("هذا الإجراء مسموح لمدير المنصة فقط.")

    reason = (reason or "").strip()

    if not reason:
        raise ReviewError("سبب القرار مطلوب.")

    def operation():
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
            moderated_by=actor,
            moderated_at=now,
            updated_at=now,
        )

        if not updated:
            raise ReviewError("التقييم بهذه الحالة بالفعل.")

        review.refresh_from_db()

        action = "استعادة" if make_visible else "إخفاء"

        LogEntry.objects.log_action(
            user_id=actor.pk,
            content_type_id=ContentType.objects.get_for_model(Review).pk,
            object_id=review.pk,
            object_repr=f"تقييم #{review.pk}",
            action_flag=CHANGE,
            change_message=(
                f"{action} التقييم #{review.pk}. السبب: {reason}"
            ),
        )

        notify_review_moderated(review, uuid.uuid4())

        return review

    return run_write_transaction(operation)


def hide_review(*, actor, review_id, reason):
    return _moderate_review(
        actor=actor,
        review_id=review_id,
        reason=reason,
        make_visible=False,
    )


def restore_review(*, actor, review_id, reason):
    return _moderate_review(
        actor=actor,
        review_id=review_id,
        reason=reason,
        make_visible=True,
    )