from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render

from apps.accounts.decorators import provider_required

from .forms import BusinessProfileForm


@provider_required
def dashboard(request):
    # القيم None حتى تتوفر بيانات حقيقية من قاعدة البيانات (لا أرقام وهمية).
    stats = [
        {"label": "الخدمات النشطة", "icon": "bi-briefcase", "value": None},
        {"label": "طلبات جديدة", "icon": "bi-inbox", "value": None},
        {"label": "حجوزات مؤكدة", "icon": "bi-check2-circle", "value": None},
        {"label": "حجوزات مكتملة", "icon": "bi-trophy", "value": None},
        {"label": "القيمة التقديرية للحجوزات", "icon": "bi-cash-stack", "value": None},
        {"label": "تقييم العملاء", "icon": "bi-star", "value": None},
    ]
    return render(request, "providers/dashboard.html", {"stats": stats})


@provider_required
def profile(request):
    # provider يضاف هنا بعد اعتماد الموديلات.
    return render(request, "providers/profile.html")


@provider_required
def profile_edit(request):
    if request.method == "POST":
        form = BusinessProfileForm(request.POST, request.FILES)
        if form.is_valid():
            # TODO: حفظ البيانات بعد اعتماد الموديلات (ProviderProfile).
            messages.info(
                request,
                "البيانات صحيحة. سيتم تفعيل الحفظ بعد اعتماد قاعدة البيانات.",
            )
            return redirect("providers:profile_edit")
        messages.error(request, "تحقق من الحقول المظللة وأعد المحاولة.")
    else:
        form = BusinessProfileForm()
    return render(request, "providers/profile_edit.html", {"form": form})


@provider_required
def bookings(request):
    return render(request, "providers/bookings.html")


@provider_required
def calendar(request):
    return render(request, "providers/calendar.html")


@provider_required
def analytics(request):
    return render(request, "providers/analytics.html")


def public_profile(request, pk):
    # صفحة عامة: بدون تسجيل دخول، وبدون بيانات خاصة (العنوان التفصيلي، الجوال).
    # TODO: بعد الموديلات:
    # provider = get_object_or_404(ProviderProfile, pk=pk, status="active")
    # services = provider.services.filter(status="published")
    raise Http404("Provider not found")
