
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.storage import default_storage
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import ProtectedError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.decorators import provider_required
from apps.bookings.exceptions import BookingBusyError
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

MODERATION_DELETE_MESSAGE = (
    "لا يمكن حذف خدمة موقوفة إدارياً. "
    "تواصل مع إدارة المنصة لمعالجة قرار الإيقاف."
)


# ==========================================
# PROVIDER PROFILE
# ==========================================

def get_profile(user):

    return ProviderProfile.objects.filter(
        user=user,
    ).first()


# ==========================================
# SERVICE LIST
# ==========================================

@provider_required
def service_list(request):

    provider = get_profile(request.user)

    form = ServiceFilterForm(
        request.GET or None,
    )

    filters = (
        form.cleaned_data
        if form.is_valid()
        else {}
    )

    services = Service.objects.none()

    if provider is not None:

        services = (
            Service.objects.for_provider(provider)
            .select_related("category")
        )

    if filters.get("q"):

        services = services.filter(
            name__icontains=filters["q"],
        )

    if filters.get("category"):

        services = services.filter(
            category=filters["category"],
        )

    if filters.get("status"):

        services = services.filter(
            status=filters["status"],
        )

    services = services.order_by(
        SORTS.get(
            filters.get("sort") or "newest",
            "newest",
        ),
        "pk",
    )

    paginator = Paginator(
        services,
        PAGE_SIZE,
    )

    page_obj = paginator.get_page(
        request.GET.get("page"),
    )

    params = request.GET.copy()

    params.pop("page", None)

    context = {

        "form": form,
        "page_obj": page_obj,
        "paginator": paginator,
        "querystring": params.urlencode(),

        "has_filters": any(
            filters.get(key)
            for key in ("q", "category", "status")
        ),

    }

    return render(
        request,
        "services/service_list.html",
        context,
    )


# ==========================================
# CREATE SERVICE
# ==========================================

@provider_required
def service_create(request):

    provider = get_profile(request.user)

    if provider is None:

        messages.info(
            request,
            "أنشئ ملفك التجاري أولاً ثم أضف خدماتك.",
        )

        return redirect(
            "providers:profile_edit",
        )

    if request.method == "POST":

        form = ServiceForm(
            request.POST,
            request.FILES,
            provider=provider,
        )

        if form.is_valid():

            form.save()

            messages.success(
                request,
                "تم حفظ الخدمة.",
            )

            return redirect(
                "providers:services",
            )

        messages.error(
            request,
            "تحقق من الحقول المظللة وأعد المحاولة.",
        )

    else:

        form = ServiceForm(
            provider=provider,
        )

    return render(

        request,

        "services/service_form.html",

        {
            "form": form,
            "page_title": "إضافة خدمة",
        },

    )


# ==========================================
# EDIT SERVICE
# ==========================================

@provider_required
def service_edit(request, pk):

    provider = get_profile(request.user)

    if provider is None:

        raise Http404("Service not found")

    service = get_object_or_404(
        Service,
        pk=pk,
        provider=provider,
    )

    if service.status == Service.Status.ARCHIVED:

        messages.info(
            request,
            "الخدمة مؤرشفة. استعدها أولاً إذا أردت تعديلها.",
        )

        return redirect(
            "providers:services",
        )

    if request.method == "POST":

        form = ServiceForm(
            request.POST,
            request.FILES,
            provider=provider,
            instance=service,
        )

        if form.is_valid():

            service = form.save()

            # Read the latest moderation decision.
            service.refresh_from_db(
                fields=[
                    "moderation_status",
                    "moderation_reason",
                    "moderated_at",
                    "moderated_by",
                ],
            )

            messages.success(
                request,
                "تم تحديث الخدمة.",
            )

            if service.is_administratively_suspended:

                messages.warning(

                    request,

                    "تم حفظ التعديلات، لكن الخدمة لا تزال "
                    "موقوفة إدارياً حتى ترفع الإدارة الإيقاف.",

                )

            return redirect(
                "providers:services",
            )

        messages.error(
            request,
            "تحقق من الحقول المظللة وأعد المحاولة.",
        )

    else:

        form = ServiceForm(
            provider=provider,
            instance=service,
        )

    return render(

        request,

        "services/service_form.html",

        {
            "form": form,
            "page_title": "تعديل خدمة",
            "service": service,
        },

    )


