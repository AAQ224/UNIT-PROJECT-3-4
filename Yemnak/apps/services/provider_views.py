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


from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect

from .provider_forms import ServiceForm


@provider_required
def service_create(request):
    if request.method == "POST":
        form = ServiceForm(request.POST, request.FILES)
        if form.is_valid():
            # TODO: حفظ الخدمة بعد اعتماد الموديلات:
            # Service.objects.create(provider=..., details=form.get_details(), ...)
            messages.info(
                request,
                "البيانات صحيحة. سيتم تفعيل الحفظ بعد اعتماد قاعدة البيانات.",
            )
            return redirect("providers:service_create")
        messages.error(request, "تحقق من الحقول المظللة وأعد المحاولة.")
    else:
        form = ServiceForm()
    return render(
        request, "services/service_form.html",
        {"form": form, "page_title": "إضافة خدمة"},
    )


@provider_required
def service_edit(request, pk):
    # TODO: بعد الموديلات: خدمة هذا المزوّد فقط، وأي خدمة غيره ترجع 404:
    # service = get_object_or_404(Service, pk=pk, provider__user=request.user)
    raise Http404("Service not found")
