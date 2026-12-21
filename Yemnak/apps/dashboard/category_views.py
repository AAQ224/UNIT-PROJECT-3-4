
import json

from django.contrib import messages
from django.contrib.admin.models import (
    LogEntry,
    ADDITION,
    CHANGE,
)

from django.contrib.contenttypes.models import ContentType
from django.core import signing
from django.core.paginator import Paginator

from django.db import (
    IntegrityError,
    OperationalError,
    transaction,
)

from django.db.models import Count, Q

from django.shortcuts import (
    render,
    get_object_or_404,
    redirect,
)

from django.views.decorators.http import (
    require_safe,
    require_http_methods,
    require_POST,
)

from django.utils import timezone

from apps.accounts.decorators import admin_required
from apps.services.models import Category, Service

from .forms import CategoryForm, CategorySchemaForm


# ==========================================
# CATEGORY CONSTANTS
# ==========================================

CATEGORY_SCHEMA_SALT = "dashboard.category.schema"

CATEGORY_BASIC_FIELDS = (
    "name",
    "slug",
    "description",
    "icon",
    "order",
    "is_active",
)

CATEGORY_EDITABLE_FIELDS = (
    "name",
    "description",
    "icon",
    "order",
)


# ==========================================
# CATEGORY AUDIT LOG
# ==========================================

def log_category_action(
    *,
    actor,
    category,
    action,
    action_flag=CHANGE,
    details=None,
):

    payload = {
        "action": action,
        "details": details or {},
    }

    return LogEntry.objects.create(

        user_id=actor.pk,

        content_type_id=ContentType.objects.get_for_model(
            Category
        ).pk,

        object_id=str(category.pk),

        object_repr=str(category)[:200],

        action_flag=action_flag,

        change_message=json.dumps(
            payload,
            ensure_ascii=False,
        ),

    )


def get_category_snapshot(category):

    return {
        field: getattr(category, field)
        for field in CATEGORY_BASIC_FIELDS
    }


# ==========================================
# CATEGORY STATISTICS
# ==========================================

def get_category_statistics():

    statistics = Category.objects.aggregate(

        total_categories=Count(
            "id",
            distinct=True,
        ),

        active_categories=Count(
            "id",
            filter=Q(is_active=True),
            distinct=True,
        ),

        inactive_categories=Count(
            "id",
            filter=Q(is_active=False),
            distinct=True,
        ),

        used_categories=Count(
            "id",
            filter=Q(services__isnull=False),
            distinct=True,
        ),

        unused_categories=Count(
            "id",
            filter=Q(services__isnull=True),
            distinct=True,
        ),

    )

    service_statistics = Service.objects.aggregate(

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

        total_providers=Count(
            "provider_id",
            distinct=True,
        ),

    )

    statistics.update(service_statistics)

    return statistics


# ==========================================
# CATEGORY SERVICE STATISTICS
# ==========================================

def get_category_service_statistics(category):

    return category.services.aggregate(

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

        total_providers=Count(
            "provider_id",
            distinct=True,
        ),

    )


# ==========================================
# CATEGORIES LIST
# ==========================================

