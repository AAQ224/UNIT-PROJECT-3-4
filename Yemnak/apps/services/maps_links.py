"""Read a venue location out of a Google Maps link (no API key, no paid service).

Supported: full links (place pages, @lat,lng, ?q=lat,lng, destination=lat,lng)
and short links (maps.app.goo.gl), which are followed one hop at a time.
Only Google hosts are ever requested, so this cannot be used to reach
other servers.
"""

import re
import urllib.error
import urllib.request
from decimal import Decimal
from urllib.parse import parse_qs, unquote, urljoin, urlparse

MAX_REDIRECTS = 5
TIMEOUT_SECONDS = 5
SHORT_HOSTS = {"maps.app.goo.gl", "goo.gl"}
GOOGLE_HOST = re.compile(r"^(?:[a-z0-9-]+\.)*google\.(?:com(?:\.[a-z]{2})?|[a-z]{2})$")

NOT_GOOGLE = "\u0627\u0644\u0631\u0627\u0628\u0637 \u0644\u0627\u0632\u0645 \u064a\u0643\u0648\u0646 \u0645\u0646 \u0642\u0648\u0642\u0644 \u0645\u0627\u0628."
UNREADABLE = (
    "\u0645\u0627 \u0642\u062f\u0631\u0646\u0627 \u0646\u0642\u0631\u0623 \u0627\u0644\u0645\u0648\u0642\u0639 \u0645\u0646 \u0647\u0630\u0627 \u0627\u0644\u0631\u0627\u0628\u0637. "
    "\u062c\u0631\u0651\u0628 \u0627\u0644\u0631\u0627\u0628\u0637 \u0627\u0644\u0643\u0627\u0645\u0644 \u0645\u0646 \u0642\u0648\u0642\u0644 \u0645\u0627\u0628\u060c "
    "\u0623\u0648 \u062d\u062f\u062f \u0627\u0644\u0645\u0648\u0642\u0639 \u0639\u0644\u0649 \u0627\u0644\u062e\u0631\u064a\u0637\u0629."
)

_NUM = r"-?\d{1,3}(?:\.\d+)?"
_PLACE = re.compile(rf"!3d({_NUM})!4d({_NUM})")
_AT = re.compile(rf"@({_NUM}),({_NUM})")
_PAIR = re.compile(rf"^\s*({_NUM})\s*,\s*({_NUM})\s*$")
_PARAMS = ("q", "query", "ll", "destination", "daddr", "center")
_SIX = Decimal("0.000001")


class MapsLinkError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def is_allowed_link(url):
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https"):
        return False
    return host in SHORT_HOSTS or bool(GOOGLE_HOST.match(host))


def _point(lat, lng):
    lat, lng = Decimal(lat), Decimal(lng)
    if -90 <= lat <= 90 and -180 <= lng <= 180:
        return lat.quantize(_SIX), lng.quantize(_SIX)
    return None


def extract_coordinates(url):
    """Return (lat, lng) as Decimals found in the URL itself, or None."""
    text = unquote(url)
    for pattern in (_PLACE, _AT):
        match = pattern.search(text)
        if match:
            point = _point(match.group(1), match.group(2))
            if point:
                return point
    query = parse_qs(urlparse(url).query)
    for key in _PARAMS:
        for value in query.get(key, []):
            match = _PAIR.match(value)
            if match:
                point = _point(match.group(1), match.group(2))
                if point:
                    return point
    return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def next_hop(url):
    """Ask Google where this link redirects to (one request, no auto-follow)."""
    opener = urllib.request.build_opener(_NoRedirect)
    request = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (compatible; Yemnak/1.0)"}
    )
    try:
        response = opener.open(request, timeout=TIMEOUT_SECONDS)
    except urllib.error.HTTPError as error:
        location = error.headers.get("Location") if error.code in (301, 302, 303, 307, 308) else None
        if location:
            return urljoin(url, location)
        raise MapsLinkError(UNREADABLE)
    except (urllib.error.URLError, OSError, ValueError):
        raise MapsLinkError(UNREADABLE)
    response.close()
    raise MapsLinkError(UNREADABLE)


def coordinates_from_link(link):
    url = (link or "").strip()
    for _ in range(MAX_REDIRECTS + 1):
        if not is_allowed_link(url):
            raise MapsLinkError(NOT_GOOGLE)
        found = extract_coordinates(url)
        if found:
            return found
        url = next_hop(url)
    raise MapsLinkError(UNREADABLE)
