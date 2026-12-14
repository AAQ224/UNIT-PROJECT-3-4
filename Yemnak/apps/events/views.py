from django.http import Http404
from django.shortcuts import render


def start_journey(request, occasion_slug):

    occasion_types = {
        "wedding": "زواج",
        "graduation": "حفل تخرج",
        "newborn": "مولود جديد",
        "engagement": "ملكة وخطوبة",
        "family": "اجتماع عائلي",
        "other": "مناسبة أخرى",
    }

    occasion_name = occasion_types.get(occasion_slug)

    if occasion_name is None:
        raise Http404("نوع المناسبة غير موجود")

    context = {
        "occasion_name": occasion_name,
        "occasion_slug": occasion_slug,
    }

    return render(
        request,
        "events/journey/details.html",
        context,
    )