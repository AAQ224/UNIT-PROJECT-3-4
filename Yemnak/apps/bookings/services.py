
import sqlite3
import time

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, OperationalError, connection, transaction
from django.db.models import F, Q
from django.http import Http404
from django.utils import timezone

from apps.events.category_mapping import VENUE_SLUGS
from apps.events.models import Event
from apps.notifications.domain_events import (
    notify_booking_cancelled,
    notify_booking_completed,
    notify_booking_confirmed,
    notify_booking_created,
    notify_booking_rejected,
)
from apps.services.availability import validate_service_availability
from apps.services.models import Service
from apps.services.event_maps import address_search_url, private_maps_url
from apps.services.maps import location_context
from apps.services.pricing import (
    calculate_service_total,
    resolve_quantity,
    validate_service_capacity,
)

from .exceptions import (
    BookingBusyError,
    BookingConflictError,
    DuplicateBookingError,
    InvalidBookingTransition,
)
from .models import Booking
from .selectors import (
    BLOCKING_STATUSES,
    get_booking_for_actor,
    get_competing_pending_bookings,
    has_active_event_booking,
    has_booking_conflict,
)


User = get_user_model()

WRITE_RETRY_ATTEMPTS = 4
WRITE_RETRY_DELAY = 0.05


# ==========================================
# DATABASE TRANSACTIONS
# ==========================================

def _is_busy_error(error):
    if connection.vendor != "sqlite":
        return False

    original_error = getattr(
        error, "__cause__", None
    )

    error_code = getattr(
        original_error,
        "sqlite_errorcode",
        None,
    )

    if error_code is not None:
        primary_code = error_code & 0xFF

        return primary_code in (
            sqlite3.SQLITE_BUSY,
            sqlite3.SQLITE_LOCKED,
        )

    message = str(error).lower()

    return any(
        phrase in message
        for phrase in (
            "database is locked",
            "database table is locked",
            "database schema is locked",
            "database is busy",
        )
    )


def _acquire_write_lock():
    if connection.vendor == "sqlite":
        Booking.objects.filter(pk=0).update(
            status=F("status")
        )


def run_write_transaction(operation):
    """
    Retry the entire transaction on SQLite lock errors.

    Do not retry a potentially stale outer transaction.
    """

    attempts = (
        1
        if connection.in_atomic_block
        else WRITE_RETRY_ATTEMPTS
    )

    delay = WRITE_RETRY_DELAY

    for attempt in range(1, attempts + 1):
        try:
            with transaction.atomic():
                _acquire_write_lock()
                return operation()

        except OperationalError as error:
            if not _is_busy_error(error):
                raise

            if attempt == attempts:
                raise BookingBusyError() from error

            time.sleep(delay)
            delay *= 2


def _booking_error_from_integrity(error):
    message = str(error).lower()

    original_error = getattr(
        error, "__cause__", None
    )

    diagnostic = getattr(
        original_error, "diag", None
    )

    constraint_name = getattr(
        diagnostic,
        "constraint_name",
        "",
    ) or ""

    if constraint_name == "booking_unique_service_day":
        return BookingConflictError()

    if constraint_name in (
        "booking_unique_event_service_active",
        "booking_unique_submission_service",
    ):
        return DuplicateBookingError()

    if "unique constraint failed" in message:

        if (
            "bookings_booking.service_id" in message
            and "bookings_booking.event_date" in message
        ):
            return BookingConflictError()

        if (
            "bookings_booking.event_id" in message
            and "bookings_booking.service_id" in message
        ):
            return DuplicateBookingError()

        if (
            "bookings_booking.submission_id" in message
            and "bookings_booking.service_id" in message
        ):
            return DuplicateBookingError()

    return error


# ==========================================
# ACTOR PERMISSIONS
# ==========================================

def _get_current_actor(actor):
    if actor is None:
        raise PermissionDenied

    if not getattr(actor, "is_authenticated", False):
        raise PermissionDenied

    actor_id = getattr(actor, "pk", None)

    if actor_id is None:
        raise PermissionDenied

    try:
        current_actor = User.objects.get(pk=actor_id)
    except User.DoesNotExist:
        raise PermissionDenied

    if not current_actor.is_active:
        raise PermissionDenied

    return current_actor


def _check_customer(actor, event):
    if not getattr(actor, "is_customer", False):
        raise PermissionDenied

    if event.owner_id != actor.pk:
        raise Http404("المناسبة غير موجودة.")


