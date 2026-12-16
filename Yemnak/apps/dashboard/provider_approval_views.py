
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import render
from django.views.decorators.http import require_safe

from apps.accounts.decorators import admin_required
from apps.providers.models import ProviderProfile

from apps.providers.verification import (
    DRAFT,
    SUBMITTED,
    APPROVED,
    REJECTED,
    get_verification_state,
)


# ==========================================
# CONSTANTS
# ==========================================

Verification = ProviderProfile.Verification

Status = ProviderProfile.Status


VERIFICATION_STATE_LABELS = {

    DRAFT: "لم يقدم للاعتماد",

    SUBMITTED: "قيد المراجعة",

    APPROVED: "معتمد",

    REJECTED: "مرفوض",

}


# ==========================================
# VERIFICATION STATE FILTERS
# ==========================================

VERIFICATION_STATE_FILTERS = {

    DRAFT: Q(
        verification_status=Verification.PENDING,
        verification_submitted_at__isnull=True,
    ),

    SUBMITTED: Q(
        verification_status=Verification.PENDING,
        verification_submitted_at__isnull=False,
    ),

    APPROVED: Q(
        verification_status=Verification.APPROVED,
    ),

    REJECTED: Q(
        verification_status=Verification.REJECTED,
    ),

}


# ==========================================
# APPROVAL STATISTICS
# ==========================================

def get_approval_statistics():

    return ProviderProfile.objects.aggregate(

        total_providers=Count("pk"),

        draft_providers=Count(
            "pk",
            filter=VERIFICATION_STATE_FILTERS[DRAFT],
        ),

        submitted_providers=Count(
            "pk",
            filter=VERIFICATION_STATE_FILTERS[SUBMITTED],
        ),

        approved_providers=Count(
            "pk",
            filter=VERIFICATION_STATE_FILTERS[APPROVED],
        ),

        rejected_providers=Count(
            "pk",
            filter=VERIFICATION_STATE_FILTERS[REJECTED],
        ),

        active_providers=Count(
            "pk",
            filter=Q(
                status=Status.ACTIVE,
            ),
        ),

        suspended_providers=Count(
            "pk",
            filter=Q(
                status=Status.SUSPENDED,
            ),
        ),

        submitted_suspended_providers=Count(
            "pk",
            filter=(
                VERIFICATION_STATE_FILTERS[SUBMITTED]
                & Q(status=Status.SUSPENDED)
            ),
        ),

        submitted_ineligible_accounts=Count(
            "pk",
            filter=(
                VERIFICATION_STATE_FILTERS[SUBMITTED]
                & (
                    Q(user__is_active=False)
                    | Q(user__is_staff=True)
                    | Q(user__is_superuser=True)
                    | ~Q(user__role="provider")
                )
            ),
        ),

    )


# ==========================================
# BASE QUERYSET
# ==========================================

def get_approval_queryset():

    return ProviderProfile.objects.select_related(

        "user",

        "verification_updated_by",

        "status_updated_by",

    ).annotate(

        services_count=Count(
            "services",
            distinct=True,
        ),

    )


# ==========================================
# PROVIDER APPROVALS LIST
# ==========================================

