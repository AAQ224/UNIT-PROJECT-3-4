from django.shortcuts import render
from .home_services import (
    HOME_CITIES,
    get_featured_services,
    get_nearby_venues,
    prepare_home_cards,
)


def index(request):

    occasions = [
        {
            "name": "زواج",
            "slug": "wedding",
            "description": "ليلة العمر بكل تفاصيلها",
            "image": "main/images/occasions/wedding.webp",
            "icon": "bi-heart",
        },
        {
            "name": "حفل تخرج",
            "slug": "graduation",
            "description": "احتفل بإنجازك",
            "image": "main/images/occasions/graduation.webp",
            "icon": "bi-mortarboard",
        },
        {
            "name": "مولود جديد",
            "slug": "newborn",
            "description": "فرحة وصول الغالي",
            "image": "main/images/occasions/newborn.webp",
            "icon": "bi-balloon-heart",
        },
        {
            "name": "ملكة وخطوبة",
            "slug": "engagement",
            "description": "بداية حكاية جميلة",
            "image": "main/images/occasions/engagement.webp",
            "icon": "bi-gem",
        },
        {
            "name": "اجتماع عائلي",
            "slug": "family",
            "description": "جمعة الأحباب",
            "image": "main/images/occasions/family.webp",
            "icon": "bi-people",
        },
        {
            "name": "مناسبة أخرى",
            "slug": "other",
            "description": "لكل فرحة تفاصيلها",
            "image": "main/images/occasions/other.webp",
            "icon": "bi-calendar-heart",
        },
    ]

    selected_city = request.GET.get("city", "").strip()
    if selected_city not in HOME_CITIES:
        selected_city = ""

    featured_services = get_featured_services()

    nearby_venues = get_nearby_venues(selected_city)

    prepare_home_cards(
        featured_services,
        nearby_venues,
    )

    context = {
        "occasions": occasions,
        "featured_services": featured_services,
        "nearby_venues": nearby_venues,
        "home_cities": HOME_CITIES,
        "selected_city": selected_city,
    }

    return render(request, "main/index.html", context)