# ==========================================
# OWNERSHIP HELPERS
# ==========================================

def get_owned_service(request, pk):

    """
    خدمة المزوّد الحالي فقط.
    أي خدمة لمزوّد آخر ترجع 404.
    """

    provider = get_profile(request.user)

    if provider is None:

        raise Http404("Service not found")

    return get_object_or_404(
        Service,
        pk=pk,
        provider=provider,
    )


# ==========================================
# DYNAMIC DETAIL ROWS
# ==========================================

def build_detail_rows(service):

    details = service.details or {}

    rows = []

    for spec in service.category.fields_schema:

        value = details.get(spec["name"])

        if value is None or value == "":
            continue

        if spec["kind"] == "bool":

            value = "نعم" if value else "لا"

        rows.append({
            "label": spec["label"],
            "value": value,
        })

    return rows


# ==========================================
# SERVICE VISIBILITY
# ==========================================

def visibility_note(service):

    # Administrative suspension takes priority.

    if service.is_administratively_suspended:

        return (
            "الخدمة موقوفة إدارياً ولا تظهر للعملاء "
            "حتى يتم رفع الإيقاف من إدارة المنصة."
        )

    if service.status == Service.Status.ARCHIVED:

        return "الخدمة مؤرشفة ولا تظهر للعملاء."

    if service.status == Service.Status.DRAFT:

        return "الخدمة مسودة ولا تظهر للعملاء حتى تنشرها."

    if not service.provider.is_approved:

        return (
            "حسابك غير معتمد أو موقوف حالياً، "
            "ولن تظهر خدماتك للعملاء."
        )

    if not service.category.is_active:

        return (
            "فئة هذه الخدمة معطّلة حالياً، "
            "ولا تظهر للعملاء."
        )

    if not Service.objects.public().filter(
        pk=service.pk,
    ).exists():

        return (
            "الخدمة لا تستوفي شروط الظهور الحالية."
        )

    return ""


# ==========================================
# SERVICE PREVIEW
# ==========================================

@provider_required
def service_preview(request, pk):

    service = get_owned_service(
        request,
        pk,
    )

    context = {

        "service": service,

        "detail_rows": build_detail_rows(
            service,
        ),

        "images": list(
            service.images.all(),
        ),

        "note": visibility_note(service),

        "is_administratively_suspended": (
            service.is_administratively_suspended
        ),

        "moderation_reason": (
            service.moderation_reason
            if service.is_administratively_suspended
            else ""
        ),

    }

    return render(
        request,
        "services/service_preview.html",
        context,
    )


# ==========================================
# ARCHIVE SERVICE
# ==========================================

@provider_required
@require_POST
def service_archive(request, pk):

    service = get_owned_service(
        request,
        pk,
    )

    service.status = Service.Status.ARCHIVED

    # Publication state only.

    service.save(
        update_fields=[
            "status",
            "updated_at",
        ],
    )

    messages.success(
        request,
        "تمت أرشفة الخدمة ولن تظهر للعملاء.",
    )

    return redirect(
        "providers:services",
    )


# ==========================================
# RESTORE SERVICE
# ==========================================

@provider_required
@require_POST
def service_restore(request, pk):

    service = get_owned_service(
        request,
        pk,
    )

    service.status = Service.Status.DRAFT

    # Restore publication status without changing
    # the administrative moderation decision.

    service.save(
        update_fields=[
            "status",
            "updated_at",
        ],
    )

    service.refresh_from_db(
        fields=["moderation_status"],
    )

    messages.success(
        request,
        "تمت استعادة الخدمة كمسودة. عدّلها وانشرها عند الجاهزية.",
    )

    if service.is_administratively_suspended:

        messages.warning(

            request,

            "استعادة الخدمة لا تلغي قرار الإيقاف الإداري.",

        )

    return redirect(
        "providers:services",
    )


# ==========================================
# GUARDED SERVICE DELETION
# ==========================================