def _provider_booking(actor, booking_id):
    if not getattr(actor, "is_provider", False):
        raise PermissionDenied

    booking = get_booking_for_actor(
        actor=actor,
        booking_id=booking_id,
    )

    if booking.service.provider.user_id != actor.pk:
        raise PermissionDenied

    return booking


def _normalize_reason(reason, message):
    if not isinstance(reason, str):
        raise ValidationError(message)

    reason = reason.strip()

    if not reason:
        raise ValidationError(message)

    return reason


# ==========================================
# SERVICE VALIDATION
# ==========================================

def check_service_bookable(*, event, service):
    if event.date < timezone.localdate():
        raise ValidationError(
            "لا يمكن إرسال طلب حجز لمناسبة بتاريخ سابق."
        )

    if not Service.objects.public().filter(
        pk=service.pk
    ).exists():
        raise ValidationError(
            "هذه الخدمة غير متاحة للحجز."
        )

    validate_service_availability(
        service=service,
        date=event.date,
    )


# ==========================================
# PRICE SNAPSHOT
# ==========================================

def build_price_snapshot(
    *,
    event,
    service,
    requested_quantity=None,
):
    validate_service_capacity(
        service=service,
        guests_count=event.guests_count,
    )

    quantity = resolve_quantity(
        service=service,
        guests_count=event.guests_count,
        requested_quantity=requested_quantity,
    )

    unit_price = service.base_price

    total_price = calculate_service_total(
        unit_price=unit_price,
        quantity=quantity,
    )

    return {
        "unit_price": unit_price,
        "pricing_unit": service.pricing_unit,
        "quantity": quantity,
        "total_price": total_price,
    }


# ==========================================
# VENUE SNAPSHOT
# ==========================================

def build_venue_snapshot(*, event):
    if event.venue_choice == "private":
        location = (event.location or "").strip()
        maps_url = private_maps_url(event.location_maps_url, location, event.city)
        if not location and not event.location_maps_url:
            raise ValidationError("حدد موقع المناسبة قبل إرسال الطلبات.")
        return {
            "venue_choice": "private",
            "venue_name": "",
            "venue_location": location or "موقع محدد في خرائط قوقل",
            "venue_maps_url": maps_url,
        }

    if event.venue_choice == "platform":
        selection = (
            event.selected_services.select_related("service", "service__category")
            .filter(service__category__slug__in=VENUE_SLUGS).first()
        )
        if selection is None:
            raise ValidationError("اختر قاعة قبل إرسال الطلبات.")
        hall = selection.service
        # A confirmed venue is the authoritative location, even if its listing changes.
        reserved = Booking.objects.filter(
            event=event, service=hall,
            status__in=[Booking.Status.CONFIRMED, Booking.Status.COMPLETED],
        ).first()
        if reserved is not None:
            return {
                "venue_choice": "platform",
                "venue_name": reserved.venue_name,
                "venue_location": reserved.venue_location,
                "venue_maps_url": reserved.venue_maps_url or address_search_url(reserved.venue_location, reserved.event_city),
            }
        location = (hall.address or "").strip()
        if not location:
            raise ValidationError("عنوان القاعة غير متوفر.")
        maps = location_context(hall)
        return {
            "venue_choice": "platform",
            "venue_name": hall.name[:120],
            "venue_location": location[:255],
            "venue_maps_url": maps["maps_url"] if maps else address_search_url(location, hall.city),
        }
    raise ValidationError("اختر مكان المناسبة قبل إرسال الطلبات.")


def validate_review_scope(*, event, service_ids):
    """Single-service review may omit a venue only when it is already confirmed."""
    if service_ids is None:
        return
    selections = event.selected_services.filter(service_id__in=service_ids)
    from apps.events.category_mapping import VENUE_SLUGS
    if event.venue_choice == "platform":
        venue = event.selected_services.filter(service__category__slug__in=VENUE_SLUGS).first()
        if venue is None:
            raise ValidationError("اختر القاعة أولاً.")
        if venue.service_id not in service_ids and not Booking.objects.filter(
            event=event, service_id=venue.service_id,
            status__in=[Booking.Status.CONFIRMED, Booking.Status.COMPLETED],
        ).exists():
            raise ValidationError("يلزم تأكيد حجز القاعة قبل طلب خدمة مستقلة.")
    if selections.count() != len(service_ids):
        raise ValidationError("الخدمة غير مختارة لهذه المناسبة.")


