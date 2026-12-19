from django import forms
from django.contrib import messages
from django.contrib.admin.models import LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_safe

from apps.accounts.decorators import admin_required
from apps.bookings.exceptions import BookingBusyError
from apps.reviews.models import Review
from apps.reviews.services import ReviewError, hide_review, restore_review


class ReviewModerationForm(forms.Form):
    action = forms.ChoiceField(choices=(("hide", "إخفاء"), ("restore", "استعادة")), widget=forms.HiddenInput)
    reason = forms.CharField(
        label="سبب القرار", max_length=500,
        widget=forms.Textarea(attrs={"rows": 4, "placeholder": "اكتب سبب القرار بوضوح"}),
    )


def review_queryset():
    return Review.objects.select_related(
        "booking__event__owner", "booking__service__provider", "moderated_by"
    )


@admin_required
@require_safe
def reviews_list(request):
    queryset = review_queryset()
    statistics = Review.objects.aggregate(
        total=Count("pk"),
        visible=Count("pk", filter=Q(is_visible=True)),
        hidden=Count("pk", filter=Q(is_visible=False)),
        average=Avg("rating", filter=Q(is_visible=True)),
    )
    q = request.GET.get("q", "").strip()[:150]
    status = request.GET.get("status", "")
    rating = request.GET.get("rating", "")
    sort = request.GET.get("sort", "newest")
    if status not in ("visible", "hidden"):
        status = ""
    if rating not in ("1", "2", "3", "4", "5"):
        rating = ""
    if sort not in ("newest", "oldest", "lowest", "highest"):
        sort = "newest"
    if q:
        queryset = queryset.filter(
            Q(comment__icontains=q)
            | Q(booking__service_name__icontains=q)
            | Q(booking__provider_name__icontains=q)
            | Q(booking__event__owner__username__icontains=q)
            | Q(booking__event__owner__first_name__icontains=q)
            | Q(booking__event__owner__last_name__icontains=q)
            | Q(booking__event__title__icontains=q)
        )
    if status:
        queryset = queryset.filter(is_visible=status == "visible")
    if rating:
        queryset = queryset.filter(rating=int(rating))
    order = {
        "newest": ("-created_at", "-pk"),
        "oldest": ("created_at", "pk"),
        "lowest": ("rating", "-created_at", "-pk"),
        "highest": ("-rating", "-created_at", "-pk"),
    }[sort]
    page_obj = Paginator(queryset.order_by(*order), 20).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "dashboard/reviews/list.html", {
        "breadcrumb": "إدارة التقييمات", "statistics": statistics, "page_obj": page_obj,
        "q": q, "status": status, "rating": rating, "sort": sort,
        "rating_choices": ("5", "4", "3", "2", "1"), "query_params": params.urlencode(),
    })


@admin_required
@require_http_methods(["GET", "HEAD", "POST"])
def review_detail(request, pk):
    review = get_object_or_404(review_queryset(), pk=pk)
    if request.method == "POST":
        form = ReviewModerationForm(request.POST)
        if form.is_valid():
            action = form.cleaned_data["action"]
            operation = hide_review if action == "hide" else restore_review
            try:
                operation(actor=request.user, review_id=pk, reason=form.cleaned_data["reason"])
            except (ReviewError, BookingBusyError) as error:
                form.add_error(None, error.message)
            else:
                messages.success(request, "تم إخفاء التقييم." if action == "hide" else "تم استعادة التقييم.")
                return redirect("dashboard:review_detail", pk=pk)
            review.refresh_from_db()
    else:
        form = ReviewModerationForm(initial={"action": "hide" if review.is_visible else "restore"})
    logs = LogEntry.objects.filter(
        content_type=ContentType.objects.get_for_model(Review),
        object_id=str(pk),
    ).select_related("user").order_by("-action_time", "-pk")
    log_page = Paginator(logs, 15).get_page(request.GET.get("log_page"))
    return render(request, "dashboard/reviews/detail.html", {
        "breadcrumb": "تفاصيل التقييم", "review": review,
        "form": form, "log_page": log_page,
    })
