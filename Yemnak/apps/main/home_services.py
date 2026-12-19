from django.db.models import Count, Q

from apps.events.category_mapping import VENUE_SLUGS
from apps.services.models import Service

HOME_CITIES = (
    "الرياض",
    "جدة",
    "الدمام",
    "مكة المكرمة",
    "المدينة المنورة",
)
HOME_LIMIT = 6


def get_featured_services(limit=HOME_LIMIT):
    return list(
        Service.objects.public()
        .select_related("provider", "category")
        .annotate(
            demand=Count(
                "bookings",
                filter=Q(bookings__status__in=["confirmed", "completed"]),
            )
        )
        .order_by("-demand", "-pk")[:limit]
    )


def get_nearby_venues(city="", limit=HOME_LIMIT):
    venues = (
        Service.objects.public()
        .select_related("provider", "category")
        .filter(category__slug__in=list(VENUE_SLUGS))
    )

    if city in HOME_CITIES:
        venues = venues.filter(city=city)

    return list(venues.order_by("-pk")[:limit])