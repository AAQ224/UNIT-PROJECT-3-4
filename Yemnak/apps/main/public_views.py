from django.core.paginator import Paginator
from django.db.models import Prefetch, Q
from django.shortcuts import render


from apps.reviews.public_selectors import get_service_rating_summaries
from apps.services.availability import get_available_services
from apps.services.models import Service, ServiceImage

from .public_forms import ServiceFilterForm

PAGE_SIZE = 12

SORT_FIELDS = {
    "newest": ("-created_at", "-id"),
    "price_asc": ("base_price", "id"),
    "price_desc": ("-base_price", "id"),
}


def _filter_services(services, data):
    query = data.get("q")
    if query:
        services = services.filter(
            Q(name__icontains=query)
            | Q(description__icontains=query)
            | Q(provider__business_name__icontains=query)
        )
    if data.get("category"):
        services = services.filter(category=data["category"])
    if data.get("city"):
        services = services.filter(city__icontains=data["city"])
    if data.get("min_price") is not None:
        services = services.filter(base_price__gte=data["min_price"])
    if data.get("max_price") is not None:
        services = services.filter(base_price__lte=data["max_price"])
    if data.get("guests"):
        guests = data["guests"]
        too_small = services.filter(
            capacity__gte=1, capacity__lt=guests
        ).values("pk")
        legacy_too_small = services.filter(
            Q(capacity__isnull=True) | Q(capacity__lt=1),
            details__max_guests__gte=1,
            details__max_guests__lt=guests,
        ).values("pk")
        services = services.exclude(pk__in=too_small).exclude(
            pk__in=legacy_too_small
        )
    if data.get("date"):
        services = get_available_services(queryset=services, date=data["date"])
    return services


def service_list(request):
    form = ServiceFilterForm(request.GET)
    services = (
        Service.objects.public()
        .select_related("category", "provider")
        .prefetch_related(
            Prefetch(
                "images",
                queryset=ServiceImage.objects.order_by("-is_cover", "order", "id"),
            )
        )
    )

    sort = "newest"
    if form.is_valid():
        services = _filter_services(services, form.cleaned_data)
        sort = form.cleaned_data.get("sort") or "newest"
    services = services.order_by(*SORT_FIELDS.get(sort, SORT_FIELDS["newest"]))

    paginator = Paginator(services, PAGE_SIZE)
    page_obj = paginator.get_page(request.GET.get("page"))
    services_on_page = list(page_obj.object_list)

    rating_summaries = get_service_rating_summaries(
        service_ids=[
            service.pk
            for service in services_on_page
        ]
    )

    page_obj.object_list = services_on_page

    for service in services_on_page:
        images = list(service.images.all())
        service.card_image = images[0] if images else None
        service.rating_summary = rating_summaries[service.pk]

    params = request.GET.copy()
    params.pop("page", None)

    return render(
        request,
        "main/services/list.html",
        {
            "form": form,
            "page_obj": page_obj,
            "result_count": paginator.count,
            "querystring": params.urlencode(),
        },
    )