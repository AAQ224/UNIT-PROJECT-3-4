from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounts.decorators import provider_required
from apps.services.models import Service

from .forms import BusinessProfileForm
from .models import ProviderProfile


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
    stats = [
        {"label": "الخدمات النشطة", "icon": "bi-briefcase", "value": active_services},
        {"label": "طلبات جديدة", "icon": "bi-inbox", "value": None},
        {"label": "حجوزات مؤكدة", "icon": "bi-check2-circle", "value": None},
        {"label": "حجوزات مكتملة", "icon": "bi-trophy", "value": None},
        {"label": "القيمة التقديرية للحجوزات", "icon": "bi-cash-stack", "value": None},
        {"label": "تقييم العملاء", "icon": "bi-star", "value": None},
    ]
    context = {
        "stats": stats,
        "profile": profile,
        "completion": profile.completion_percent if profile else 0,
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
    if request.method == "POST":
        form = BusinessProfileForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.user = request.user
            obj.save()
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
def bookings(request):
    return render(request, "providers/bookings.html")


@provider_required
def calendar(request):
    return render(request, "providers/calendar.html")


@provider_required
def analytics(request):
    return render(request, "providers/analytics.html")
