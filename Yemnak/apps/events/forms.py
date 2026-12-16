from django import forms
from django.utils import timezone

from .models import Event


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


class EventForm(EventValidationMixin, forms.ModelForm):
    class Meta:
        model = Event
        fields = ["title", "event_type", "date", "location", "guests_count", "budget", "notes"]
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