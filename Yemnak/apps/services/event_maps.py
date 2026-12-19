"""Validate links intended to be opened by the booking participants.

No network requests: this checks the HTTPS host/path, not the actual location.
"""
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator

from .maps_links import extract_coordinates

GOOGLE_MAP_HOSTS = {
    "google.com", "www.google.com", "maps.google.com",
    "google.com.sa", "www.google.com.sa", "maps.google.com.sa",
}


def validate_event_maps_url(value):
    if not value:
        return
    message = "أدخل رابط موقع صالحاً من خرائط قوقل (HTTPS)."
    try:
        URLValidator(schemes=["https"])(value)
        parsed = urlsplit(value)
        if parsed.username or parsed.password or parsed.port not in (None, 443):
            raise ValidationError(message)
        host = parsed.hostname
        path = parsed.path
        if host == "maps.app.goo.gl" and path.strip("/"):
            return
        if host == "goo.gl" and path.startswith("/maps/"):
            return
        if host in GOOGLE_MAP_HOSTS and (path == "/maps" or path.startswith("/maps/")):
            return
        if host in {"maps.google.com", "maps.google.com.sa"} and path in ("", "/") and parsed.query:
            return
    except (ValueError, ValidationError):
        raise ValidationError(message)
    raise ValidationError(message)


def private_maps_url(value, address, city):
    from .maps import directions_url

    value = (value or "").strip()
    if value:
        validate_event_maps_url(value)
        point = extract_coordinates(value)
        return directions_url(*point) if point else value
    # Keep existing address-only events usable. This is a search, not an exact point.
    return address_search_url(address, city)


def address_search_url(address, city):
    from .maps import search_url

    text = " ".join(part.strip() for part in (address or "", city or "") if part.strip())
    return search_url(text) if text else ""