@admin_required
@require_safe
def provider_approvals(request):

    # ======================================
    # GENERAL STATISTICS
    # ======================================

    statistics = get_approval_statistics()

    providers = get_approval_queryset()

    # ======================================
    # REQUEST PARAMETERS
    # ======================================

    search = request.GET.get(
        "q",
        "",
    ).strip()[:150]

    selected_state = request.GET.get(
        "state",
        SUBMITTED,
    ).strip()

    selected_status = request.GET.get(
        "status",
        "",
    ).strip()

    selected_city = request.GET.get(
        "city",
        "",
    ).strip()[:60]

    selected_account = request.GET.get(
        "account",
        "",
    ).strip()

    selected_sort = request.GET.get(
        "sort",
        "oldest_submission",
    ).strip()

    # ======================================
    # SEARCH
    # ======================================

    if search:

        search_filter = (

            Q(business_name__icontains=search)

            | Q(user__username__icontains=search)

            | Q(user__first_name__icontains=search)

            | Q(user__last_name__icontains=search)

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

    # ======================================
    # VERIFICATION STATE FILTER
    # ======================================

    allowed_states = {

        "all",

        DRAFT,

        SUBMITTED,

        APPROVED,

        REJECTED,

    }

    if selected_state not in allowed_states:

        selected_state = SUBMITTED

    if selected_state != "all":

        providers = providers.filter(

            VERIFICATION_STATE_FILTERS[
                selected_state
            ],

        )

    # ======================================
    # ACTIVITY STATUS FILTER
    # ======================================

    if selected_status in Status.values:

        providers = providers.filter(
            status=selected_status,
        )

    else:

        selected_status = ""

    # ======================================
    # CITY FILTER
    # ======================================

    if selected_city:

        providers = providers.filter(
            city__iexact=selected_city,
        )

    # ======================================
    # ACCOUNT ELIGIBILITY FILTER
    # ======================================

    eligible_account_filter = Q(

        user__is_active=True,

        user__is_staff=False,

        user__is_superuser=False,

        user__role="provider",

    )

    if selected_account == "eligible":

        providers = providers.filter(
            eligible_account_filter,
        )

    elif selected_account == "ineligible":

        providers = providers.exclude(
            eligible_account_filter,
        )

    else:

        selected_account = ""

    # ======================================
    # SORTING
    # ======================================

    from django.db.models import F

    sorting_options = {

        "oldest_submission": (

            F(
                "verification_submitted_at"
            ).asc(nulls_last=True),

            "pk",

        ),

        "newest_submission": (

            F(
                "verification_submitted_at"
            ).desc(nulls_last=True),

            "-pk",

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

            "business_name",

            "pk",

        ),

        "recent_decision": (

            F(
                "verification_updated_at"
            ).desc(nulls_last=True),

            "-pk",

        ),

    }

    if selected_sort not in sorting_options:

        selected_sort = "oldest_submission"

    providers = providers.order_by(
        *sorting_options[selected_sort],
    )

    # ======================================
    # AVAILABLE CITIES
    # ======================================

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

    # ======================================
    # PAGINATION
    # ======================================

    paginator = Paginator(
        providers,
        15,
    )

    page_obj = paginator.get_page(
        request.GET.get("page"),
    )

    # ======================================
    # PREPARE DISPLAY DATA
    # ======================================

    for provider in page_obj:

        provider.approval_state = (
            get_verification_state(
                provider,
            )
        )

        provider.approval_state_label = (
            VERIFICATION_STATE_LABELS.get(
                provider.approval_state,
                "غير معروف",
            )
        )

        provider.account_is_eligible = (
            provider.user.is_provider
        )

        provider.can_review_request = (
            provider.approval_state == SUBMITTED
        )

        provider.can_approve_request = (

            provider.can_review_request

            and provider.account_is_eligible

        )

        provider.can_reject_request = (
            provider.can_review_request
        )

        provider.can_suspend = (
            provider.status == Status.ACTIVE
        )

        provider.can_reactivate = (
            provider.status == Status.SUSPENDED
        )

        provider.can_request_reverification = (
            provider.approval_state == APPROVED
        )

    # ======================================
    # PRESERVE FILTERS
    # ======================================

    query_params = request.GET.copy()

    query_params.pop(
        "page",
        None,
    )

    # ======================================
    # TEMPLATE CONTEXT
    # ======================================

    context = {

        "statistics": statistics,

        "page_obj": page_obj,

        "total_results": paginator.count,

        "cities": cities,

        "search": search,

        "selected_state": selected_state,

        "selected_status": selected_status,

        "selected_city": selected_city,

        "selected_account": selected_account,

        "selected_sort": selected_sort,

        "state_choices": [
            (state, label)
            for state, label
            in VERIFICATION_STATE_LABELS.items()
        ],

        "status_choices": Status.choices,

        "query_params": query_params.urlencode(),

        "breadcrumb": "طلبات الاعتماد",

    }

    return render(

        request,

        "dashboard/approvals/list.html",

        context,

    )
