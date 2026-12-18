"""Google Maps links and the location block of the public service page.

Only free, key-less Google Maps URLs are used (no API key, no paid service).
"""

from urllib.parse import urlencode

from .pricing import CAPACITY_REQUIRED_SLUGS

DIRECTIONS_URL = "https://www.google.com/maps/dir/"
SEARCH_URL = "https://www.google.com/maps/search/"


def format_coordinate(value):
    return format(value, ".6f")


def directions_url(lat, lng):
    query = urlencode(
        {
            "api": "1",
            "destination": f"{format_coordinate(lat)},{format_coordinate(lng)}",
            "travelmode": "driving",
        },
        safe=",",
    )
    return f"{DIRECTIONS_URL}?{query}"


def search_url(text):
    return f"{SEARCH_URL}?{urlencode({'api': '1', 'query': text})}"


def location_context(service):
    """Return what the public page needs, or None when there is no location."""
    # Exact places are public only for fixed venues (halls, chalets).
    # Photographers, caterers, etc. often work from home: keep it private.
    if service.category.slug not in CAPACITY_REQUIRED_SLUGS:
        return None
    lat, lng = service.latitude, service.longitude
    address = (service.address or "").strip()
    city = (service.city or "").strip()
    if lat is not None and lng is not None:
        return {
            "has_point": True,
            "lat": format_coordinate(lat),
            "lng": format_coordinate(lng),
            "address": address,
            "city": city,
            "maps_url": directions_url(lat, lng),
        }
    text = " ".join(part for part in (address, city) if part)
    if address and text:
        return {
            "has_point": False,
            "address": address,
            "city": city,
            "maps_url": search_url(text),
        }
    return None
