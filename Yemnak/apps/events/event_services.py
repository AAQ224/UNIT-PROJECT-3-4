
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.utils import timezone

from apps.bookings.selectors import has_open_event_bookings
from apps.bookings.services import run_write_transaction

from .forms import PROTECTED_FIELDS, PROTECTED_MESSAGE
from .category_mapping import VENUE_SLUGS
from .models import Event
from .needs import ensure_event_needs


User = get_user_model()


EDITABLE_FIELDS = (
    "title",
    "event_type",
    "date",
    "city",
    "venue_choice",
    "location",
    "location_maps_url",
    "guests_count",
    "budget",
    "notes",
)


LOCATION_FIELDS = (
    "venue_choice",
    "location",
    "location_maps_url",
)


STALE_EVENT_MESSAGE = (
    "تم تعديل بيانات المناسبة أثناء تنفيذ طلبك. "
    "حدّث الصفحة وراجع البيانات ثم حاول مرة أخرى."
)


DELETE_BLOCKED_MESSAGE = (
    "لا يمكن حذف هذه المناسبة لأن لها طلبات حجز."
)


# ==================================================
# ACTOR VALIDATION
# ==================================================

def _get_current_customer(actor):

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

    if not current_actor.is_customer:
        raise PermissionDenied

    return current_actor


# ==================================================
# EVENT OWNERSHIP
# ==================================================

def _get_owned_event(*, actor, event_id):

    try:
        return Event.objects.get(
            pk=event_id,
            owner_id=actor.pk,
        )

    except Event.DoesNotExist:
        raise Http404("المناسبة غير موجودة.")


# ==================================================
# FORM CHANGES
# ==================================================

def _get_form_changes(form):
    """
    Compare validated values with the original values.

    Only actual changes are returned. This also detects
    values normalized by form.clean(), such as location.
    """

    changes = {}

    for field in EDITABLE_FIELDS:

        if field not in form.fields:
            continue

        if field not in form.cleaned_data:
            continue

        original_value = form.initial.get(field)
        new_value = form.cleaned_data[field]

        if new_value != original_value:
            changes[field] = new_value

    return changes


# ==================================================
# STALE WRITE PROTECTION
# ==================================================

def _validate_stale_changes(*, event, form, changes):

    for field, new_value in changes.items():

        original_value = form.initial.get(field)
        current_value = getattr(event, field)

        if (
            current_value != original_value
            and current_value != new_value
        ):
            raise ValidationError(
                STALE_EVENT_MESSAGE
            )

    # Venue choice and location are related fields.
    # A concurrent change in either can invalidate the
    # other field's submitted value.

    if any(
        field in changes
        for field in LOCATION_FIELDS
    ):

        for field in LOCATION_FIELDS:

            if field not in form.fields:
                continue

            original_value = form.initial.get(field)
            current_value = getattr(event, field)

            if current_value != original_value:
                raise ValidationError(
                    STALE_EVENT_MESSAGE
                )


# ==================================================
# ACTIVE BOOKING PROTECTION
# ==================================================

def _validate_booking_guard(*, event, changes):

    protected_change = any(
        field in changes
        and getattr(event, field) != changes[field]
        for field in PROTECTED_FIELDS
    )

    if not protected_change:
        return

    if has_open_event_bookings(event=event):

        raise ValidationError(
            PROTECTED_MESSAGE
        )


# ==================================================
# UPDATE EVENT
# ==================================================

def save_event_update(*, actor, form):
    """
    Save a validated event form inside a write transaction.

    Does not overwrite unchanged fields.

    Revalidates ownership, current permissions, concurrent
    changes and active bookings immediately before saving.
    """

    if not form.is_bound or not form.is_valid():
        raise ValidationError(
            "تحقق من بيانات المناسبة قبل الحفظ."
        )

    event_id = getattr(form.instance, "pk", None)

    if event_id is None:
        raise ValidationError(
            "لا توجد مناسبة لتعديلها."
        )

    return run_write_transaction(
        lambda: _save_event_update(
            actor=actor,
            event_id=event_id,
            form=form,
        )
    )


def _save_event_update(*, actor, event_id, form):

    actor = _get_current_customer(actor)

    event = _get_owned_event(
        actor=actor,
        event_id=event_id,
    )

    changes = _get_form_changes(form)

    _validate_stale_changes(
        event=event,
        form=form,
        changes=changes,
    )

    _validate_booking_guard(
        event=event,
        changes=changes,
    )

    if (
        "date" in changes
        and changes["date"] != event.date
        and changes["date"] < timezone.localdate()
    ):
        raise ValidationError(
            "التاريخ لازم يكون اليوم أو بعده."
        )

    if event.coordinated_booking and any(field in changes for field in LOCATION_FIELDS):
        if event.bookings.filter(status__in=["pending", "confirmed", "completed"]).exists():
            raise ValidationError(PROTECTED_MESSAGE)
        if changes.get("venue_choice", event.venue_choice) != "platform":
            event.selected_services.filter(service__category__slug__in=VENUE_SLUGS).delete()
            event.needs.filter(category="venue").update(status="prepared" if changes.get("venue_choice", event.venue_choice) == "private" else "pending")

    changed_fields = []

    for field, value in changes.items():

        if getattr(event, field) == value:
            continue

        setattr(event, field, value)

        changed_fields.append(field)

    if changed_fields:

        event.save(
            update_fields=changed_fields
        )

    ensure_event_needs(event)

    return event


# ==================================================
# DELETE EVENT
# ==================================================

def delete_event(*, actor, event_id):
    """
    Delete an event only when it has no bookings.

    The existence check and deletion share the same
    write transaction used by booking submissions.
    """

    return run_write_transaction(
        lambda: _delete_event(
            actor=actor,
            event_id=event_id,
        )
    )


def _delete_event(*, actor, event_id):

    actor = _get_current_customer(actor)

    event = _get_owned_event(
        actor=actor,
        event_id=event_id,
    )

    # All booking statuses prevent deletion, including
    # cancelled, rejected and completed bookings.

    if event.bookings.exists():

        raise ValidationError(
            DELETE_BLOCKED_MESSAGE
        )

    event.delete()
