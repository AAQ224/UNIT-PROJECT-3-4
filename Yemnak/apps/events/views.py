from django.contrib import messages
from django.db.models import Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.accounts.decorators import customer_required

from .forms import EventForm
from .models import Event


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


@customer_required
def dashboard(request):
    today = timezone.localdate()
    events = request.user.events.all()
    upcoming = events.filter(date__gte=today)
    context = {
        "total_count": events.count(),
        "upcoming_count": upcoming.count(),
        "total_budget": events.aggregate(total=Sum("budget"))["total"] or 0,
        "next_event": upcoming.first(),
    }
    return render(request, "events/dashboard.html", context)


@customer_required
def event_list(request):
    today = timezone.localdate()
    events = request.user.events.all()

    context = {
        "upcoming": events.filter(date__gte=today),
        "past": events.filter(date__lt=today).order_by("-date"),
    }

    return render(request, "events/event_list.html", context)


@customer_required
def event_detail(request, pk):
    event = get_object_or_404(Event, pk=pk, owner=request.user)
    days_left = (event.date - timezone.localdate()).days
    context = {
        "event": event,
        "days_left": days_left,
    }
    return render(request, "events/event_detail.html", context)


@customer_required
def event_create(request):
    if request.method == "POST":
        form = EventForm(request.POST)
        if form.is_valid():
            event = form.save(commit=False)
            event.owner = request.user
            event.save()
            messages.success(request, "تمت إضافة المناسبة بنجاح.")
            return redirect("events:event_list")
    else:
        form = EventForm()
    return render(request, "events/event_form.html", {"form": form})


@customer_required
def event_update(request, pk):
    event = get_object_or_404(Event, pk=pk, owner=request.user)
    if request.method == "POST":
        form = EventForm(request.POST, instance=event)
        if form.is_valid():
            form.save()
            messages.success(request, "تم تعديل المناسبة بنجاح.")
            return redirect("events:event_list")
    else:
        form = EventForm(instance=event)
    return render(request, "events/event_form.html", {"form": form})


@customer_required
def event_delete(request, pk):
    event = get_object_or_404(Event, pk=pk, owner=request.user)
    if request.method == "POST":
        event.delete()
        messages.success(request, "تم حذف المناسبة.")
        return redirect("events:event_list")
    return render(request, "events/event_confirm_delete.html", {"event": event})