# ==========================================
# SUBMIT EVENT BOOKINGS
# ==========================================

def submit_event_bookings(
    *,
    actor,
    event,
    submission_id,
    review_token,
):
    if not getattr(actor, "is_customer", False):
        raise PermissionDenied

    return run_write_transaction(
        lambda: _submit_event_bookings(
            actor=actor,
            event=event,
            submission_id=submission_id,
            review_token=review_token,
        )
    )


def _submit_event_bookings(
    *,
    actor,
    event,
    submission_id,
    review_token,
):
    from .review_token import verify_review_token

    actor = _get_current_actor(actor)

    if not getattr(actor, "is_customer", False):
        raise PermissionDenied

    try:
        event = Event.objects.get(pk=event.pk)
    except Event.DoesNotExist:
        raise Http404("المناسبة غير موجودة.")

    _check_customer(actor, event)

    # Idempotency: return an existing submission.

    existing = list(
        Booking.objects.filter(
            event=event,
            submission_id=submission_id,
        ).order_by("pk")
    )

    if existing:
        return existing

    if event.date < timezone.localdate():
        raise ValidationError(
            "لا يمكن إرسال طلب حجز لمناسبة بتاريخ سابق."
        )

    payload = verify_review_token(
        actor=actor,
        event=event,
        submission_id=submission_id,
        review_token=review_token,
    )

    selections = list(
        event.selected_services.filter(
            service_id__in=[item["service_id"] for item in payload["items"]]
        ).select_related("service", "service__provider").order_by("service_id")
    )

    if not selections:
        raise ValidationError(
            "اختر خدمة واحدة على الأقل قبل الإرسال."
        )

    venue = build_venue_snapshot(event=event)

    bookings = []

    for selection in selections:
        service = selection.service

        check_service_bookable(
            event=event,
            service=service,
        )

        if has_active_event_booking(
            event=event,
            service=service,
        ):
            raise DuplicateBookingError()

        if has_booking_conflict(
            service=service,
            date=event.date,
        ):
            raise BookingConflictError()

        snapshot = build_price_snapshot(
            event=event,
            service=service,
            requested_quantity=selection.quantity,
        )

        try:
            with transaction.atomic():
                booking = Booking.objects.create(
                    event=event,
                    service=service,
                    submission_id=submission_id,
                    event_date=event.date,
                    event_city=event.city,
                    guests_count=event.guests_count,
                    service_name=service.name[:120],
                    provider_name=(
                        service.provider.business_name[:120]
                    ),
                    cancellation_terms=(
                        service.cancellation_terms
                    ),
                    **snapshot,
                    **venue,
                )

        except IntegrityError as error:
            mapped_error = _booking_error_from_integrity(
                error
            )

            if mapped_error is error:
                raise

            raise mapped_error from error

        bookings.append(booking)

        notify_booking_created(booking)

    if event.coordinated_booking and bookings:
        from apps.notifications.services import create_notification
        from apps.notifications.models import Notification
        create_notification(
            recipient=actor, title="تم إرسال طلبات المناسبة",
            message="تم إرسال الطلبات التي راجعتها. تابع حالة كل خدمة من صفحة المناسبة.",
            notification_type=Notification.Type.BOOKING,
            url_name="events:event_detail", url_kwargs={"pk": event.pk},
            deduplication_key=f"booking:{bookings[0].pk}:created",
        )
    return bookings


# ==========================================
# AUTOMATIC REJECTION
# ==========================================

def reject_conflicting_pending_bookings(
    *,
    actor,
    service,
    date,
    exclude_booking_id,
    reason,
):
    if not getattr(actor, "is_provider", False):
        raise PermissionDenied

    reason = _normalize_reason(
        reason,
        "سبب الرفض مطلوب.",
    )

    return run_write_transaction(
        lambda: _reject_conflicting_pending_bookings(
            actor=actor,
            service=service,
            date=date,
            exclude_booking_id=exclude_booking_id,
            reason=reason,
        )
    )


