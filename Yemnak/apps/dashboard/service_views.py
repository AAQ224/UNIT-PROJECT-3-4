
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Q, Exists, OuterRef
from django.shortcuts import render, get_object_or_404
from django.views.decorators.http import require_safe

from apps.accounts.decorators import admin_required
from apps.accounts.models import User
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

from apps.bookings.models import Booking

from .service_moderation import (
    ACTION_SUSPEND,
    ACTION_REACTIVATE,
    make_service_moderation_token,
)

from .service_moderation_forms import (
    ServiceModerationForm,
)


from .service_reports import (
    get_service_pricing_report,
    get_service_capacity_report,
    get_service_location_report,
    get_service_availability_report,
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

        administratively_active_services=Count(
            "id",
            filter=Q(
                moderation_status=Service.ModerationStatus.ACTIVE,
            ),
        ),

        administratively_suspended_services=Count(
            "id",
            filter=Q(
                moderation_status=Service.ModerationStatus.SUSPENDED,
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
# SERVICE VISIBILITY CONDITIONS
# ==========================================

def get_service_visibility_conditions(service):

    provider = service.provider
    category = service.category
    user = provider.user

    if service.status == Service.Status.DRAFT:
        publication_reason = "الخدمة لا تزال مسودة."

    elif service.status == Service.Status.ARCHIVED:
        publication_reason = "الخدمة مؤرشفة."

    else:
        publication_reason = "حالة نشر الخدمة غير معروفة."

    return [

        {
            "key": "service_published",
            "label": "الخدمة منشورة",
            "icon": "bi-box-seam",
            "passed": (
                service.status
                == Service.Status.PUBLISHED
            ),
            "failure_reason": publication_reason,
        },

        {
            "key": "service_moderation_active",
            "label": "الخدمة غير موقوفة إدارياً",
            "icon": "bi-shield-check",
            "passed": service.is_administratively_active,
            "failure_reason": "الخدمة موقوفة إدارياً.",
        },

        {
            "key": "provider_active",
            "label": "مزود الخدمة نشط",
            "icon": "bi-person-check",
            "passed": (
                provider.status
                == ProviderProfile.Status.ACTIVE
            ),
            "failure_reason": "مزود الخدمة غير نشط.",
        },

        {
            "key": "provider_approved",
            "label": "مزود الخدمة معتمد",
            "icon": "bi-patch-check",
            "passed": (
                provider.verification_status
                == ProviderProfile.Verification.APPROVED
            ),
            "failure_reason": "مزود الخدمة غير معتمد.",
        },

        {
            "key": "category_active",
            "label": "التصنيف مفعل",
            "icon": "bi-tags",
            "passed": category.is_active,
            "failure_reason": "تصنيف الخدمة غير مفعل.",
        },

        {
            "key": "provider_account_active",
            "label": "حساب المزود نشط",
            "icon": "bi-person-circle",
            "passed": user.is_active,
            "failure_reason": "حساب مزود الخدمة غير نشط.",
        },

        {
            "key": "provider_account_role",
            "label": "الحساب من نوع مزود خدمة",
            "icon": "bi-person-badge",
            "passed": user.role == User.Role.PROVIDER,
            "failure_reason": (
                "نوع حساب المستخدم ليس مزود خدمة."
            ),
        },

        {
            "key": "provider_not_staff",
            "label": "الحساب ليس حساب موظف إدارة",
            "icon": "bi-person-lock",
            "passed": not user.is_staff,
            "failure_reason": (
                "حساب المزود يمتلك صلاحية موظف إدارة."
            ),
        },

        {
            "key": "provider_not_superuser",
            "label": "الحساب ليس مدير النظام",
            "icon": "bi-shield-lock",
            "passed": not user.is_superuser,
            "failure_reason": (
                "حساب المزود يمتلك صلاحية مدير النظام."
            ),
        },

    ]


def get_service_visibility_reasons(service):

    return [
        condition["failure_reason"]
        for condition in get_service_visibility_conditions(
            service
        )
        if not condition["passed"]
    ]


def get_service_visibility_report(
    service,
    *,
    conditions=None,
):

    if conditions is None:
        conditions = get_service_visibility_conditions(
            service
        )

    reasons = [
        condition["failure_reason"]
        for condition in conditions
        if not condition["passed"]
    ]

    total_conditions = len(conditions)

    passed_conditions = sum(
        1
        for condition in conditions
        if condition["passed"]
    )

    failed_conditions = (
        total_conditions - passed_conditions
    )

    is_publicly_visible = getattr(
        service,
        "is_publicly_visible",
        None,
    )

    if is_publicly_visible is None:

        is_publicly_visible = (
            Service.objects.public()
            .filter(pk=service.pk)
            .exists()
        )

    conditions_met = failed_conditions == 0

    is_consistent = (
        bool(is_publicly_visible) == conditions_met
    )

    if not is_publicly_visible and not reasons:

        reasons.append(
            "الخدمة لا تستوفي شروط الظهور الحالية."
        )

    completion_percentage = (
        round(
            passed_conditions
            / total_conditions
            * 100
        )
        if total_conditions
        else 0
    )

    return {
        "conditions": conditions,
        "reasons": reasons,
        "total_conditions": total_conditions,
        "passed_conditions": passed_conditions,
        "failed_conditions": failed_conditions,
        "completion_percentage": completion_percentage,
        "conditions_met": conditions_met,
        "is_publicly_visible": is_publicly_visible,
        "is_consistent": is_consistent,
    }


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
            "moderated_by",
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

    moderation_status = request.GET.get(
        "moderation_status",
        "",
    ).strip()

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

    # Administrative Moderation Filter

    if moderation_status in Service.ModerationStatus.values:

        services = services.filter(
            moderation_status=moderation_status,
        )

    else:

        moderation_status = ""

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

    if moderation_status:

        query_params["moderation_status"] = moderation_status

    else:

        query_params.pop("moderation_status", None)

    context = {

        "statistics": statistics,
        "page_obj": page_obj,
        "total_results": paginator.count,
        "categories": categories,
        "providers": providers,
        "cities": cities,
        "status_choices": Service.Status.choices,

        "moderation_status_choices": (
            Service.ModerationStatus.choices
        ),

        "pricing_unit_choices": (
            Service.PricingUnit.choices
        ),

        "search": search,
        "selected_category": selected_category,
        "selected_provider": selected_provider,
        "selected_city": city,
        "selected_status": status,

        "selected_moderation_status": (
            moderation_status
        ),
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
# SERVICE MODERATION REPORT
# ==========================================

def get_service_moderation_report(
    *,
    actor,
    service,
):

    is_suspended = (
        service.is_administratively_suspended
    )

    if is_suspended:

        action = ACTION_REACTIVATE

        action_label = "رفع الإيقاف الإداري"

        action_url_name = (
            "dashboard:service_reactivate"
        )

    else:

        action = ACTION_SUSPEND

        action_label = "إيقاف الخدمة إدارياً"

        action_url_name = (
            "dashboard:service_suspend"
        )

    decision_token = (
        make_service_moderation_token(
            actor=actor,
            service=service,
            action=action,
        )
    )

    booking_statistics = (
        service.bookings.aggregate(

            total_bookings=Count("id"),

            pending_bookings=Count(
                "id",
                filter=Q(
                    status=Booking.Status.PENDING,
                ),
            ),

            confirmed_bookings=Count(
                "id",
                filter=Q(
                    status=Booking.Status.CONFIRMED,
                ),
            ),

            completed_bookings=Count(
                "id",
                filter=Q(
                    status=Booking.Status.COMPLETED,
                ),
            ),

            rejected_bookings=Count(
                "id",
                filter=Q(
                    status=Booking.Status.REJECTED,
                ),
            ),

            cancelled_bookings=Count(
                "id",
                filter=Q(
                    status=Booking.Status.CANCELLED,
                ),
            ),

        )
    )

    form = ServiceModerationForm(
        initial={
            "decision_token": decision_token,
        },
    )

    return {

        "status": service.moderation_status,

        "status_label": (
            service.get_moderation_status_display()
        ),

        "is_suspended": is_suspended,

        "is_active": (
            service.is_administratively_active
        ),

        "has_previous_decision": (
            service.moderated_at is not None
        ),

        "reason": service.moderation_reason,

        "moderated_at": service.moderated_at,

        "moderated_by": service.moderated_by,

        "action": action,

        "action_label": action_label,

        "action_url_name": action_url_name,

        "decision_token": decision_token,

        "booking_statistics": booking_statistics,

        "has_open_bookings": (
            booking_statistics["pending_bookings"]
            + booking_statistics["confirmed_bookings"]
            > 0
        ),

        "form": form,

    }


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

    # ======================================
    # VISIBILITY REPORT
    # ======================================

    visibility_conditions = (
        get_service_visibility_conditions(service)
    )

    visibility_report = (
        get_service_visibility_report(
            service,
            conditions=visibility_conditions,
        )
    )

    visibility_reasons = (
        visibility_report["reasons"]
    )

    # ======================================
    # EXISTING SERVICE REPORTS
    # ======================================

    details_report = (
        get_service_details_report(service)
    )

    features_report = (
        get_service_features_report(service)
    )

    image_report = (
        get_service_image_report(service)
    )

    # ======================================
    # PRICING REPORT
    # ======================================

    pricing_report = (
        get_service_pricing_report(service)
    )

    # ======================================
    # CAPACITY REPORT
    # ======================================

    capacity_report = (
        get_service_capacity_report(service)
    )

    # ======================================
    # LOCATION REPORT
    # ======================================

    location_report = (
        get_service_location_report(service)
    )

    # ======================================
    # AVAILABILITY CALENDAR
    # ======================================

    calendar_year = request.GET.get("year")

    calendar_month = request.GET.get("month")

    availability_report = (
        get_service_availability_report(
            service,
            year=calendar_year,
            month=calendar_month,
        )
    )

    # ======================================
    # LEGACY AVAILABILITY STATISTICS
    # ======================================

    # Preserve the original context contract
    # until the detail template is updated.
    #
    # These statistics count manually recorded
    # availability rows, not calendar days.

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

    # ======================================
    # LEGACY FORMATTED VALUES
    # ======================================

    formatted_price = (
        pricing_report["formatted_price"]
    )

    formatted_latitude = (
        location_report["formatted_latitude"]
    )

    formatted_longitude = (
        location_report["formatted_longitude"]
    )

    # ======================================
    # TEMPLATE CONTEXT
    # ======================================

    moderation_report = (
        get_service_moderation_report(
            actor=request.user,
            service=service,
        )
    )

    context = {

        # Administrative moderation

        "moderation_report": moderation_report,

        # Core objects

        "service": service,
        "provider": provider,
        "category": category,
        "images": service.images.all(),

        # Visibility

        "visibility_report": visibility_report,
        "visibility_reasons": visibility_reasons,
        "visibility_conditions": visibility_conditions,

        # Existing reports

        "details_report": details_report,
        "features_report": features_report,
        "image_report": image_report,

        # New reports

        "pricing_report": pricing_report,
        "capacity_report": capacity_report,
        "location_report": location_report,
        "availability_report": availability_report,

        # Backward compatibility

        "availability_statistics": (
            availability_statistics
        ),

        "formatted_price": formatted_price,

        "formatted_latitude": formatted_latitude,

        "formatted_longitude": formatted_longitude,

        # Page metadata

        "breadcrumb": "تفاصيل الخدمة",

    }

    return render(
        request,
        "dashboard/services/detail.html",
        context,
    )
