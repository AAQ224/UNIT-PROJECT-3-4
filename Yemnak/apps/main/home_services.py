
from django.db.models import Count, Prefetch, Q
from django.db.models import prefetch_related_objects

from apps.bookings.models import Booking
from apps.events.category_mapping import VENUE_SLUGS
from apps.reviews.public_selectors import get_service_rating_summaries
from apps.services.models import Service, ServiceImage


HOME_CITIES = (
    "الرياض",
    "جدة",
    "الدمام",
    "مكة المكرمة",
    "المدينة المنورة",
)

HOME_LIMIT = 6

DEMAND_STATUSES = (
    Booking.Status.CONFIRMED,
    Booking.Status.COMPLETED,
)


# ==========================================
# FEATURED SERVICES
# ==========================================

def get_featured_services(limit=HOME_LIMIT):

    return list(
        Service.objects.public()
        .select_related(
            "provider",
            "category",
        )
        .annotate(
            demand=Count(
                "bookings",
                filter=Q(
                    bookings__status__in=DEMAND_STATUSES
                ),
            )
        )
        .order_by(
            "-demand",
            "-pk",
        )[:limit]
    )


# ==========================================
# VENUES BY CITY
# ==========================================

def get_nearby_venues(city="", limit=HOME_LIMIT):

    venues = (
        Service.objects.public()
        .select_related(
            "provider",
            "category",
        )
        .filter(
            category__slug__in=VENUE_SLUGS
        )
    )

    if city in HOME_CITIES:

        venues = venues.filter(
            city=city
        )

    return list(
        venues.order_by("-pk")[:limit]
    )


# ==========================================
# HOME CARD DATA
# ==========================================

def prepare_home_cards(*collections):

    services = [
        service
        for collection in collections
        for service in collection
    ]

    if not services:
        return

    prefetch_related_objects(
        services,
        Prefetch(
            "images",
            queryset=ServiceImage.objects.order_by(
                "-is_cover",
                "order",
                "pk",
            ),
            to_attr="home_images",
        ),
    )

    summaries = get_service_rating_summaries(
        service_ids=[
            service.pk
            for service in services
        ]
    )

    for service in services:

        service.home_card_image = (
            service.home_images[0]
            if service.home_images
            else None
        )

        service.rating_summary = summaries[service.pk]