def _reject_conflicting_pending_bookings(
    *,
    actor,
    service,
    date,
    exclude_booking_id,
    reason,
):
    actor = _get_current_actor(actor)

    if not getattr(actor, "is_provider", False):
        raise PermissionDenied

    try:
        service = Service.objects.select_related(
            "provider",
            "provider__user",
        ).get(pk=service.pk)

    except Service.DoesNotExist:
        raise Http404("الخدمة غير موجودة.")

    if service.provider.user_id != actor.pk:
        raise PermissionDenied

    reason = _normalize_reason(
        reason,
        "سبب الرفض مطلوب.",
    )

    blocking_bookings = Booking.objects.filter(
        service=service,
        event_date=date,
        status__in=BLOCKING_STATUSES,
    )

    if exclude_booking_id is not None:
        blocking_bookings = blocking_bookings.filter(
            pk=exclude_booking_id
        )

    blocking_booking = (
        blocking_bookings.order_by("pk").first()
    )

    if blocking_booking is None:
        raise ValidationError(
            "لا يمكن رفض الطلبات تلقائيًا دون وجود "
            "حجز مؤكد أو مكتمل للخدمة في اليوم نفسه."
        )

    now = timezone.now()

    rejected = []

    competing = list(
        get_competing_pending_bookings(
            service=service,
            date=date,
            exclude_booking_id=blocking_booking.pk,
        ).order_by("pk")
    )

    for booking in competing:
        updated = Booking.objects.filter(
            pk=booking.pk,
            service=service,
            event_date=date,
            status=Booking.Status.PENDING,
        ).update(
            status=Booking.Status.REJECTED,
            rejection_reason=reason,
            rejected_at=now,
            updated_at=now,
        )

        if not updated:
            continue

        booking.refresh_from_db()

        # Automatic rejection notification.

        notify_booking_rejected(
            booking,
            automatic=True,
        )

        rejected.append(booking)

    return rejected


# ==========================================
# CONFIRM BOOKING
# ==========================================

def confirm_booking(*, actor, booking_id):
    if not getattr(actor, "is_provider", False):
        raise PermissionDenied

    return run_write_transaction(
        lambda: _confirm_booking(actor, booking_id)
    )


def _confirm_booking(actor, booking_id):
    actor = _get_current_actor(actor)

    booking = _provider_booking(
        actor,
        booking_id,
    )

    if booking.status != Booking.Status.PENDING:
        raise InvalidBookingTransition()

    if (booking.event.coordinated_booking
            and booking.event.venue_choice == "platform"
            and booking.service.category.slug not in VENUE_SLUGS):
        if not booking.event.bookings.filter(
            service__category__slug__in=VENUE_SLUGS,
            status__in=[Booking.Status.CONFIRMED, Booking.Status.COMPLETED],
            venue_location=booking.venue_location,
            venue_maps_url=booking.venue_maps_url,
        ).exists():
            raise ValidationError("يلزم اعتماد موقع القاعة قبل تأكيد الخدمة.")

    today = timezone.localdate()

    if booking.event_date < today:
        raise ValidationError(
            "لا يمكن تأكيد حجز تاريخه مضى."
        )

    if not Service.objects.public().filter(
        pk=booking.service_id
    ).exists():
        raise ValidationError(
            "هذه الخدمة غير متاحة حالياً."
        )

    validate_service_availability(
        service=booking.service,
        date=booking.event_date,
        exclude_booking_id=booking.pk,
    )

    if has_booking_conflict(
        service=booking.service,
        date=booking.event_date,
        exclude_booking_id=booking.pk,
    ):
        raise BookingConflictError()

    now = timezone.now()

    try:
        with transaction.atomic():
            updated = Booking.objects.filter(
                pk=booking.pk,
                status=Booking.Status.PENDING,
                event_date__gte=today,
            ).update(
                status=Booking.Status.CONFIRMED,
                confirmed_at=now,
                updated_at=now,
            )

    except IntegrityError as error:
        mapped_error = _booking_error_from_integrity(
            error
        )

        if mapped_error is error:
            raise

        raise mapped_error from error

    if not updated:
        raise InvalidBookingTransition()

    booking.refresh_from_db()

    notify_booking_confirmed(booking)

    _reject_conflicting_pending_bookings(
        actor=actor,
        service=booking.service,
        date=booking.event_date,
        exclude_booking_id=booking.pk,
        reason=(
            "تم حجز هذه الخدمة لطلب آخر في نفس اليوم."
        ),
    )

    return booking


# ==========================================
# MANUAL REJECTION
# ==========================================

def reject_booking(
    *,
    actor,
    booking_id,
    reason,
):
    if not getattr(actor, "is_provider", False):
        raise PermissionDenied

    reason = _normalize_reason(
        reason,
        "سبب الرفض مطلوب.",
    )

    return run_write_transaction(
        lambda: _reject_booking(
            actor,
            booking_id,
            reason,
        )
    )


