from django.core.paginator import Paginator
from django.shortcuts import render

from apps.accounts.decorators import provider_required

from .provider_forms import ServiceFilterForm

PAGE_SIZE = 12


@provider_required
def service_list(request):
    form = ServiceFilterForm(request.GET or None)
    filters = form.cleaned_data if form.is_valid() else {}

    # TODO: بعد اعتماد الموديلات، خدمات هذا المزوّد فقط:
    # Service.objects.filter(provider=request.user.provider_profile)
    # ثم تطبيق filters (q, category, status, sort) على الاستعلام.
    services = []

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
