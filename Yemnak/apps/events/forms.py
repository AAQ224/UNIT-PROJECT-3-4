from django import forms
from django.utils import timezone

from .models import Event


class EventForm(forms.ModelForm):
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

    def clean_date(self):
        date = self.cleaned_data["date"]
        if date < timezone.localdate():
            raise forms.ValidationError("التاريخ لازم يكون اليوم أو بعده.")
        return date

    def clean_guests_count(self):
        guests = self.cleaned_data["guests_count"]
        if guests < 1:
            raise forms.ValidationError("عدد الضيوف لازم يكون 1 على الأقل.")
        return guests