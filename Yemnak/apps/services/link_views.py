from django.http import JsonResponse
from django.views.decorators.http import require_POST

from apps.accounts.decorators import provider_required

from .maps_links import MapsLinkError, coordinates_from_link


@provider_required
@require_POST
def resolve_location(request):
    """Turn a pasted Google Maps link into coordinates for the form's map."""
    link = request.POST.get("link", "").strip()[:500]
    try:
        lat, lng = coordinates_from_link(link)
    except MapsLinkError as error:
        return JsonResponse({"ok": False, "error": error.message}, status=400)
    return JsonResponse(
        {"ok": True, "lat": format(lat, ".6f"), "lng": format(lng, ".6f")}
    )
