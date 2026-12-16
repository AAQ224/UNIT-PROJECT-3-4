
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Q, Exists, OuterRef
from django.shortcuts import render, get_object_or_404
from django.views.decorators.http import require_safe

from apps.accounts.decorators import admin_required
from apps.providers.models import ProviderProfile
from apps.services.models import (
    Category,
    Service,
    ServiceAvailability,
    MAX_IMAGES_PER_SERVICE,
)
from apps.services.validators import (
    validate_details,
    validate_features,
    validate_fields_schema,
)


# ==========================================
# SERVICE STATISTICS
# ==========================================

def get_service_statistics():

    public_services = (
        Service.objects.public()
        .order_by()
        .values("pk")
    )

    return Service.objects.aggregate(

        total_services=Count("id"),

        published_services=Count(
            "id",
            filter=Q(
                status=Service.Status.PUBLISHED,
            ),
        ),

        draft_services=Count(
            "id",
            filter=Q(
                status=Service.Status.DRAFT,
            ),
        ),

        archived_services=Count(
            "id",
            filter=Q(
                status=Service.Status.ARCHIVED,
            ),
        ),

        visible_services=Count(
            "id",
            filter=Q(
                pk__in=public_services,
            ),
        ),

        hidden_published_services=Count(
            "id",
            filter=(
                Q(status=Service.Status.PUBLISHED)
                & ~Q(pk__in=public_services)
            ),
        ),

        total_providers=Count(
            "provider",
            distinct=True,
        ),

        total_categories=Count(
            "category",
            distinct=True,
        ),

    )


# ==========================================
# SERVICE VISIBILITY
# ==========================================

def get_service_visibility_reasons(service):

    reasons = []

    if service.status == Service.Status.DRAFT:

        reasons.append(
            "الخدمة لا تزال مسودة."
        )

    elif service.status == Service.Status.ARCHIVED:

        reasons.append(
            "الخدمة مؤرشفة."
        )

    elif service.status != Service.Status.PUBLISHED:

        reasons.append(
            "حالة نشر الخدمة غير معروفة."
        )

    if service.provider.status != ProviderProfile.Status.ACTIVE:

        reasons.append(
            "مزود الخدمة غير نشط."
        )

    if (
        service.provider.verification_status
        != ProviderProfile.Verification.APPROVED
    ):

        reasons.append(
            "مزود الخدمة غير معتمد."
        )

    if not service.category.is_active:

        reasons.append(
            "تصنيف الخدمة غير مفعل."
        )

    return reasons


# ==========================================
# BASE SERVICES QUERYSET
# ==========================================

def get_services_queryset():

    public_services = (
        Service.objects.public()
        .filter(pk=OuterRef("pk"))
    )

    return (

        Service.objects.select_related(
            "provider",
            "provider__user",
            "category",
        ).annotate(

            images_count=Count(
                "images",
                distinct=True,
            ),

            is_publicly_visible=Exists(
                public_services,
            ),

        ).prefetch_related(
            "images",
        )

    )


# ==========================================
# DYNAMIC FIELD TYPE LABELS
# ==========================================

FIELD_KIND_LABELS = {

    "int": "عدد صحيح",

    "decimal": "عدد عشري",

    "text": "نص",

    "bool": "نعم / لا",

}


# ==========================================
# DYNAMIC FIELD DISPLAY
# ==========================================

def format_dynamic_field_value(value, kind):

    if value is None or value == "":

        return "غير محدد"

    if kind == "bool" and isinstance(value, bool):

        return "نعم" if value else "لا"

    return str(value)


# ==========================================
# SERVICE DETAILS VALIDATION
# ==========================================

