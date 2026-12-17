from dataclasses import dataclass, field

from django.core.exceptions import ValidationError

from apps.bookings.selectors import has_active_event_booking
from apps.bookings.services import run_write_transaction

from .category_mapping import get_category_slugs_for_need
from .event_services import _get_current_customer, _get_owned_event
from .models import EventNeed
from .needs import ensure_event_needs

RELEASING_STATUSES = ("prepared", "skipped")


@dataclass
class NeedsSaveResult:
    saved: bool
    removals: list = field(default_factory=list)
    stale_confirmation: bool = False


def save_event_needs(
    *,
    actor,
    event_id,
    statuses,
    categories,
    confirm_removal=False,
    confirmed_selection_ids=(),
):
    return run_write_transaction(
        lambda: _save_event_needs(
            actor=actor,
            event_id=event_id,
            statuses=statuses,
            categories=categories,
            confirm_removal=confirm_removal,
            confirmed_selection_ids=confirmed_selection_ids,
        )
    )


def _save_event_needs(
    *,
    actor,
    event_id,
    statuses,
    categories,
    confirm_removal,
    confirmed_selection_ids,
):
    actor = _get_current_customer(actor)
    event = _get_owned_event(actor=actor, event_id=event_id)
    ensure_event_needs(event)

    valid_statuses = {value for value, label in EventNeed.STATUS_CHOICES}
    needs = list(event.needs.filter(category__in=categories))

    changes = []
    removals = []

    for need in needs:
        new_status = statuses.get(need.pk)

        if new_status not in valid_statuses or new_status == need.status:
            continue

        changes.append((need, new_status))

        if new_status not in RELEASING_STATUSES:
            continue

        slugs = get_category_slugs_for_need(need.category)
        selections = list(
            event.selected_services.filter(
                service__category__slug__in=slugs
            ).select_related("service")
        )

        for selection in selections:
            if has_active_event_booking(event=event, service=selection.service):
                raise ValidationError(
                    f"لا يمكن تغيير حالة «{need.get_category_display()}» "
                    f"لأن عليها حجزاً قائماً: {selection.service.name}."
                )

        removals.extend(selections)

    removal_ids = {selection.pk for selection in removals}
    confirmed_ids = {int(value) for value in confirmed_selection_ids}

    if removals and (not confirm_removal or removal_ids != confirmed_ids):
        return NeedsSaveResult(
            saved=False,
            removals=removals,
            stale_confirmation=bool(confirm_removal),
        )

    for selection in removals:
        selection.delete()

    for need, new_status in changes:
        need.status = new_status
        need.save(update_fields=["status"])

    return NeedsSaveResult(saved=True)