
from django.contrib.admin.models import LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_safe

from apps.accounts.decorators import admin_required
from apps.providers.forms import (
    BusinessProfileForm,
    REQUIRED_FIELDS,
)
from apps.providers.models import ProviderProfile
from apps.providers.verification import (
    APPROVED,
    SUBMITTED,
    DATA_FIELDS,
    get_verification_state,
    _validate_for_submission,
)
from apps.services.models import Service

from .provider_approval_views import (
    VERIFICATION_STATE_LABELS,
    get_approval_queryset,
)
from .provider_services import create_provider_review_token


# ==========================================
# REQUIRED BUSINESS FIELDS
# ==========================================

def get_required_fields_report(provider):

    form = BusinessProfileForm({
        name: getattr(provider, name)
        for name in DATA_FIELDS
    })

    form.is_valid()

    rows = []

    for name in REQUIRED_FIELDS:

        value = getattr(provider, name)

        errors = [
            str(error)
            for error in form.errors.get(name, [])
        ]

        is_filled = (
            value is not None
            and str(value).strip() != ""
        )

        if not is_filled:
            state = "missing"
            state_label = "غير مكتمل"

        elif errors:
            state = "invalid"
            state_label = "غير صالح"

        else:
            state = "valid"
            state_label = "مكتمل"

        rows.append({
            "name": name,
            "label": form.fields[name].label,
            "value": value,
            "is_filled": is_filled,
            "is_valid": is_filled and not errors,
            "state": state,
            "state_label": state_label,
            "errors": errors,
        })

    total = len(rows)

    valid = sum(
        row["is_valid"]
        for row in rows
    )

    missing = sum(
        row["state"] == "missing"
        for row in rows
    )

    invalid = sum(
        row["state"] == "invalid"
        for row in rows
    )

    return {
        "rows": rows,
        "total": total,
        "valid": valid,
        "missing": missing,
        "invalid": invalid,
        "percentage": (
            round(valid * 100 / total)
            if total else 100
        ),
    }


# ==========================================
# FULL SUBMISSION VALIDATION
# ==========================================

def get_submission_validation_report(provider):

    errors = []

    try:

        _validate_for_submission(provider)

    except ValidationError as error:

        errors = list(error.messages)

    return {
        "is_valid": not errors,
        "errors": errors,
    }


# ==========================================
# ACCOUNT ELIGIBILITY
# ==========================================

def get_account_eligibility_report(provider):

    account = provider.user

    conditions = [
        {
            "label": "حساب الدخول نشط",
            "passed": account.is_active,
        },
        {
            "label": "نوع الحساب مزود خدمة",
            "passed": account.role == "provider",
        },
        {
            "label": "الحساب ليس Staff",
            "passed": not account.is_staff,
        },
        {
            "label": "الحساب ليس Superuser",
            "passed": not account.is_superuser,
        },
    ]

    return {
        "is_eligible": account.is_provider,
        "conditions": conditions,
    }


# ==========================================
# LOCATION VALIDATION
# ==========================================

def get_location_report(provider):

    latitude = provider.latitude
    longitude = provider.longitude

    has_latitude = latitude is not None

    has_longitude = longitude is not None

    if not has_latitude and not has_longitude:

        return {
            "state": "optional",
            "label": "الإحداثيات غير مسجلة",
            "is_valid": True,
            "has_coordinates": False,
        }

    if has_latitude != has_longitude:

        return {
            "state": "invalid",
            "label": "الإحداثيات غير مكتملة",
            "is_valid": False,
            "has_coordinates": False,
        }

    is_valid = (
        -90 <= latitude <= 90
        and -180 <= longitude <= 180
    )

    return {
        "state": "valid" if is_valid else "invalid",
        "label": (
            "الإحداثيات صالحة"
            if is_valid
            else "الإحداثيات خارج النطاق المسموح"
        ),
        "is_valid": is_valid,
        "has_coordinates": is_valid,
    }


# ==========================================
# SERVICE IMPACT STATISTICS
# ==========================================

def get_provider_service_impact(provider):

    services = provider.services.all()

    statistics = services.aggregate(

        total_services=Count("pk"),

        published_services=Count(
            "pk",
            filter=Q(
                status=Service.Status.PUBLISHED,
            ),
        ),

        draft_services=Count(
            "pk",
            filter=Q(
                status=Service.Status.DRAFT,
            ),
        ),

        archived_services=Count(
            "pk",
            filter=Q(
                status=Service.Status.ARCHIVED,
            ),
        ),

    )

    visible_services = (
        Service.objects.public()
        .filter(provider=provider)
        .count()
    )

    statistics["visible_services"] = (
        visible_services
    )

    statistics["hidden_published_services"] = (
        statistics["published_services"]
        - visible_services
    )

    return statistics


# ==========================================
# PROVIDER AUDIT HISTORY
# ==========================================

def get_provider_audit_history(provider):

    content_type = (
        ContentType.objects.get_for_model(
            ProviderProfile,
        )
    )

    return (
        LogEntry.objects.filter(
            content_type=content_type,
            object_id=str(provider.pk),
        )
        .select_related("user")
        .order_by("-action_time", "-pk")
    )


# ==========================================
# AVAILABLE ADMIN DECISIONS
# ==========================================

def get_available_decisions(
    *,
    provider,
    verification_state,
    account_report,
    submission_report,
):

    can_approve = (
        verification_state == SUBMITTED
        and account_report["is_eligible"]
        and submission_report["is_valid"]
    )

    can_reject = (
        verification_state == SUBMITTED
    )

    can_suspend = (
        provider.status
        == ProviderProfile.Status.ACTIVE
    )

    can_reactivate = (
        provider.status
        == ProviderProfile.Status.SUSPENDED
    )

    can_reverify = (
        verification_state == APPROVED
    )

    return {
        "can_approve": can_approve,
        "can_reject": can_reject,
        "can_suspend": can_suspend,
        "can_reactivate": can_reactivate,
        "can_reverify": can_reverify,
    }


# ==========================================
# PROVIDER APPROVAL REVIEW
# ==========================================

@admin_required
@require_safe
def provider_approval_detail(request, pk):

    provider = get_object_or_404(
        get_approval_queryset(),
        pk=pk,
    )

    account = provider.user

    verification_state = (
        get_verification_state(provider)
    )

    required_fields_report = (
        get_required_fields_report(provider)
    )

    submission_report = (
        get_submission_validation_report(provider)
    )

    account_report = (
        get_account_eligibility_report(provider)
    )

    location_report = (
        get_location_report(provider)
    )

    service_statistics = (
        get_provider_service_impact(provider)
    )

    audit_queryset = (
        get_provider_audit_history(provider)
    )

    audit_total = audit_queryset.count()

    audit_logs = list(
        audit_queryset[:20]
    )

    decisions = get_available_decisions(
        provider=provider,
        verification_state=verification_state,
        account_report=account_report,
        submission_report=submission_report,
    )

    review_token = create_provider_review_token(
        provider
    )

    context = {

        "provider": provider,

        "account": account,

        "verification_state": verification_state,

        "verification_state_label": (
            VERIFICATION_STATE_LABELS.get(
                verification_state,
                "غير معروف",
            )
        ),

        "required_fields_report": (
            required_fields_report
        ),

        "submission_report": submission_report,

        "account_report": account_report,

        "location_report": location_report,

        "service_statistics": service_statistics,

        "audit_logs": audit_logs,

        "audit_total": audit_total,

        "decisions": decisions,

        "review_token": review_token,

        "breadcrumb": "مراجعة اعتماد المزود",

    }

    return render(
        request,
        "dashboard/approvals/detail.html",
        context,
    )