def _delete_owned_service(*, actor_id, service_id):

    """
    Execute deletion inside the shared write transaction.

    Always reload the actor and service before deletion.
    """

    User = get_user_model()

    actor = User.objects.filter(
        pk=actor_id,
    ).first()

    if actor is None or not actor.is_provider:

        raise PermissionDenied(
            "لا تملك صلاحية حذف الخدمة."
        )

    service = get_object_or_404(

        Service.objects.select_for_update(),

        pk=service_id,

        provider__user_id=actor.pk,

    )

    # A provider cannot erase an active
    # administrative suspension decision.

    if service.is_administratively_suspended:

        raise ValidationError(
            MODERATION_DELETE_MESSAGE
        )

    if service.has_bookings():

        raise ValidationError(

            "لا يمكن حذف خدمة عليها حجوزات. "
            "أرشفها بدلاً من حذفها."

        )

    image_names = [

        image.image.name

        for image in service.images.all()

        if image.image

    ]

    service.delete()

    # Remove physical files only after
    # the database transaction is committed.

    for name in image_names:

        transaction.on_commit(

            lambda name=name: default_storage.delete(name),

            robust=True,

        )


# ==========================================
# DELETE SERVICE VIEW
# ==========================================

@provider_required
def service_delete(request, pk):

    service = get_owned_service(
        request,
        pk,
    )

    if request.method == "POST":

        # Shared with booking and availability
        # operations to coordinate SQLite writes.

        from apps.bookings.services import (
            run_write_transaction,
        )

        try:

            run_write_transaction(
                lambda: _delete_owned_service(
                    actor_id=request.user.pk,
                    service_id=pk,
                )
            )

        except ProtectedError:

            messages.error(

                request,

                "لا يمكن حذف هذه الخدمة لأنها مرتبطة "
                "ببيانات أخرى. أرشفها بدلاً من ذلك.",

            )

            return redirect(
                "providers:services",
            )

        except ValidationError as error:

            messages.error(
                request,
                " ".join(error.messages),
            )

            return redirect(
                "providers:services",
            )

        except BookingBusyError:

            messages.warning(

                request,

                "النظام مشغول حالياً. "
                "أعد محاولة حذف الخدمة بعد قليل.",

            )

            return redirect(
                "providers:services",
            )

        messages.success(
            request,
            "تم حذف الخدمة نهائياً.",
        )

        return redirect(
            "providers:services",
        )

    # Do not display a deletion confirmation
    # for administratively suspended services.

    if service.is_administratively_suspended:

        messages.error(
            request,
            MODERATION_DELETE_MESSAGE,
        )

        return redirect(
            "providers:services",
        )

    blocked = service.has_bookings()

    return render(

        request,

        "services/service_confirm_delete.html",

        {
            "service": service,
            "blocked": blocked,
        },

    )


# ==========================================
# DELETE SERVICE IMAGE
# ==========================================

@provider_required
@require_POST
def service_image_delete(
    request,
    pk,
    image_pk,
):

    service = get_owned_service(
        request,
        pk,
    )

    image = get_object_or_404(
        ServiceImage,
        pk=image_pk,
        service=service,
    )

    was_cover = image.is_cover

    name = image.image.name

    with transaction.atomic():

        image.delete()

        if was_cover:

            replacement = (
                service.images.order_by(
                    "order",
                    "id",
                ).first()
            )

            if replacement is not None:

                replacement.is_cover = True

                replacement.save(
                    update_fields=["is_cover"],
                )

        if name:

            transaction.on_commit(

                lambda: default_storage.delete(name),

                robust=True,

            )

    messages.success(
        request,
        "تم حذف الصورة.",
    )

    return redirect(
        "providers:service_edit",
        pk=service.pk,
    )


# ==========================================
# SET COVER IMAGE
# ==========================================

@provider_required
@require_POST
def service_image_cover(
    request,
    pk,
    image_pk,
):

    service = get_owned_service(
        request,
        pk,
    )

    image = get_object_or_404(
        ServiceImage,
        pk=image_pk,
        service=service,
    )

    with transaction.atomic():

        service.images.filter(
            is_cover=True,
        ).update(
            is_cover=False,
        )

        image.is_cover = True

        image.save(
            update_fields=["is_cover"],
        )

    messages.success(
        request,
        "تم تعيين صورة الغلاف.",
    )

    return redirect(
        "providers:service_edit",
        pk=service.pk,
    )
