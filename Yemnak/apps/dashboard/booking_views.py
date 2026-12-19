from django import forms
from django.contrib import messages
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_safe

from apps.accounts.decorators import admin_required
from apps.bookings.exceptions import BookingError
from apps.bookings.models import Booking
from apps.bookings.selectors import get_admin_bookings, OPEN_STATUSES
from apps.bookings.services import cancel_booking, run_write_transaction
from apps.events.category_mapping import VENUE_SLUGS


class BookingFilters(forms.Form):
    q = forms.CharField(label="بحث", max_length=150, required=False)
    status = forms.ChoiceField(label="حالة الحجز", choices=[("", "الكل")] + list(Booking.Status.choices), required=False)
    date = forms.DateField(label="تاريخ المناسبة", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    sort = forms.ChoiceField(label="الترتيب", choices=[
        ("newest", "الأحدث"), ("oldest", "الأقدم"),
        ("event_date", "تاريخ المناسبة"), ("price_desc", "الأعلى تكلفة"),
    ], required=False)


class AdminCancellationForm(forms.Form):
    reason = forms.CharField(
        label="سبب الإلغاء", max_length=500,
        widget=forms.Textarea(attrs={"rows": 4, "placeholder": "اكتب سبب إلغاء الحجز"}),
    )
    acknowledge = forms.BooleanField(label="أؤكد إلغاء هذا الحجز وإشعار الأطراف المعنية")


@admin_required
@require_safe
def bookings_list(request):
    queryset = get_admin_bookings(request.user)
    by_status = dict(queryset.order_by().values_list("status").annotate(n=Count("pk")))
    stats = [
        {"label": label, "value": by_status.get(value, 0)}
        for value, label in Booking.Status.choices
    ]
    form = BookingFilters(request.GET)
    order = ("-created_at", "-pk")
    if form.is_valid():
        data = form.cleaned_data
        if data["q"]:
            q = data["q"]
            query = (
                Q(service_name__icontains=q) | Q(provider_name__icontains=q)
                | Q(event__title__icontains=q) | Q(event__owner__username__icontains=q)
                | Q(event__owner__first_name__icontains=q) | Q(event__owner__last_name__icontains=q)
            )
            if q.isascii() and q.isdecimal() and len(q) <= 18:
                query |= Q(pk=int(q))
            queryset = queryset.filter(query)
        if data["status"]:
            queryset = queryset.filter(status=data["status"])
        if data["date"]:
            queryset = queryset.filter(event_date=data["date"])
        order = {
            "newest": ("-created_at", "-pk"), "oldest": ("created_at", "pk"),
            "event_date": ("event_date", "pk"), "price_desc": ("-total_price", "-pk"),
        }.get(data["sort"], order)
    page_obj = Paginator(queryset.order_by(*order), 20).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "dashboard/bookings/list.html", {
        "breadcrumb": "إدارة الحجوزات", "stats": stats, "total": sum(by_status.values()),
        "form": form, "page_obj": page_obj, "query_params": params.urlencode(),
    })


def cancel_with_audit(*, actor, booking_id, reason):
    def operation():
        current_admin = get_user_model().objects.filter(pk=actor.pk).first()
        if current_admin is None or not current_admin.is_platform_admin:
            raise PermissionDenied
        booking = cancel_booking(actor=current_admin, booking_id=booking_id, reason=reason)
        LogEntry.objects.create(
            user_id=actor.pk,
            content_type=ContentType.objects.get_for_model(Booking),
            object_id=str(booking.pk),
            object_repr=f"حجز #{booking.pk}",
            action_flag=CHANGE,
            change_message=f"إلغاء الحجز بواسطة إدارة المنصة. السبب: {reason}",
        )
        return booking
    return run_write_transaction(operation)


@admin_required
@require_http_methods(["GET", "HEAD", "POST"])
def booking_detail(request, pk):
    booking = get_object_or_404(get_admin_bookings(request.user).select_related("cancelled_by", "service__category"), pk=pk)
    form = AdminCancellationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            cancel_with_audit(actor=request.user, booking_id=pk, reason=form.cleaned_data["reason"])
        except BookingError as error:
            form.add_error(None, error.message)
        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))
        else:
            messages.success(request, "تم إلغاء الحجز وإشعار الأطراف المعنية.")
            return redirect("dashboard:booking_detail", pk=pk)
        booking.refresh_from_db()
    related_count = 0
    if booking.service.category.slug in VENUE_SLUGS:
        related_count = Booking.objects.filter(
            event_id=booking.event_id, status__in=OPEN_STATUSES,
        ).exclude(pk=pk).count()
    timeline = [
        {"label": label, "date": date}
        for label, date in (
            ("إنشاء الطلب", booking.created_at),
            ("تأكيد الحجز", booking.confirmed_at),
            ("رفض الحجز", booking.rejected_at),
            ("إلغاء الحجز", booking.cancelled_at),
            ("إكمال الحجز", booking.completed_at),
        ) if date is not None
    ]
    timeline.sort(key=lambda item: item["date"])
    logs = LogEntry.objects.filter(
        content_type=ContentType.objects.get_for_model(Booking), object_id=str(pk)
    ).select_related("user").order_by("-action_time", "-pk")
    return render(request, "dashboard/bookings/detail.html", {
        "breadcrumb": "تفاصيل الحجز", "booking": booking,
        "form": form, "can_cancel": booking.status in OPEN_STATUSES,
        "related_count": related_count, "timeline": timeline,
        "log_page": Paginator(logs, 15).get_page(request.GET.get("log_page")),
    })