def get_service_details_report(service):

    schema = service.category.fields_schema

    details = service.details

    rows = []

    schema_errors = []

    validation_errors = []

    publication_errors = []

    unknown_fields = []

    # Validate Category Schema

    try:

        validate_fields_schema(schema)

    except ValidationError as error:

        schema_errors.extend(error.messages)

    except (TypeError, KeyError, AttributeError):

        schema_errors.append(
            "يحتوي مخطط التصنيف على بنية غير صالحة."
        )

    schema_is_valid = not schema_errors

    details_is_dict = isinstance(details, dict)

    # Safe Defaults

    statistics = {

        "total_fields": 0,

        "required_fields": 0,

        "optional_fields": 0,

        "filled_fields": 0,

        "valid_fields": 0,

        "missing_required_fields": 0,

        "missing_optional_fields": 0,

        "invalid_fields": 0,

        "unknown_fields": 0,

        "completion_percentage": 0,

    }

    # Detect Invalid Details Structure

    if not details_is_dict:

        validation_errors.append(
            "تفاصيل الخدمة يجب أن تكون كائناً."
        )

    # Inspect Schema Fields

    if schema_is_valid:

        known_names = set()

        for field in schema:

            name = field["name"]

            label = field["label"]

            kind = field["kind"]

            required = field.get(
                "required",
                False,
            )

            value = (
                details.get(name)
                if details_is_dict
                else None
            )

            known_names.add(name)

            is_filled = (
                value is not None
                and value != ""
            )

            statistics["total_fields"] += 1

            if required:

                statistics["required_fields"] += 1

            else:

                statistics["optional_fields"] += 1

            field_errors = []

            if not is_filled:

                if required:

                    status = "missing_required"

                    status_label = "إلزامي غير مكتمل"

                    statistics[
                        "missing_required_fields"
                    ] += 1

                else:

                    status = "missing_optional"

                    status_label = "اختياري غير محدد"

                    statistics[
                        "missing_optional_fields"
                    ] += 1

            else:

                statistics["filled_fields"] += 1

                try:

                    validate_details(
                        [field],
                        {name: value},
                        require_complete=True,
                    )

                except ValidationError as error:

                    field_errors = error.messages

                if field_errors:

                    status = "invalid"

                    status_label = "قيمة غير صالحة"

                    statistics["invalid_fields"] += 1

                else:

                    status = "valid"

                    status_label = "مكتمل"

                    statistics["valid_fields"] += 1

            rows.append({

                "name": name,

                "label": label,

                "kind": kind,

                "kind_label": FIELD_KIND_LABELS.get(
                    kind,
                    kind,
                ),

                "required": required,

                "help": (
                    field.get("help")
                    if isinstance(field.get("help"), str)
                    else ""
                ),

                "value": value,

                "display_value": (
                    format_dynamic_field_value(
                        value,
                        kind,
                    )
                ),

                "is_filled": is_filled,

                "status": status,

                "status_label": status_label,

                "errors": field_errors,

            })

        # Unknown Fields

        if details_is_dict:

            for key, value in details.items():

                if key not in known_names:

                    unknown_fields.append({

                        "name": key,

                        "value": value,

                        "display_value": str(value),

                    })

        statistics["unknown_fields"] = len(
            unknown_fields
        )

        if statistics["total_fields"]:

            statistics["completion_percentage"] = round(

                statistics["valid_fields"]
                / statistics["total_fields"]
                * 100

            )

        else:

            statistics["completion_percentage"] = 100

    # Validate Current Service Status

    if schema_is_valid and details_is_dict:

        try:

            validate_details(

                schema,

                details,

                require_complete=(
                    service.status
                    == Service.Status.PUBLISHED
                ),

            )

        except ValidationError as error:

            validation_errors.extend(
                error.messages
            )

        # Independent Publication Check

        try:

            validate_details(

                schema,

                details,

                require_complete=True,

            )

        except ValidationError as error:

            publication_errors.extend(
                error.messages
            )

    # Determine Report Status

    is_valid = (

        schema_is_valid

        and details_is_dict

        and not validation_errors

    )

    meets_publication_requirements = (

        schema_is_valid

        and details_is_dict

        and not publication_errors

    )

    return {

        "rows": rows,

        "statistics": statistics,

        "schema_is_valid": schema_is_valid,

        "details_is_dict": details_is_dict,

        "is_valid": is_valid,

        "meets_publication_requirements": (
            meets_publication_requirements
        ),

        "schema_errors": schema_errors,

        "validation_errors": validation_errors,

        "publication_errors": publication_errors,

        "unknown_fields": unknown_fields,

    }


# ==========================================
# SERVICE FEATURES VALIDATION
# ==========================================

def get_service_features_report(service):

    errors = []

    try:

        validate_features(service.features)

    except ValidationError as error:

        errors.extend(error.messages)

    features = (

        service.features

        if isinstance(service.features, list)

        else []

    )

    return {

        "features": features,

        "count": len(features),

        "is_valid": not errors,

        "errors": errors,

    }


# ==========================================
# SERVICE IMAGE GALLERY
# ==========================================

