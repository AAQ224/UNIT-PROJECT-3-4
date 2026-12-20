"""Read-only event coordination status from actual selections and bookings."""
import re

from django.urls import reverse

from apps.bookings.models import Booking
from .category_mapping import VENUE_SLUGS

ACTIVE = {Booking.Status.PENDING, Booking.Status.CONFIRMED, Booking.Status.COMPLETED}
ACCEPTED = {Booking.Status.CONFIRMED, Booking.Status.COMPLETED}


def event_progress(event):
    selections = list(event.selected_services.select_related("service", "service__category"))
    bookings = list(event.bookings.order_by("-pk"))
    active_by_service = {}
    latest_by_service = {}
    for booking in bookings:
        latest_by_service.setdefault(booking.service_id, booking)
        if booking.status in ACTIVE:
            active_by_service.setdefault(booking.service_id, booking)
    venue = next((s for s in selections if s.service.category.slug in VENUE_SLUGS), None)
    venue_booking = active_by_service.get(venue.service_id) if venue else None
    last_venue = latest_by_service.get(venue.service_id) if venue else None
    venue_ready = (event.venue_choice == "private" and bool(event.location or event.location_maps_url)) or (
        event.venue_choice == "platform" and venue_booking is not None and venue_booking.status in ACCEPTED
    )
    rows = []
    for selection in selections:
        is_venue = selection.service.category.slug in VENUE_SLUGS
        booking = active_by_service.get(selection.service_id) or latest_by_service.get(selection.service_id)
        if booking:
            state, label = booking.status, booking.get_status_display()
        elif not is_venue and not venue_ready:
            state, label = "waiting", "بانتظار اعتماد الموقع"
        else:
            state, label = "draft", "لم يُرسل الطلب"
        rows.append({"name": selection.service.name, "state": state, "label": label, "booking_id": booking.pk if booking else None})
    venue_failed = bool(event.venue_choice == "platform" and last_venue and last_venue.status in {
        Booking.Status.REJECTED, Booking.Status.CANCELLED,
    } and not venue_booking)
    venue_pending = bool(venue_booking and venue_booking.status == Booking.Status.PENDING)
    can_review = bool(selections and (
        (venue_ready and any(s.service_id not in active_by_service for s in selections))
        or (event.venue_choice == "platform" and venue and not venue_booking and not venue_failed)
    ))
    return {
        "rows": rows, "venue_ready": venue_ready, "venue_pending": venue_pending,
        "venue_failed": venue_failed, "can_review": can_review,
        "all_accepted": bool(rows and venue_ready and all(row["state"] in ACCEPTED for row in rows)),
    }


def coordination_email(notification):
    """Only genuine booking events to this event's customer expose its plan."""
    if notification.notification_type != "booking" or notification.broadcast_id or not notification.recipient.is_customer:
        return None
    match = re.fullmatch(r"booking:([1-9][0-9]{0,18}):(created|confirmed|rejected|cancelled|completed)", notification.deduplication_key or "")
    if not match:
        return None
    booking = Booking.objects.select_related("event").filter(
        pk=int(match.group(1)), event__owner_id=notification.recipient_id,
        event__coordinated_booking=True,
    ).first()
    if not booking:
        return None
    event = booking.event
    progress = event_progress(event)
    return {
        **progress, "title": event.title,
        "event_path": reverse("events:event_detail", args=[event.pk]),
        "services_path": reverse("events:journey_services", args=[event.pk]),
        "location_path": reverse("events:journey_location", args=[event.pk]),
        "review_path": reverse("events:journey_review", args=[event.pk]),
    }
