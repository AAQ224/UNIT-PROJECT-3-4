from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from apps.accounts.decorators import provider_required

from .verification import SUBMITTED, get_verification_state, submit_provider_for_verification
from .views import get_profile


@provider_required
@require_POST
def profile_submit(request):
    profile = get_profile(request.user)
    if profile is None:
        messages.info(request, "أنشئ ملفك التجاري أولاً ثم قدّمه للاعتماد.")
        return redirect("providers:profile_edit")

    if get_verification_state(profile) == SUBMITTED:
        messages.info(request, "طلبك قيد المراجعة بالفعل.")
        return redirect("providers:profile")

    try:
        submit_provider_for_verification(actor=request.user, provider=profile)
    except ValidationError as error:
        for message in error.messages:
            messages.error(request, message)
    except PermissionDenied:
        messages.error(request, "لا يمكنك تنفيذ هذا الإجراء.")
    else:
        messages.success(request, "تم تقديم ملفك للاعتماد. ستصلك النتيجة بإشعار.")
    return redirect("providers:profile")