def get_service_image_report(service):

    images = list(
        service.images.all()
    )

    explicit_cover = next(

        (
            image
            for image in images
            if image.is_cover
        ),

        None,

    )

    effective_cover = service.cover_image

    gallery_images = []

    for image in images:

        gallery_images.append({

            "id": image.pk,

            "url": (
                image.image.url
                if image.image
                else ""
            ),

            "alt_text": (
                image.alt_text
                or service.name
            ),

            "order": image.order,

            "is_cover": image.is_cover,

            "is_effective_cover": (

                effective_cover is not None

                and image.pk == effective_cover.pk

            ),

            "created_at": image.created_at,

        })

    return {

        "images": gallery_images,

        "total_images": len(images),

        "max_images": MAX_IMAGES_PER_SERVICE,

        "remaining_slots": max(

            0,

            MAX_IMAGES_PER_SERVICE - len(images),

        ),

        "has_explicit_cover": (
            explicit_cover is not None
        ),

        "has_effective_cover": (
            effective_cover is not None
        ),

        "cover_image_id": (

            effective_cover.pk

            if effective_cover

            else None

        ),

        "exceeds_limit": (
            len(images) > MAX_IMAGES_PER_SERVICE
        ),

    }


# ==========================================
# SERVICES LIST
# ==========================================

@admin_required
@require_safe
def services_list(request):

    statistics = get_service_statistics()

    services = get_services_queryset()

    categories = Category.objects.order_by(
        "order",
        "name",
        "pk",
    )

    providers = (
        ProviderProfile.objects.filter(
            services__isnull=False,
        ).order_by(
            "business_name",
            "pk",
        ).distinct()
    )

    cities = (
        Service.objects.exclude(
            city="",
        ).order_by(
            "city",
        ).values_list(
            "city",
            flat=True,
        ).distinct()
    )

    # Request Parameters

    search = request.GET.get(
        "q",
        "",
    ).strip()[:150]

    selected_category = request.GET.get(
        "category",
        "",
    ).strip()

    selected_provider = request.GET.get(
        "provider",
        "",
    ).strip()

    city = request.GET.get(
        "city",
        "",
    ).strip()

    status = request.GET.get(
        "status",
        "",
    )

    pricing_unit = request.GET.get(
        "pricing_unit",
        "",
    )

    visibility = request.GET.get(
        "visibility",
        "",
    )

    sort = request.GET.get(
        "sort",
        "newest",
    )

    # Search

    if search:

        search_filter = (

            Q(name__icontains=search)

            | Q(description__icontains=search)

            | Q(category__name__icontains=search)

            | Q(provider__business_name__icontains=search)

            | Q(provider__user__username__icontains=search)

            | Q(city__icontains=search)

            | Q(address__icontains=search)

        )

        numeric_search = search.lstrip("#")

        if (

            numeric_search.isascii()

            and numeric_search.isdigit()

            and len(numeric_search) <= 18

        ):

            search_filter |= Q(
                pk=int(numeric_search),
            )

        services = services.filter(
            search_filter,
        )

    # Category Filter

    if selected_category:

        services = services.filter(
            category__slug=selected_category,
        )

    # Provider Filter

    if selected_provider:

        if (

            selected_provider.isascii()

            and selected_provider.isdigit()

            and len(selected_provider) <= 18

        ):

            services = services.filter(
                provider_id=int(selected_provider),
            )

        else:

            selected_provider = ""

    # City Filter

    if city:

        services = services.filter(
            city__iexact=city,
        )

    # Status Filter

    if status in Service.Status.values:

        services = services.filter(
            status=status,
        )

    else:

        status = ""

    # Pricing Unit Filter

    if pricing_unit in Service.PricingUnit.values:

        services = services.filter(
            pricing_unit=pricing_unit,
        )

    else:

        pricing_unit = ""

    # Visibility Filter

    if visibility == "visible":

        services = services.filter(
            is_publicly_visible=True,
        )

    elif visibility == "hidden":

        services = services.filter(
            is_publicly_visible=False,
        )

    elif visibility == "hidden_published":

        services = services.filter(
            status=Service.Status.PUBLISHED,
            is_publicly_visible=False,
        )

    else:

        visibility = ""

    # Sorting

    sorting_options = {

        "newest": (
            "-created_at",
            "-pk",
        ),

        "oldest": (
            "created_at",
            "pk",
        ),

        "name": (
            "name",
            "pk",
        ),

        "price_high": (
            "-base_price",
            "-pk",
        ),

        "price_low": (
            "base_price",
            "pk",
        ),

        "updated": (
            "-updated_at",
            "-pk",
        ),

        "images_high": (
            "-images_count",
            "-pk",
        ),

        "images_low": (
            "images_count",
            "pk",
        ),

    }

    if sort not in sorting_options:

        sort = "newest"

    services = services.order_by(
        *sorting_options[sort],
    )

    # Pagination

    paginator = Paginator(
        services,
        15,
    )

    page_obj = paginator.get_page(
        request.GET.get("page"),
    )

    # Visibility Reasons

    for service in page_obj:

        service.visibility_reasons = (
            get_service_visibility_reasons(service)
        )

        if (
            not service.is_publicly_visible
            and not service.visibility_reasons
        ):

            service.visibility_reasons = [
                "الخدمة لا تستوفي شروط الظهور الحالية."
            ]

    # Preserve Filters

    query_params = request.GET.copy()

    query_params.pop("page", None)

    context = {

        "statistics": statistics,

        "page_obj": page_obj,

        "total_results": paginator.count,

        "categories": categories,

        "providers": providers,

        "cities": cities,

        "status_choices": Service.Status.choices,

        "pricing_unit_choices": (
            Service.PricingUnit.choices
        ),

        "search": search,

        "selected_category": selected_category,

        "selected_provider": selected_provider,

        "selected_city": city,

        "selected_status": status,

        "selected_pricing_unit": pricing_unit,

        "selected_visibility": visibility,

        "selected_sort": sort,

        "query_params": query_params.urlencode(),

        "breadcrumb": "إدارة الخدمات",

    }

    return render(
        request,
        "dashboard/services/list.html",
        context,
    )


