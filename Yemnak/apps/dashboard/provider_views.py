
from django.core.paginator import Paginator
from django.db.models import Count, Q, Value, CharField, Prefetch, Exists, OuterRef
from django.db.models.functions import Concat
from django.shortcuts import render, get_object_or_404
from django.views.decorators.http import require_safe
from apps.accounts.decorators import admin_required
from apps.providers.models import ProviderProfile
from apps.services.models import Category, Service
from apps.bookings.models import Booking
from .activity import activity_context


# ==========================================
# PROVIDER STATISTICS
# ==========================================

def get_provider_statistics():

    return ProviderProfile.objects.aggregate(

        total_providers=Count("id"),

        approved_providers=Count(
            "id",
            filter=Q(
                verification_status=ProviderProfile.Verification.APPROVED,
            ),
        ),

        pending_providers=Count(
            "id",
            filter=Q(
                verification_status=ProviderProfile.Verification.PENDING,
            ),
        ),

        rejected_providers=Count(
            "id",
            filter=Q(
                verification_status=ProviderProfile.Verification.REJECTED,
            ),
        ),

        active_providers=Count(
            "id",
            filter=Q(
                status=ProviderProfile.Status.ACTIVE,
            ),
        ),

        suspended_providers=Count(
            "id",
            filter=Q(
                status=ProviderProfile.Status.SUSPENDED,
            ),
        ),

        active_accounts=Count(
            "id",
            filter=Q(
                user__is_active=True,
            ),
        ),

        inactive_accounts=Count(
            "id",
            filter=Q(
                user__is_active=False,
            ),
        ),
    )


# ==========================================
# PROVIDER SERVICE STATISTICS
# ==========================================

def get_provider_service_statistics(provider):

    return provider.services.aggregate(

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
    )


# ==========================================
# PROVIDER CATEGORY STATISTICS
# ==========================================

def get_provider_category_statistics(provider):

    return (
        Category.objects.filter(
            services__provider=provider,
        ).annotate(

            total_services=Count(
                "services",
                filter=Q(
                    services__provider=provider,
                ),
                distinct=True,
            ),

            published_services=Count(
                "services",
                filter=Q(
                    services__provider=provider,
                    services__status=Service.Status.PUBLISHED,
                ),
                distinct=True,
            ),

            draft_services=Count(
                "services",
                filter=Q(
                    services__provider=provider,
                    services__status=Service.Status.DRAFT,
                ),
                distinct=True,
            ),

            archived_services=Count(
                "services",
                filter=Q(
                    services__provider=provider,
                    services__status=Service.Status.ARCHIVED,
                ),
                distinct=True,
            ),

        ).order_by(
            "order",
            "name",
            "pk",
        )
    )


# ==========================================
# PROVIDERS LIST
# ==========================================

