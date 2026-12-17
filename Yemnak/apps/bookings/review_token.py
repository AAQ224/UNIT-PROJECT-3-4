from django.core import signing
from django.core.exceptions import ValidationError

from .exceptions import PriceChangedError
from .services import build_price_snapshot, build_venue_snapshot

SALT = "bookings.review"
MAX_AGE_SECONDS = 30 * 60


def build_review_payload(
    *, actor, event, submission_id, over_budget_acknowledged=False
):
    selections = event.selected_services.select_related(
        "service", "service__provider"
    ).order_by("service_id")
    items = []
    total = 0
    for selection in selections:
        snapshot = build_price_snapshot(
            event=event,
            service=selection.service,
            requested_quantity=selection.quantity,
        )
        total += snapshot["total_price"]
        items.append(
            {
                "service_id": selection.service_id,
                "provider_id": selection.service.provider_id,
                "quantity": snapshot["quantity"],
                "pricing_unit": snapshot["pricing_unit"],
                "unit_price": str(snapshot["unit_price"]),
                "total_price": str(snapshot["total_price"]),
                "cancellation_terms": selection.service.cancellation_terms,
            }
        )
    venue = build_venue_snapshot(event=event)
    budget = event.budget
    is_over_budget = budget is not None and total > budget
    return {
        "submission_id": str(submission_id),
        "user_id": actor.pk,
        "event_id": event.pk,
        "date": event.date.isoformat(),
        "city": event.city,
        "guests_count": event.guests_count,
        "venue": venue,
        "items": items,
        "total": str(total),
        "budget": str(budget) if budget is not None else None,
        "is_over_budget": is_over_budget,
        "over_budget_acknowledged": bool(over_budget_acknowledged),
    }



def sign_review_payload(payload):
    return signing.dumps(payload, salt=SALT)






def make_review_token(
    *, actor, event, submission_id, over_budget_acknowledged=False
):
    payload = build_review_payload(
        actor=actor,
        event=event,
        submission_id=submission_id,
        over_budget_acknowledged=over_budget_acknowledged,
    )
    return sign_review_payload(payload)

def verify_review_token(*, actor, event, submission_id, review_token):
    try:
        saved = signing.loads(review_token, salt=SALT, max_age=MAX_AGE_SECONDS)
    except signing.BadSignature:
        raise ValidationError("انتهت صلاحية المراجعة، راجع الطلب من جديد.")
    current = build_review_payload(
        actor=actor,
        event=event,
        submission_id=submission_id,
        over_budget_acknowledged=saved.get("over_budget_acknowledged", False),
    )
    if saved != current:
        raise PriceChangedError()
    if current["is_over_budget"] and not current["over_budget_acknowledged"]:
        raise ValidationError("المجموع يتجاوز الميزانية، يلزم إقرار صريح قبل الإرسال.")