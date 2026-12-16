from django.contrib import messages
from django.core.files.storage import default_storage
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import ProtectedError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.decorators import provider_required
from apps.providers.models import ProviderProfile

from .models import Service, ServiceImage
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
    if service.status == Service.Status.ARCHIVED:
        messages.info(request, "الخدمة مؤرشفة. استعدها أولاً إذا أردت تعديلها.")
        return redirect("providers:services")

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


def get_owned_service(request, pk):
    """خدمة المزوّد الحالي فقط، وأي خدمة لمزوّد آخر ترجع 404."""
    provider = get_profile(request.user)
    if provider is None:
        raise Http404("Service not found")
    return get_object_or_404(Service, pk=pk, provider=provider)


def build_detail_rows(service):
    details = service.details or {}
    rows = []
    for spec in service.category.fields_schema:
        value = details.get(spec["name"])
        if value is None or value == "":
            continue
        if spec["kind"] == "bool":
            value = "نعم" if value else "لا"
        rows.append({"label": spec["label"], "value": value})
    return rows


def visibility_note(service):
    if service.status == Service.Status.ARCHIVED:
        return "الخدمة مؤرشفة ولا تظهر للعملاء."
    if service.status == Service.Status.DRAFT:
        return "الخدمة مسودة ولا تظهر للعملاء حتى تنشرها."
    if not service.provider.is_approved:
        return "حسابك غير معتمد أو موقوف حالياً، ولن تظهر خدماتك للعملاء."
    if not service.category.is_active:
        return "فئة هذه الخدمة معطّلة حالياً، ولا تظهر للعملاء."
    return ""


@provider_required
def service_preview(request, pk):
    service = get_owned_service(request, pk)
    context = {
        "service": service,
        "detail_rows": build_detail_rows(service),
        "images": list(service.images.all()),
        "note": visibility_note(service),
    }
    return render(request, "services/service_preview.html", context)


@provider_required
@require_POST
def service_archive(request, pk):
    service = get_owned_service(request, pk)
    service.status = Service.Status.ARCHIVED
    service.save(update_fields=["status", "updated_at"])
    messages.success(request, "تمت أرشفة الخدمة ولن تظهر للعملاء.")
    return redirect("providers:services")


@provider_required
@require_POST
def service_restore(request, pk):
    service = get_owned_service(request, pk)
    service.status = Service.Status.DRAFT
    service.save(update_fields=["status", "updated_at"])
    messages.success(request, "تمت استعادة الخدمة كمسودة. عدّلها وانشرها عند الجاهزية.")
    return redirect("providers:services")


@provider_required
def service_delete(request, pk):
    service = get_owned_service(request, pk)
    blocked = service.has_bookings()

    if request.method == "POST":
        if blocked:
            messages.error(
                request, "لا يمكن حذف خدمة عليها حجوزات. أرشفها بدلاً من حذفها."
            )
            return redirect("providers:services")
        image_names = [image.image.name for image in service.images.all()]
        try:
            service.delete()
        except ProtectedError:
            messages.error(
                request,
                "لا يمكن حذف هذه الخدمة لأنها مرتبطة ببيانات أخرى. أرشفها بدلاً من ذلك.",
            )
            return redirect("providers:services")
        for name in image_names:
            default_storage.delete(name)
        messages.success(request, "تم حذف الخدمة نهائياً.")
        return redirect("providers:services")

    return render(
        request,
        "services/service_confirm_delete.html",
        {"service": service, "blocked": blocked},
    )


@provider_required
@require_POST
def service_image_delete(request, pk, image_pk):
    service = get_owned_service(request, pk)
    image = get_object_or_404(ServiceImage, pk=image_pk, service=service)
    was_cover = image.is_cover
    name = image.image.name
    with transaction.atomic():
        image.delete()
        if was_cover:
            replacement = service.images.order_by("order", "id").first()
            if replacement is not None:
                replacement.is_cover = True
                replacement.save(update_fields=["is_cover"])
    default_storage.delete(name)
    messages.success(request, "تم حذف الصورة.")
    return redirect("providers:service_edit", pk=service.pk)


@provider_required
@require_POST
def service_image_cover(request, pk, image_pk):
    service = get_owned_service(request, pk)
    image = get_object_or_404(ServiceImage, pk=image_pk, service=service)
    with transaction.atomic():
        service.images.filter(is_cover=True).update(is_cover=False)
        image.is_cover = True
        image.save(update_fields=["is_cover"])
    messages.success(request, "تم تعيين صورة الغلاف.")
    return redirect("providers:service_edit", pk=service.pk)


@provider_required
def service_delete(request, pk):
    service = get_owned_service(request, pk)
    blocked = service.has_bookings()

    if request.method == "POST":
        if blocked:
            messages.error(
                request, "لا يمكن حذف خدمة عليها حجوزات. أرشفها بدلاً من حذفها."
            )
            return redirect("providers:services")
        image_names = [image.image.name for image in service.images.all()]
        try:
            service.delete()
        except ProtectedError:
            messages.error(
                request,
                "لا يمكن حذف هذه الخدمة لأنها مرتبطة ببيانات أخرى. أرشفها بدلاً من ذلك.",
            )
            return redirect("providers:services")
        for name in image_names:
            default_storage.delete(name)
        messages.success(request, "تم حذف الخدمة نهائياً.")
        return redirect("providers:services")

    return render(
        request,
        "services/service_confirm_delete.html",
        {"service": service, "blocked": blocked},
    )


@provider_required
@require_POST
def service_image_delete(request, pk, image_pk):
    service = get_owned_service(request, pk)
    image = get_object_or_404(ServiceImage, pk=image_pk, service=service)
    was_cover = image.is_cover
    name = image.image.name
    with transaction.atomic():
        image.delete()
        if was_cover:
            replacement = service.images.order_by("order", "id").first()
            if replacement is not None:
                replacement.is_cover = True
                replacement.save(update_fields=["is_cover"])
    default_storage.delete(name)
    messages.success(request, "تم حذف الصورة.")
    return redirect("providers:service_edit", pk=service.pk)


@provider_required
@require_POST
def service_image_cover(request, pk, image_pk):
    service = get_owned_service(request, pk)
    image = get_object_or_404(ServiceImage, pk=image_pk, service=service)
    with transaction.atomic():
        service.images.filter(is_cover=True).update(is_cover=False)
        image.is_cover = True
        image.save(update_fields=["is_cover"])
    messages.success(request, "تم تعيين صورة الغلاف.")
    return redirect("providers:service_edit", pk=service.pk)
