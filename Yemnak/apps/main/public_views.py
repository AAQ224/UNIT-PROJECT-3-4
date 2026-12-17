from django.core.paginator import Paginator
from django.db.models import Prefetch, Q
from django.shortcuts import render

from apps.events.category_mapping import VENUE_SLUGS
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
        services = services.exclude(
            category__slug__in=VENUE_SLUGS, capacity__lt=data["guests"]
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
    for service in page_obj:
        images = list(service.images.all())
        service.card_image = images[0] if images else None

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