from .models import EventNeed, NEEDS_BY_EVENT_TYPE


def ensure_event_needs(event):
    for category in NEEDS_BY_EVENT_TYPE.get(event.event_type, []):
        EventNeed.objects.get_or_create(event=event, category=category)