from datetime import date

from django.shortcuts import get_object_or_404, render

from .availability import is_service_available
from .maps import location_context
from .models import Service
from .provider_views import build_detail_rows


def service_detail(request, pk):
    # عامة: خدمة منشورة لمزوّد معتمد ونشط فقط، وغيرها 404.
    queryset = (
        Service.objects.public()
        .select_related("provider", "category")
        .prefetch_related("images")
    )
    service = get_object_or_404(queryset, pk=pk)

    availability = None
    date_value = ""
    raw = request.GET.get("date", "").strip()
    if raw:
        try:
            day = date.fromisoformat(raw)
        except ValueError:
            day = None
        if day is not None:
            date_value = day.isoformat()
            if day < date.today():
                availability = {"error": "اختر تاريخاً قادماً."}
            else:
                availability = {"available": is_service_available(service=service, date=day)}

    context = {
        "service": service,
        "detail_rows": build_detail_rows(service),
        "availability": availability,
        "date_value": date_value,
        "location": location_context(service),
    }
    return render(request, "services/service_detail.html", context)
