from django.core import signing
from django.core.exceptions import ValidationError
from django.db.models import Sum

from .models import Booking
from apps.events.category_mapping import VENUE_SLUGS

from .exceptions import PriceChangedError
from .services import build_price_snapshot, build_venue_snapshot, validate_review_scope

SALT = "bookings.review"
MAX_AGE_SECONDS = 30 * 60


def build_review_payload(
    *, actor, event, submission_id, over_budget_acknowledged=False, service_ids=None
):
    selections = event.selected_services.select_related(
        "service", "service__provider"
    ).order_by("service_id")
    if service_ids is not None:
        if not isinstance(service_ids, list) or len(service_ids) != 1 or type(service_ids[0]) is not int:
            raise ValidationError("اختيار الخدمة غير صالح.")
        validate_review_scope(event=event, service_ids=service_ids)
        selections = selections.filter(service_id__in=service_ids)
    venue_first = False
    if event.coordinated_booking:
        active = event.bookings.filter(status__in=[
            Booking.Status.PENDING, Booking.Status.CONFIRMED, Booking.Status.COMPLETED,
        ])
        selections = selections.exclude(service_id__in=active.values("service_id"))
        if event.venue_choice == "platform":
            hall = event.selected_services.filter(service__category__slug__in=VENUE_SLUGS).first()
            if hall is None:
                raise ValidationError("اختر قاعة أولاً.")
            hall_bookings = active.filter(service_id=hall.service_id)
            if not hall_bookings.filter(status__in=[Booking.Status.CONFIRMED, Booking.Status.COMPLETED]).exists():
                if hall_bookings.exists():
                    raise ValidationError("ننتظر موافقة القاعة. لن تُرسل الخدمات الأخرى قبل اعتماد الموقع.")
                if event.bookings.filter(service_id=hall.service_id, status__in=[
                    Booking.Status.REJECTED, Booking.Status.CANCELLED,
                ]).exists():
                    raise ValidationError("اختر قاعة بديلة أو حدد موقعاً خاصاً قبل إرسال الطلبات.")
                venue_first = True
                selections = selections.filter(service_id=hall.service_id)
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
    already_booked = 0
    if service_ids is not None or event.coordinated_booking:
        already_booked = event.bookings.filter(
            status__in=[Booking.Status.PENDING, Booking.Status.CONFIRMED, Booking.Status.COMPLETED],
        ).exclude(service_id__in=[item["service_id"] for item in items]).aggregate(total=Sum("total_price"))["total"] or 0
    is_over_budget = budget is not None and total + already_booked > budget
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
        **({"service_ids": service_ids, "already_booked": str(already_booked)} if service_ids is not None else {}),
        **({"coordinated": True, "venue_first": venue_first, "already_booked": str(already_booked)} if event.coordinated_booking else {}),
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
        service_ids=saved.get("service_ids"),
    )
    if saved != current:
        raise PriceChangedError()
    if current["is_over_budget"] and not current["over_budget_acknowledged"]:
        raise ValidationError("المجموع يتجاوز الميزانية، يلزم إقرار صريح قبل الإرسال.")
    return current