def _reject_booking(
    actor,
    booking_id,
    reason,
):
    actor = _get_current_actor(actor)

    booking = _provider_booking(
        actor,
        booking_id,
    )

    now = timezone.now()

    updated = Booking.objects.filter(
        pk=booking.pk,
        status=Booking.Status.PENDING,
    ).update(
        status=Booking.Status.REJECTED,
        rejection_reason=reason,
        rejected_at=now,
        updated_at=now,
    )

    if not updated:
        raise InvalidBookingTransition()

    booking.refresh_from_db()

    # Manual provider rejection notification.

    notify_booking_rejected(
        booking,
        automatic=False,
    )

    return booking


# ==========================================
# COMPLETE BOOKING
# ==========================================

def complete_booking(*, actor, booking_id):
    if not getattr(actor, "is_provider", False):
        raise PermissionDenied

    return run_write_transaction(
        lambda: _complete_booking(actor, booking_id)
    )


def _complete_booking(actor, booking_id):
    actor = _get_current_actor(actor)

    booking = _provider_booking(
        actor,
        booking_id,
    )

    today = timezone.localdate()

    if booking.event_date > today:
        raise ValidationError(
            "لا يمكن إكمال الحجز قبل تاريخ المناسبة."
        )

    now = timezone.now()

    updated = Booking.objects.filter(
        pk=booking.pk,
        status=Booking.Status.CONFIRMED,
        event_date__lte=today,
    ).update(
        status=Booking.Status.COMPLETED,
        completed_at=now,
        updated_at=now,
    )

    if not updated:
        raise InvalidBookingTransition()

    booking.refresh_from_db()

    notify_booking_completed(booking)

    return booking


# ==========================================
# CANCEL BOOKING
# ==========================================

def cancel_booking(
    *,
    actor,
    booking_id,
    reason,
):
    is_admin = getattr(
        actor,
        "is_platform_admin",
        False,
    )

    is_customer = getattr(
        actor,
        "is_customer",
        False,
    )

    if not (is_admin or is_customer):
        raise PermissionDenied

    reason = _normalize_reason(
        reason,
        "سبب الإلغاء مطلوب.",
    )

    return run_write_transaction(
        lambda: _cancel_booking(
            actor,
            booking_id,
            reason,
        )
    )


def _cancel_booking(
    actor,
    booking_id,
    reason,
):
    actor = _get_current_actor(actor)

    is_admin = getattr(
        actor,
        "is_platform_admin",
        False,
    )

    is_customer = getattr(
        actor,
        "is_customer",
        False,
    )

    if not (is_admin or is_customer):
        raise PermissionDenied

    booking = get_booking_for_actor(
        actor=actor,
        booking_id=booking_id,
    )

    if (booking.event.coordinated_booking
        and booking.service.category.slug in VENUE_SLUGS
        and booking.event.bookings.exclude(service__category__slug__in=VENUE_SLUGS).filter(
            status__in=[Booking.Status.PENDING, Booking.Status.CONFIRMED, Booking.Status.COMPLETED],
        ).exists()):
        raise ValidationError("لا يمكن إلغاء القاعة قبل معالجة الحجوزات المرتبطة بموقعها.")

    today = timezone.localdate()
    now = timezone.now()

    if is_admin:
        allowed = (
            Q(status=Booking.Status.PENDING)
            | Q(status=Booking.Status.CONFIRMED)
        )

    else:
        allowed = (
            Q(status=Booking.Status.PENDING)
            | Q(
                status=Booking.Status.CONFIRMED,
                event_date__gt=today,
            )
        )

    updated = Booking.objects.filter(
        allowed,
        pk=booking.pk,
    ).update(
        status=Booking.Status.CANCELLED,
        cancellation_reason=reason,
        cancelled_by=actor,
        cancelled_at=now,
        updated_at=now,
    )

    if not updated:
        booking.refresh_from_db()

        if (
            not is_admin
            and booking.status == Booking.Status.CONFIRMED
            and booking.event_date <= today
        ):
            raise ValidationError(
                "لا يمكن إلغاء حجز مؤكد في يوم "
                "المناسبة أو بعده."
            )

        raise InvalidBookingTransition()

    booking.refresh_from_db()

    notify_booking_cancelled(booking)

    return booking
