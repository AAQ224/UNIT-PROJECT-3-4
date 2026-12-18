
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST

from apps.accounts.decorators import admin_required
from apps.bookings.exceptions import BookingBusyError

from .service_moderation import (
    suspend_service,
    reactivate_service,
    StaleServiceModerationError,
    InvalidServiceModerationTransition,
)

from .service_moderation_forms import (
    ServiceModerationForm,
)


# ==========================================
# REDIRECT TO SERVICE DETAILS
# ==========================================

def _redirect_to_service(pk):

    return redirect(
        "dashboard:service_detail",
        pk=pk,
    )


# ==========================================
# FORM ERROR MESSAGES
# ==========================================

def _display_form_errors(request, form):

    for errors in form.errors.values():

        for error in errors:

            messages.error(
                request,
                str(error),
            )


# ==========================================
# MODERATION ACTION HANDLER
# ==========================================

def _handle_moderation_action(
    *,
    request,
    pk,
    operation,
    success_message,
):

    form = ServiceModerationForm(
        request.POST,
    )

    if not form.is_valid():

        _display_form_errors(
            request,
            form,
        )

        return _redirect_to_service(pk)

    try:

        service = operation(

            actor=request.user,

            service_id=pk,

            reason=form.cleaned_data[
                "reason"
            ],

            decision_token=form.cleaned_data[
                "decision_token"
            ],

        )

    except StaleServiceModerationError as error:

        for message in error.messages:

            messages.warning(
                request,
                message,
            )

        return _redirect_to_service(pk)

    except InvalidServiceModerationTransition as error:

        for message in error.messages:

            messages.warning(
                request,
                message,
            )

        return _redirect_to_service(pk)

    except BookingBusyError as error:

        messages.warning(
            request,
            error.message,
        )

        return _redirect_to_service(pk)

    except ValidationError as error:

        for message in error.messages:

            messages.error(
                request,
                message,
            )

        return _redirect_to_service(pk)

    messages.success(
        request,
        success_message.format(
            name=service.name,
        ),
    )

    return _redirect_to_service(
        service.pk,
    )


# ==========================================
# SUSPEND SERVICE
# ==========================================

@admin_required
@require_POST
@csrf_protect
def service_suspend(request, pk):

    return _handle_moderation_action(

        request=request,

        pk=pk,

        operation=suspend_service,

        success_message=(
            "تم إيقاف خدمة «{name}» إدارياً بنجاح. "
            "لن تستقبل حجوزات جديدة، "
            "وتبقى الحجوزات السابقة محفوظة."
        ),

    )


# ==========================================
# REACTIVATE SERVICE
# ==========================================

@admin_required
@require_POST
@csrf_protect
def service_reactivate(request, pk):

    return _handle_moderation_action(

        request=request,

        pk=pk,

        operation=reactivate_service,

        success_message=(
            "تم رفع الإيقاف الإداري عن خدمة "
            "«{name}» بنجاح. "
            "يخضع ظهورها لشروط النشر والأهلية."
        ),

    )