@admin_required
@require_safe
def categories_list(request):

    statistics = get_category_statistics()

    categories = Category.objects.annotate(

        services_count=Count(
            "services",
            distinct=True,
        ),

        published_services_count=Count(
            "services",
            filter=Q(
                services__status=Service.Status.PUBLISHED,
            ),
            distinct=True,
        ),

        providers_count=Count(
            "services__provider",
            distinct=True,
        ),

    )


    # Request parameters.

    search = request.GET.get(
        "q",
        "",
    ).strip()[:150]

    status = request.GET.get(
        "status",
        "",
    )

    usage = request.GET.get(
        "usage",
        "",
    )

    sort = request.GET.get(
        "sort",
        "display_order",
    )


    # Search.

    if search:

        search_filter = (
            Q(name__icontains=search)
            | Q(slug__icontains=search)
            | Q(description__icontains=search)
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

        categories = categories.filter(
            search_filter,
        )


    # Status filter.

    if status == "active":

        categories = categories.filter(
            is_active=True,
        )

    elif status == "inactive":

        categories = categories.filter(
            is_active=False,
        )

    else:

        status = ""


    # Usage filter.

    if usage == "used":

        categories = categories.filter(
            services_count__gt=0,
        )

    elif usage == "unused":

        categories = categories.filter(
            services_count=0,
        )

    else:

        usage = ""


    # Sorting.

    sorting_options = {

        "display_order": (
            "order",
            "name",
            "pk",
        ),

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

        "services_high": (
            "-services_count",
            "order",
            "pk",
        ),

        "services_low": (
            "services_count",
            "order",
            "pk",
        ),

        "providers_high": (
            "-providers_count",
            "order",
            "pk",
        ),

    }

    if sort not in sorting_options:

        sort = "display_order"

    categories = categories.order_by(
        *sorting_options[sort],
    )


    # Pagination.

    paginator = Paginator(
        categories,
        15,
    )

    page_obj = paginator.get_page(
        request.GET.get("page"),
    )


    # Preserve filters.

    query_params = request.GET.copy()

    query_params.pop("page", None)


    # Template context.

    context = {
        "statistics": statistics,
        "page_obj": page_obj,
        "total_results": paginator.count,
        "search": search,
        "selected_status": status,
        "selected_usage": usage,
        "selected_sort": sort,
        "query_params": query_params.urlencode(),
        "breadcrumb": "التصنيفات",
    }

    return render(
        request,
        "dashboard/categories/list.html",
        context,
    )


# ==========================================
# CATEGORY DETAIL
# ==========================================

@admin_required
@require_safe
def category_detail(request, pk):

    category = get_object_or_404(
        Category,
        pk=pk,
    )

    service_statistics = (
        get_category_service_statistics(category)
    )


    # Schema statistics.

    fields_schema = category.fields_schema

    required_fields_count = sum(
        1
        for field in fields_schema
        if field.get("required", False)
    )

    schema_statistics = {

        "total_fields": len(fields_schema),

        "required_fields": required_fields_count,

        "optional_fields": (
            len(fields_schema)
            - required_fields_count
        ),

    }


    # Category services.

    services = (
        category.services.select_related(
            "provider",
            "provider__user",
            "category",
        ).prefetch_related(
            "images",
        ).order_by(
            "-created_at",
            "-pk",
        )
    )


    # Service search.

    search = request.GET.get(
        "q",
        "",
    ).strip()[:150]

    if search:

        services = services.filter(
            Q(name__icontains=search)
            | Q(provider__business_name__icontains=search)
            | Q(provider__user__username__icontains=search)
        )


    # Service status filter.

    service_status = request.GET.get(
        "service_status",
        "",
    )

    if service_status in Service.Status.values:

        services = services.filter(
            status=service_status,
        )

    else:

        service_status = ""


    # Pagination.

    paginator = Paginator(
        services,
        10,
    )

    page_obj = paginator.get_page(
        request.GET.get("page"),
    )


    # Preserve filters.

    query_params = request.GET.copy()

    query_params.pop("page", None)


    # Template context.

    context = {
        "category": category,
        "service_statistics": service_statistics,
        "schema_statistics": schema_statistics,
        "fields_schema": fields_schema,
        "schema_page": Paginator(fields_schema, 10).get_page(request.GET.get("schema_page")),
        "page_obj": page_obj,
        "total_results": paginator.count,
        "search": search,
        "service_status_choices": Service.Status.choices,
        "selected_service_status": service_status,
        "query_params": query_params.urlencode(),
        "breadcrumb": "تفاصيل التصنيف",
    }

    return render(
        request,
        "dashboard/categories/detail.html",
        context,
    )


# ==========================================
# CREATE CATEGORY
# ==========================================

@admin_required
@require_http_methods(["GET", "POST"])
def category_create(request):

    if request.method == "POST":

        form = CategoryForm(request.POST)

        if form.is_valid():

            try:

                with transaction.atomic():

                    category = form.save()

                    log_category_action(

                        actor=request.user,

                        category=category,

                        action="category_created",

                        action_flag=ADDITION,

                        details={
                            "category": get_category_snapshot(
                                category
                            ),
                        },

                    )

            except IntegrityError:

                form.add_error(
                    None,
                    "تعذر إنشاء التصنيف بسبب تعارض البيانات."
                )

            except OperationalError:

                form.add_error(
                    None,
                    "تعذر إنشاء التصنيف حاليًا. حاول مرة أخرى."
                )

            else:

                messages.success(
                    request,
                    f"تم إنشاء تصنيف «{category.name}» بنجاح."
                )

                return redirect(
                    "dashboard:category_detail",
                    pk=category.pk,
                )

    else:

        form = CategoryForm()

    context = {
        "form": form,
        "category": None,
        "is_edit": False,
        "page_title": "إضافة تصنيف جديد",
        "submit_label": "إنشاء التصنيف",
        "breadcrumb": "إضافة تصنيف",
    }

    return render(
        request,
        "dashboard/categories/form.html",
        context,
    )


# ==========================================
# EDIT CATEGORY
# ==========================================

@admin_required
@require_http_methods(["GET", "POST"])
def category_edit(request, pk):

    category = get_object_or_404(
        Category,
        pk=pk,
    )

    if request.method == "POST":

        form = CategoryForm(
            request.POST,
            instance=category,
        )

        saved = False

        changed = False

        try:

            with transaction.atomic():

                category = get_object_or_404(
                    Category.objects.select_for_update(),
                    pk=pk,
                )


                # Capture original values.

                old_snapshot = get_category_snapshot(
                    category
                )


                # Bind form to latest database instance.

                form = CategoryForm(
                    request.POST,
                    instance=category,
                )

                if form.is_valid():

                    category = form.save(
                        commit=False,
                    )

                    new_snapshot = get_category_snapshot(
                        category
                    )


                    # Compare editable fields only.

                    changes = {

                        field: {

                            "old": old_snapshot[field],

                            "new": new_snapshot[field],

                        }

                        for field in CATEGORY_EDITABLE_FIELDS

                        if old_snapshot[field]
                        != new_snapshot[field]

                    }


                    # Save and log real changes only.

                    if changes:

                        category.save(
                            update_fields=[
                                *changes.keys(),
                                "updated_at",
                            ]
                        )

                        log_category_action(

                            actor=request.user,

                            category=category,

                            action="category_updated",

                            details={
                                "changes": changes,
                            },

                        )

                        changed = True

                    saved = True

        except IntegrityError:

            category.refresh_from_db()

            form.add_error(
                None,
                "تعذر تحديث التصنيف بسبب تعارض البيانات."
            )

        except OperationalError:

            form.add_error(
                None,
                "تعذر تحديث التصنيف حاليًا. حاول مرة أخرى."
            )

        else:

            if saved:

                if changed:

                    messages.success(
                        request,
                        f"تم تحديث تصنيف «{category.name}» بنجاح."
                    )

                else:

                    messages.info(
                        request,
                        "لم يتم إجراء أي تغييرات على التصنيف."
                    )

                return redirect(
                    "dashboard:category_detail",
                    pk=category.pk,
                )

    else:

        form = CategoryForm(
            instance=category,
        )

    context = {
        "form": form,
        "category": category,
        "is_edit": True,
        "page_title": "تعديل التصنيف",
        "submit_label": "حفظ التعديلات",
        "breadcrumb": "تعديل التصنيف",
    }

    return render(
        request,
        "dashboard/categories/form.html",
        context,
    )


# ==========================================
# CATEGORY SCHEMA VERSION
# ==========================================

def generate_schema_token(category):

    return signing.dumps(

        {
            "category_id": category.pk,
            "fields_schema": category.fields_schema,
        },

        salt=CATEGORY_SCHEMA_SALT,

    )


def validate_schema_token(category, token):

    try:

        data = signing.loads(
            token,
            salt=CATEGORY_SCHEMA_SALT,
            max_age=3600,
        )

    except signing.BadSignature:

        return False

    return data == {
        "category_id": category.pk,
        "fields_schema": category.fields_schema,
    }


# ==========================================
# SCHEMA COMPARISON
# ==========================================

def normalize_schema_for_comparison(schema):

    normalized = []

    for field in schema:

        normalized_field = dict(field)

        normalized_field.setdefault(
            "required",
            False,
        )

        if not normalized_field.get("help"):

            normalized_field.pop(
                "help",
                None,
            )

        normalized.append(
            normalized_field
        )

    return normalized


# ==========================================
# EDIT CATEGORY DYNAMIC FIELDS
# ==========================================

@admin_required
@require_http_methods(["GET", "POST"])
def category_schema_edit(request, pk):

    category = get_object_or_404(
        Category,
        pk=pk,
    )

    schema_token = generate_schema_token(
        category
    )

    if request.method == "POST":

        form = CategorySchemaForm(
            request.POST,
            category=category,
        )

        schema_token = request.POST.get(
            "schema_token",
            "",
        )

        saved = False

        changed = False

        try:

            with transaction.atomic():

                category = get_object_or_404(
                    Category.objects.select_for_update(),
                    pk=pk,
                )

                form = CategorySchemaForm(
                    request.POST,
                    category=category,
                )


                # Reject expired or stale schema versions.

                if not validate_schema_token(
                    category,
                    schema_token,
                ):

                    form.add_error(
                        None,
                        "تم تغيير مخطط التصنيف أو انتهت صلاحية "
                        "الجلسة. أعد تحميل الصفحة قبل التعديل."
                    )

                elif form.is_valid():

                    old_schema = category.fields_schema

                    new_schema = form.cleaned_data[
                        "fields_schema"
                    ]


                    # Compare equivalent schemas.

                    old_normalized = (
                        normalize_schema_for_comparison(
                            old_schema
                        )
                    )

                    new_normalized = (
                        normalize_schema_for_comparison(
                            new_schema
                        )
                    )


                    # Save actual changes only.

                    if old_normalized != new_normalized:

                        category.fields_schema = new_schema

                        category.save(
                            update_fields=[
                                "fields_schema",
                                "updated_at",
                            ]
                        )

                        log_category_action(

                            actor=request.user,

                            category=category,

                            action="category_schema_updated",

                            details={
                                "old_schema": old_schema,
                                "new_schema": new_schema,
                            },

                        )

                        changed = True

                    saved = True

        except OperationalError:

            form.add_error(
                None,
                "تعذر حفظ التعديلات حاليًا. "
                "حاول مرة أخرى."
            )

        except IntegrityError:

            category.refresh_from_db()

            form.add_error(
                None,
                "تعذر حفظ الحقول الديناميكية "
                "بسبب تعارض البيانات."
            )

        else:

            if saved:

                if changed:

                    messages.success(
                        request,
                        "تم تحديث الحقول الديناميكية بنجاح."
                    )

                else:

                    messages.info(
                        request,
                        "لم يتم إجراء أي تغييرات على الحقول."
                    )

                return redirect(
                    "dashboard:category_detail",
                    pk=category.pk,
                )

    else:

        form = CategorySchemaForm(
            category=category,
        )

    context = {
        "form": form,
        "category": category,
        "schema_token": schema_token,
        "service_statistics": (
            get_category_service_statistics(category)
        ),
        "max_fields": CategorySchemaForm.MAX_FIELDS,
        "breadcrumb": "إدارة الحقول الديناميكية",
    }

    return render(
        request,
        "dashboard/categories/schema_form.html",
        context,
    )


# ==========================================
# CATEGORY STATUS MANAGEMENT
# ==========================================

@admin_required
@require_POST
def category_status_update(request, pk):

    category = get_object_or_404(
        Category,
        pk=pk,
    )

    action = request.POST.get(
        "action",
        "",
    )

    if action not in {
        "activate",
        "deactivate",
    }:

        messages.error(
            request,
            "الإجراء المطلوب غير صالح."
        )

        return redirect(
            "dashboard:category_detail",
            pk=pk,
        )

    new_status = action == "activate"

    changed = False

    try:

        with transaction.atomic():

            category = get_object_or_404(
                Category.objects.select_for_update(),
                pk=pk,
            )

            old_status = category.is_active

            if old_status != new_status:

                updated = Category.objects.filter(

                    pk=category.pk,

                    is_active=old_status,

                ).update(

                    is_active=new_status,

                    updated_at=timezone.now(),

                )

                if updated:

                    category.refresh_from_db()

                    log_category_action(

                        actor=request.user,

                        category=category,

                        action=(
                            "category_activated"
                            if new_status
                            else "category_deactivated"
                        ),

                        details={

                            "old_status": old_status,

                            "new_status": new_status,

                            "related_services": (
                                category.services.count()
                            ),

                        },

                    )

                    changed = True

    except (IntegrityError, OperationalError):

        messages.error(
            request,
            "تعذر تحديث حالة التصنيف. حاول مرة أخرى."
        )

    else:

        if not changed:

            messages.info(
                request,
                "التصنيف موجود بالفعل في الحالة المطلوبة."
            )

        elif new_status:

            messages.success(
                request,
                f"تم تفعيل تصنيف «{category.name}» بنجاح."
            )

        else:

            messages.success(
                request,
                f"تم تعطيل تصنيف «{category.name}» بنجاح، "
                "مع الاحتفاظ بجميع الخدمات المرتبطة به."
            )

    return redirect(
        "dashboard:category_detail",
        pk=pk,
    )