@admin_required
@require_safe
def providers_list(request):

    # General Statistics

    statistics = get_provider_statistics()

    # Providers QuerySet

    providers = (
        ProviderProfile.objects.select_related(
            "user",
        ).annotate(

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

            full_name=Concat(
                "user__first_name",
                Value(" "),
                "user__last_name",
                output_field=CharField(),
            ),

        ).prefetch_related(

            Prefetch(
                "services",
                queryset=(
                    Service.objects.select_related(
                        "category",
                    ).only(
                        "id",
                        "provider_id",
                        "category_id",
                        "category__id",
                        "category__name",
                        "category__slug",
                        "category__icon",
                        "category__is_active",
                        "category__order",
                    ).order_by(
                        "category__order",
                        "category__name",
                        "category_id",
                        "pk",
                    )
                ),
                to_attr="category_services",
            )

        )
    )

    # Available Categories

    categories = Category.objects.order_by(
        "order",
        "name",
        "pk",
    )

    # Available Cities

    cities = (
        ProviderProfile.objects.exclude(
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

    city = request.GET.get(
        "city",
        "",
    ).strip()

    selected_category = request.GET.get(
        "category",
        "",
    ).strip()

    verification = request.GET.get(
        "verification",
        "",
    )

    status = request.GET.get(
        "status",
        "",
    )

    account_status = request.GET.get(
        "account_status",
        "",
    )

    sort = request.GET.get(
        "sort",
        "newest",
    )

    # Search

    if search:

        search_filter = (

            Q(business_name__icontains=search)

            | Q(user__username__icontains=search)

            | Q(user__first_name__icontains=search)

            | Q(user__last_name__icontains=search)

            | Q(full_name__icontains=search)

            | Q(user__email__icontains=search)

            | Q(public_email__icontains=search)

            | Q(phone__icontains=search)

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

        providers = providers.filter(
            search_filter,
        )

    # City Filter

    if city:

        providers = providers.filter(
            city__iexact=city,
        )

    # Category Filter
    # Exists prevents changing total service counts.

    if selected_category:

        matching_services = Service.objects.filter(
            provider_id=OuterRef("pk"),
            category__slug=selected_category,
        )

        providers = providers.filter(
            Exists(matching_services),
        )

    # Verification Filter

    if verification in ProviderProfile.Verification.values:

        providers = providers.filter(
            verification_status=verification,
        )

    # Provider Activity Filter

    if status in ProviderProfile.Status.values:

        providers = providers.filter(
            status=status,
        )

    # User Account Status Filter

    if account_status == "active":

        providers = providers.filter(
            user__is_active=True,
        )

    elif account_status == "inactive":

        providers = providers.filter(
            user__is_active=False,
        )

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
            "business_name",
            "pk",
        ),

        "services_high": (
            "-services_count",
            "-pk",
        ),

        "services_low": (
            "services_count",
            "pk",
        ),
    }

    if sort not in sorting_options:

        sort = "newest"

    providers = providers.order_by(
        *sorting_options[sort],
    )

    # Pagination

    paginator = Paginator(
        providers,
        15,
    )

    page_obj = paginator.get_page(
        request.GET.get("page"),
    )

    # Extract Unique Categories
    # Includes published, draft and archived services.

    for provider in page_obj:

        unique_categories = {}

        for service in provider.category_services:

            unique_categories[service.category_id] = (
                service.category
            )

        provider.service_categories = list(
            unique_categories.values(),
        )

    # Preserve Filters During Pagination

    query_params = request.GET.copy()

    query_params.pop("page", None)

    # Template Context

    context = {

        "statistics": statistics,

        "page_obj": page_obj,

        "total_results": paginator.count,

        "cities": cities,

        "categories": categories,

        "verification_choices": (
            ProviderProfile.Verification.choices
        ),

        "status_choices": (
            ProviderProfile.Status.choices
        ),

        "search": search,

        "selected_city": city,

        "selected_category": selected_category,

        "selected_verification": verification,

        "selected_status": status,

        "selected_account_status": account_status,

        "selected_sort": sort,

        "query_params": query_params.urlencode(),

        "breadcrumb": "مزودو الخدمات",
    }

    return render(
        request,
        "dashboard/providers/list.html",
        context,
    )


# ==========================================
# PROVIDER DETAILS
# ==========================================

@admin_required
@require_safe
def provider_detail(request, pk):

    # Get Provider

    provider = get_object_or_404(

        ProviderProfile.objects.select_related(
            "user",
        ),

        pk=pk,
    )

    # Provider Services Statistics

    service_statistics = (
        get_provider_service_statistics(
            provider,
        )
    )

    # Provider Category Statistics

    category_statistics = (
        get_provider_category_statistics(
            provider,
        )
    )

    # Provider Services

    services = (
        provider.services.select_related(
            "category",
        ).prefetch_related(
            "images",
        ).order_by(
            "-created_at",
            "-pk",
        )
    )

    # Service Status Filter

    service_status = request.GET.get(
        "service_status",
        "",
    )

    if service_status in Service.Status.values:

        services = services.filter(
            status=service_status,
        )

    # Services Pagination

    paginator = Paginator(
        services,
        10,
    )

    page_obj = paginator.get_page(
        request.GET.get("page"),
    )

    # Preserve Filters During Pagination

    query_params = request.GET.copy()

    query_params.pop("page", None)

    # Template Context

    related_bookings = Booking.objects.filter(service__provider_id=provider.pk)

    context = {
        **activity_context(request, related_bookings),

        "provider": provider,

        "account": provider.user,

        "service_statistics": service_statistics,

        "category_statistics": category_statistics,
        "category_page": Paginator(category_statistics, 10).get_page(request.GET.get("category_page")),

        "page_obj": page_obj,

        "total_results": paginator.count,

        "service_status_choices": (
            Service.Status.choices
        ),

        "selected_service_status": service_status,

        "query_params": query_params.urlencode(),

        "breadcrumb": "تفاصيل مزود الخدمة",
    }

    return render(
        request,
        "dashboard/providers/detail.html",
        context,
    )
