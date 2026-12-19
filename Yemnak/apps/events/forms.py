from django import forms
from django.utils import timezone

from apps.bookings.selectors import has_open_event_bookings

from .models import Event

PROTECTED_FIELDS = ("date", "city", "location", "location_maps_url", "venue_choice", "guests_count")
PROTECTED_MESSAGE = (
    "لا يمكن تعديل التاريخ أو المدينة أو الموقع أو اختيار المكان أو عدد الضيوف "
    "لأن لهذه المناسبة طلبات حجز نشطة."
)


class EventEditGuardMixin:
    def clean(self):
        cleaned = super().clean()
        if self.instance.pk and has_open_event_bookings(event=self.instance):
            if any(name in self.changed_data for name in PROTECTED_FIELDS):
                raise forms.ValidationError(PROTECTED_MESSAGE)
        return cleaned


class EventValidationMixin:
    def clean_date(self):
        date = self.cleaned_data["date"]
        if self.instance.pk and self.instance.date == date:
            return date
        if date < timezone.localdate():
            raise forms.ValidationError("التاريخ لازم يكون اليوم أو بعده.")
        return date

    def clean_guests_count(self):
        guests = self.cleaned_data["guests_count"]
        if guests < 1:
            raise forms.ValidationError("عدد الضيوف لازم يكون 1 على الأقل.")
        return guests

    def clean_budget(self):
        budget = self.cleaned_data.get("budget")
        if budget is not None and budget < 0:
            raise forms.ValidationError("الميزانية ما تكون أقل من صفر.")
        return budget


class EventForm(EventEditGuardMixin, EventValidationMixin, forms.ModelForm):
    def clean_location_maps_url(self):
        if "location_maps_url" not in self.data and self.instance.pk:
            return "" if self.cleaned_data.get("location") != self.initial.get("location") else self.initial.get("location_maps_url", "")
        return self.cleaned_data.get("location_maps_url", "")

    class Meta:
        model = Event
        fields = ["title", "event_type", "date", "location", "location_maps_url", "guests_count", "budget", "notes"]
        labels = {
            "title": "اسم المناسبة",
            "event_type": "نوع المناسبة",
            "date": "التاريخ",
            "location": "المكان",
            "guests_count": "عدد الضيوف",
            "budget": "الميزانية (اختياري)",
            "notes": "ملاحظات (اختياري)",
        }
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }