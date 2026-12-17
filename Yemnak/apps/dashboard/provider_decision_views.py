
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST

from apps.accounts.decorators import admin_required
from apps.providers.models import ProviderProfile

from .provider_approval_forms import (
    ProviderApproveForm,
    ProviderRejectForm,
    ProviderSuspendForm,
    ProviderReactivateForm,
    ProviderReverificationForm,
)

from .provider_services import (
    approve_provider,
    reject_provider,
    suspend_provider,
    reactivate_provider,
    request_provider_reverification,
)


# ==========================================
# REDIRECT TO PROVIDER REVIEW
# ==========================================

def redirect_to_provider_review(provider_id):

    return redirect(
        "dashboard:provider_approval_detail",
        pk=provider_id,
    )


# ==========================================
# DISPLAY FORM ERRORS
# ==========================================

def display_form_errors(request, form):

    for field_errors in form.errors.values():

        for error in field_errors:

            messages.error(
                request,
                str(error),
            )


# ==========================================
# SHARED DECISION HANDLER
# ==========================================

def execute_provider_decision(
    request,
    *,
    provider_id,
    form_class,
    service_function,
    success_message,
    requires_reason=False,
):

    provider = get_object_or_404(
        ProviderProfile,
        pk=provider_id,
    )

    # Validate submitted form data.

    form = form_class(
        request.POST,
    )

    if not form.is_valid():

        display_form_errors(
            request,
            form,
        )

        return redirect_to_provider_review(
            provider.pk,
        )

    # Prepare shared service arguments.

    arguments = {

        "actor": request.user,

        "provider_id": provider.pk,

        "review_token": (
            form.cleaned_data["review_token"]
        ),

    }

    if requires_reason:

        arguments["reason"] = (
            form.cleaned_data["reason"]
        )

    # Execute the administrative decision.

    try:

        service_function(
            **arguments,
        )

    except ValidationError as error:

        for message in error.messages:

            messages.error(
                request,
                message,
            )

    else:

        messages.success(
            request,
            success_message,
        )

    return redirect_to_provider_review(
        provider.pk,
    )


# ==========================================
# APPROVE PROVIDER
# ==========================================

@admin_required
@require_POST
@csrf_protect
def provider_approve(request, pk):

    return execute_provider_decision(

        request,

        provider_id=pk,

        form_class=ProviderApproveForm,

        service_function=approve_provider,

        success_message=(
            "تم اعتماد مزود الخدمة بنجاح "
            "وإرسال إشعار بنتيجة الاعتماد."
        ),

    )


# ==========================================
# REJECT PROVIDER
# ==========================================

@admin_required
@require_POST
@csrf_protect
def provider_reject(request, pk):

    return execute_provider_decision(

        request,

        provider_id=pk,

        form_class=ProviderRejectForm,

        service_function=reject_provider,

        success_message=(
            "تم رفض طلب الاعتماد وحفظ السبب "
            "وإرسال إشعار إلى المزود."
        ),

        requires_reason=True,

    )


# ==========================================
# SUSPEND PROVIDER
# ==========================================

@admin_required
@require_POST
@csrf_protect
def provider_suspend(request, pk):

    return execute_provider_decision(

        request,

        provider_id=pk,

        form_class=ProviderSuspendForm,

        service_function=suspend_provider,

        success_message=(
            "تم تعليق نشاط مزود الخدمة بنجاح "
            "وإرسال إشعار إليه."
        ),

        requires_reason=True,

    )


# ==========================================
# REACTIVATE PROVIDER
# ==========================================

@admin_required
@require_POST
@csrf_protect
def provider_reactivate(request, pk):

    return execute_provider_decision(

        request,

        provider_id=pk,

        form_class=ProviderReactivateForm,

        service_function=reactivate_provider,

        success_message=(
            "تم إعادة تنشيط مزود الخدمة "
            "وإرسال إشعار إليه."
        ),

    )


# ==========================================
# REQUEST REVERIFICATION
# ==========================================

@admin_required
@require_POST
@csrf_protect
def provider_reverify(request, pk):

    return execute_provider_decision(

        request,

        provider_id=pk,

        form_class=ProviderReverificationForm,

        service_function=(
            request_provider_reverification
        ),

        success_message=(
            "تم طلب إعادة اعتماد الملف التجاري "
            "وإرسال إشعار إلى المزود."
        ),

        requires_reason=True,

    )