# ==========================================
# SERVICE DETAILS
# ==========================================

@admin_required
@require_safe
def service_detail(request, pk):

    service = get_object_or_404(

        get_services_queryset(),

        pk=pk,

    )

    provider = service.provider

    category = service.category

    # Visibility Reasons

    visibility_reasons = (
        get_service_visibility_reasons(service)
    )

    if (
        not service.is_publicly_visible
        and not visibility_reasons
    ):

        visibility_reasons = [
            "الخدمة لا تستوفي شروط الظهور الحالية."
        ]

    # Visibility Conditions

    visibility_conditions = [

        {
            "label": "الخدمة منشورة",
            "icon": "bi-box-seam",
            "passed": (
                service.status
                == Service.Status.PUBLISHED
            ),
        },

        {
            "label": "مزود الخدمة نشط",
            "icon": "bi-person-check",
            "passed": (
                provider.status
                == ProviderProfile.Status.ACTIVE
            ),
        },

        {
            "label": "مزود الخدمة معتمد",
            "icon": "bi-patch-check",
            "passed": (
                provider.verification_status
                == ProviderProfile.Verification.APPROVED
            ),
        },

        {
            "label": "التصنيف مفعل",
            "icon": "bi-tags",
            "passed": category.is_active,
        },

    ]

    # Dynamic Fields Report

    details_report = (
        get_service_details_report(service)
    )

    # Features Report

    features_report = (
        get_service_features_report(service)
    )

    # Images Report

    image_report = (
        get_service_image_report(service)
    )

    # Availability Statistics

    availability_statistics = (

        service.availability.aggregate(

            total_dates=Count("id"),

            available_dates=Count(

                "id",

                filter=Q(
                    state=ServiceAvailability.State.AVAILABLE,
                ),

            ),

            blocked_dates=Count(

                "id",

                filter=Q(
                    state=ServiceAvailability.State.BLOCKED,
                ),

            ),

        )

    )

    # Format Numeric Values

    formatted_price = f"{service.base_price:,.2f}"

    formatted_latitude = (

        f"{service.latitude:.6f}"

        if service.latitude is not None

        else "—"

    )

    formatted_longitude = (

        f"{service.longitude:.6f}"

        if service.longitude is not None

        else "—"

    )

    # Template Context

    context = {

        "service": service,

        "provider": provider,

        "category": category,

        "images": service.images.all(),

        "visibility_reasons": visibility_reasons,

        "visibility_conditions": visibility_conditions,

        "details_report": details_report,

        "features_report": features_report,

        "image_report": image_report,

        "availability_statistics": (
            availability_statistics
        ),

        "formatted_price": formatted_price,

        "formatted_latitude": formatted_latitude,

        "formatted_longitude": formatted_longitude,

        "breadcrumb": "تفاصيل الخدمة",

    }

    return render(
        request,
        "dashboard/services/detail.html",
        context,
    )
