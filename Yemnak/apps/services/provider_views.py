from django.contrib import messages
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounts.decorators import provider_required
from apps.providers.models import ProviderProfile

from .models import Service
from .provider_forms import ServiceFilterForm, ServiceForm

PAGE_SIZE = 12

SORTS = {
    "newest": "-created_at",
    "name": "name",
    "price_asc": "base_price",
    "price_desc": "-base_price",
}


def get_profile(user):
    return ProviderProfile.objects.filter(user=user).first()


@provider_required
def service_list(request):
    provider = get_profile(request.user)
    form = ServiceFilterForm(request.GET or None)
    filters = form.cleaned_data if form.is_valid() else {}

    # خدمات هذا المزوّد فقط.
    services = Service.objects.none()
    if provider is not None:
        services = (
            Service.objects.for_provider(provider)
            .select_related("category")
        )
    if filters.get("q"):
        services = services.filter(name__icontains=filters["q"])
    if filters.get("category"):
        services = services.filter(category=filters["category"])
    if filters.get("status"):
        services = services.filter(status=filters["status"])
    services = services.order_by(SORTS.get(filters.get("sort") or "newest"), "pk")

    paginator = Paginator(services, PAGE_SIZE)
    page_obj = paginator.get_page(request.GET.get("page"))

    params = request.GET.copy()
    params.pop("page", None)

    context = {
        "form": form,
        "page_obj": page_obj,
        "paginator": paginator,
        "querystring": params.urlencode(),
        "has_filters": any(filters.get(k) for k in ("q", "category", "status")),
    }
    return render(request, "services/service_list.html", context)


@provider_required
def service_create(request):
    provider = get_profile(request.user)
    if provider is None:
        messages.info(request, "أنشئ ملفك التجاري أولاً ثم أضف خدماتك.")
        return redirect("providers:profile_edit")

    if request.method == "POST":
        form = ServiceForm(request.POST, request.FILES, provider=provider)
        if form.is_valid():
            form.save()
            messages.success(request, "تم حفظ الخدمة.")
            return redirect("providers:services")
        messages.error(request, "تحقق من الحقول المظللة وأعد المحاولة.")
    else:
        form = ServiceForm(provider=provider)
    return render(
        request, "services/service_form.html",
        {"form": form, "page_title": "إضافة خدمة"},
    )


@provider_required
def service_edit(request, pk):
    provider = get_profile(request.user)
    if provider is None:
        raise Http404("Service not found")
    # خدمة هذا المزوّد فقط، وأي خدمة لمزوّد آخر ترجع 404.
    service = get_object_or_404(Service, pk=pk, provider=provider)

    if request.method == "POST":
        form = ServiceForm(
            request.POST, request.FILES, provider=provider, instance=service
        )
        if form.is_valid():
            form.save()
            messages.success(request, "تم تحديث الخدمة.")
            return redirect("providers:services")
        messages.error(request, "تحقق من الحقول المظللة وأعد المحاولة.")
    else:
        form = ServiceForm(provider=provider, instance=service)
    return render(
        request, "services/service_form.html",
        {"form": form, "page_title": "تعديل خدمة", "service": service},
    )
