from apps.services.models import Category

NEED_CATEGORY_SLUGS = {
    "venue": ("wedding-halls", "chalets"),
    "hospitality": ("hospitality",),
    "photography": ("photography",),
    "catering": ("catering",),
    "folk_band": ("folk-entertainment",),
    "decoration": ("decor",),
    "flowers": ("flowers-gifts",),
    "sound_lighting": ("sound-lighting",),
}

VENUE_SLUGS = NEED_CATEGORY_SLUGS["venue"]


def get_category_slugs_for_need(need_code):
    return NEED_CATEGORY_SLUGS.get(need_code, ())


def get_categories_for_need(need_code):
    slugs = get_category_slugs_for_need(need_code)
    if not slugs:
        return Category.objects.none()
    return Category.objects.filter(slug__in=slugs, is_active=True).order_by("order", "id")


def is_venue_category(category):
    return category.slug in VENUE_SLUGS