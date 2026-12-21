import csv
from decimal import Decimal

from django import forms
from django.core.paginator import Paginator
from django.contrib.auth import get_user_model
from django.db.models import Avg, Count, Sum
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_safe

from apps.accounts.decorators import admin_required
from apps.bookings.models import Booking
from apps.events.models import Event
from apps.providers.models import ProviderProfile
from apps.services.models import Category, Service
from apps.reviews.models import Review


class ReportFilterForm(forms.Form):
    start = forms.DateField(label="من", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    end = forms.DateField(label="إلى", required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def clean(self):
        data = super().clean()
        if data.get("start") and data.get("end") and data["start"] > data["end"]:
            raise forms.ValidationError("تاريخ البداية يجب أن يسبق تاريخ النهاية أو يساويه.")
        return data


def in_period(queryset, data):
    if data.get("start"):
        queryset = queryset.filter(created_at__date__gte=data["start"])
    if data.get("end"):
        queryset = queryset.filter(created_at__date__lte=data["end"])
    return queryset


def grouped_counts(queryset, field):
    return {
        row[field]: row["count"]
        for row in queryset.order_by().values(field).annotate(count=Count("pk"))
    }


def status_rows(queryset, field, choices, total):
    counts = grouped_counts(queryset, field)
    return [
        {"label": label, "count": counts.get(value, 0),
         "percent": round(counts.get(value, 0) * 100 / total) if total else 0}
        for value, label in choices
    ]


def build_report(data, *, valid=True):
    User = get_user_model()
    users = User.objects.all()
    providers = ProviderProfile.objects.all()
    services = Service.objects.all()
    current = [
        ("إجمالي الحسابات", users.count()),
        ("العملاء النشطون", users.filter(role="customer", is_active=True, is_staff=False, is_superuser=False).count()),
        ("مزودو الخدمة النشطون (حسابات)", users.filter(role="provider", is_active=True, is_staff=False, is_superuser=False).count()),
        ("الملفات التجارية", providers.count()),
        ("المزودون المعتمدون", providers.filter(verification_status="approved").count()),
        ("إجمالي الخدمات", services.count()),
        ("الخدمات المتاحة للعامة", Service.objects.public().count()),
        ("التصنيفات النشطة", Category.objects.filter(is_active=True).count()),
    ]
    bookings = in_period(Booking.objects.all(), data) if valid else Booking.objects.none()
    events = in_period(Event.objects.all(), data) if valid else Event.objects.none()
    reviews = in_period(Review.objects.all(), data) if valid else Review.objects.none()
    booked = bookings.count()
    counts = grouped_counts(bookings, "status")
    zero = Decimal("0.00")
    # These are recorded booking totals, not collected payments or platform revenue.
    amounts = {
        row["status"]: row["amount"] or zero
        for row in bookings.order_by().values("status").annotate(amount=Sum("total_price"))
    }
    avg = reviews.filter(is_visible=True).aggregate(value=Avg("rating"))["value"]
    event_total = events.count()
    review_count = reviews.count()
    booking_rows = [
        {"label": label, "count": counts.get(value, 0),
         "amount": amounts.get(value, zero),
         "percent": round(counts.get(value, 0) * 100 / booked) if booked else 0}
        for value, label in Booking.Status.choices
    ]
    event_rows = status_rows(events, "event_type", Event.EVENT_TYPES, event_total)
    activity = [
        ("المناسبات المنشأة", event_total),
        ("الحجوزات المنشأة", booked),
        ("التقييمات المنشأة", review_count),
        ("متوسط التقييمات الظاهرة", round(avg, 1) if avg is not None else None),
    ]
    value_rows = [
        ("قيمة الحجوزات المعلقة", amounts.get(Booking.Status.PENDING, zero)),
        ("قيمة الحجوزات المؤكدة", amounts.get(Booking.Status.CONFIRMED, zero)),
        ("قيمة الحجوزات المكتملة", amounts.get(Booking.Status.COMPLETED, zero)),
    ]
    service_rows = list(
        bookings.filter(status__in=[Booking.Status.CONFIRMED, Booking.Status.COMPLETED])
        .order_by().values("service__category__name").annotate(count=Count("pk"), amount=Sum("total_price"))
        .order_by("-count", "service__category__name")
    )
    provider_rows = status_rows(
        providers, "verification_status",
        ProviderProfile._meta.get_field("verification_status").choices,
        current[3][1],
    )
    return {
        "current": current, "activity": activity, "value_rows": value_rows,
        "booking_rows": booking_rows, "event_rows": event_rows,
        "service_rows": service_rows, "provider_rows": provider_rows,
    }


@admin_required
@require_safe
def reports(request):
    form = ReportFilterForm(request.GET)
    valid = form.is_valid()
    report = build_report(form.cleaned_data if valid else {}, valid=valid)
    params = request.GET.copy()
    params.pop("export", None)
    params.pop("category_page", None)
    return render(request, "dashboard/reports/index.html", {
        "breadcrumb": "التقارير والإحصائيات", "form": form, "report": report,
        "query_params": params.urlencode(), "valid": valid,
        "service_rows_page": Paginator(report["service_rows"], 10).get_page(request.GET.get("category_page")),
    })


def safe_csv_text(value):
    value = str(value)
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


@admin_required
@require_safe
def reports_export(request):
    form = ReportFilterForm(request.GET)
    if not form.is_valid():
        return HttpResponse("الفترة الزمنية غير صالحة.", status=400, content_type="text/plain; charset=utf-8")
    data = form.cleaned_data
    report = build_report(data)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="yemnak-report.csv"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(["تقرير يمناك", timezone.localdate().isoformat()])
    writer.writerow(["من", data.get("start") or "الكل", "إلى", data.get("end") or "الكل"])
    writer.writerow(["المؤشر", "القيمة"])
    writer.writerow(["الوضع الحالي (غير مقيد بالفترة)"])
    writer.writerows(report["current"])
    writer.writerow(["النشاط حسب تاريخ الإنشاء"])
    writer.writerows(report["activity"])
    writer.writerow(["حالة الحجز", "العدد", "قيمة الحجوزات (ر.س)"])
    for row in report["booking_rows"]:
        writer.writerow([row["label"], row["count"], format(row["amount"], ".2f")])
    writer.writerow(["نوع المناسبة", "العدد"])
    for row in report["event_rows"]:
        writer.writerow([row["label"], row["count"]])
    writer.writerow(["حالة اعتماد المزود (حالي)", "العدد"])
    for row in report["provider_rows"]:
        writer.writerow([row["label"], row["count"]])
    writer.writerow(["تصنيف الخدمة (مؤكد ومكتمل)", "العدد", "القيمة (ر.س)"])
    for row in report["service_rows"]:
        writer.writerow([safe_csv_text(row["service__category__name"]), row["count"], format(row["amount"], ".2f")])
    writer.writerow(["القيم تمثل أسعار الحجوزات المسجلة وليس المدفوعات أو الإيرادات."])
    return response
