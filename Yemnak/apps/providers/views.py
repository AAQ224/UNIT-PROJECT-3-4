from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounts.decorators import provider_required
from apps.services.models import Service

from .dashboard_stats import (
    booking_totals,
    recent_pending,
    service_performance,
    upcoming_confirmed,
)
from .forms import BusinessProfileForm
from .models import ProviderProfile
from .verification import material_snapshot, save_profile

RESET_MESSAGE = "\u063a\u064a\u0651\u0631\u062a \u0628\u064a\u0627\u0646\u0627\u062a \u062c\u0648\u0647\u0631\u064a\u0629\u060c \u0641\u0639\u0627\u062f \u0645\u0644\u0641\u0643 \u0625\u0644\u0649 \u062d\u0627\u0644\u0629 \u0628\u0627\u0646\u062a\u0638\u0627\u0631 \u0627\u0644\u0627\u0639\u062a\u0645\u0627\u062f. \u0642\u062f\u0651\u0645\u0647 \u0644\u0644\u0627\u0639\u062a\u0645\u0627\u062f \u0645\u0646 \u062c\u062f\u064a\u062f."


def get_profile(user):
    return ProviderProfile.objects.filter(user=user).first()


@provider_required
def dashboard(request):
    profile = get_profile(request.user)
    # None تعني لا توجد بيانات بعد (تظهر "—")، ولا نعرض أرقاماً وهمية.
    active_services = (
        Service.objects.filter(
            provider=profile, status=Service.Status.PUBLISHED
        ).count()
        if profile
        else None
    )
    totals = booking_totals(request.user)
    stats = [
        {"label": "الخدمات النشطة", "icon": "bi-briefcase", "value": active_services},
        {"label": "طلبات جديدة", "icon": "bi-inbox", "value": totals["pending"]},
        {"label": "حجوزات مؤكدة", "icon": "bi-check2-circle", "value": totals["confirmed"]},
        {"label": "حجوزات مكتملة", "icon": "bi-trophy", "value": totals["completed"]},
        {
            "label": "القيمة التقديرية للحجوزات",
            "icon": "bi-cash-stack",
            "value": totals["value"],
            "money": True,
        },
        {"label": "تقييم العملاء", "icon": "bi-star", "value": None},
    ]
    context = {
        "stats": stats,
        "profile": profile,
        "completion": profile.completion_percent if profile else 0,
        "recent_requests": recent_pending(request.user),
        "upcoming": upcoming_confirmed(request.user),
    }
    return render(request, "providers/dashboard.html", context)


@provider_required
def profile(request):
    provider = get_profile(request.user)
    context = {
        "provider": provider,
        "completion": provider.completion_percent if provider else 0,
    }
    return render(request, "providers/profile.html", context)


@provider_required
def profile_edit(request):
    # ملف المستخدم الحالي فقط، ولا يوجد أي معرّف في الرابط يمكن التلاعب به.
    instance = get_profile(request.user)
    before = material_snapshot(instance) if instance else None
    if request.method == "POST":
        form = BusinessProfileForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            _, reset = save_profile(actor=request.user, form=form, before=before)
            if reset:
                messages.warning(request, RESET_MESSAGE)
            messages.success(request, "تم حفظ ملفك التجاري.")
            return redirect("providers:profile")
        messages.error(request, "تحقق من الحقول المظللة وأعد المحاولة.")
    else:
        form = BusinessProfileForm(instance=instance)
    return render(request, "providers/profile_edit.html", {"form": form})


def public_profile(request, pk):
    # صفحة عامة: مزوّد نشط ومعتمد فقط، وغيره 404 حتى لا نكشف وجود حساب غير معتمد.
    provider = get_object_or_404(
        ProviderProfile,
        pk=pk,
        status=ProviderProfile.Status.ACTIVE,
        verification_status=ProviderProfile.Verification.APPROVED,
        user__is_active=True,
        user__role="provider",
        user__is_staff=False,
        user__is_superuser=False,
    )
    services = (
        Service.objects.public()
        .filter(provider=provider)
        .select_related("category")
        .prefetch_related("images")
        .order_by("name")
    )
    # التقييمات تنتظر موديل فيصل، فلا نعرض تقييماً وهمياً.
    context = {"provider": provider, "services": services, "rating": None}
    return render(request, "providers/public_profile.html", context)


@provider_required
def analytics(request):
    rows = service_performance(request.user)
    return render(request, "providers/analytics.html", {"rows": rows})
