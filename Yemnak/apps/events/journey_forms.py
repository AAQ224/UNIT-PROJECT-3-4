from django import forms
from django.utils import timezone

from .models import Event


class JourneyDetailsForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = [
            "event_type",
            "title",
            "date",
            "city",
            "guests_count",
            "budget",
        ]
        labels = {
            "event_type": "نوع المناسبة",
            "title": "عنوان المناسبة",
            "date": "تاريخ المناسبة",
            "city": "المدينة",
            "guests_count": "عدد الضيوف",
            "budget": "الميزانية (ريال)",
        }
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["city"].required = True

    def clean_date(self):
        date = self.cleaned_data["date"]
        if date < timezone.localdate():
            raise forms.ValidationError("لا يمكن اختيار تاريخ في الماضي.")
        return date

    def clean_guests_count(self):
        guests = self.cleaned_data["guests_count"]
        if guests < 1:
            raise forms.ValidationError("عدد الضيوف لازم يكون 1 أو أكثر.")
        return guests

    def clean_budget(self):
        budget = self.cleaned_data["budget"]
        if budget is not None and budget < 0:
            raise forms.ValidationError("الميزانية لا يمكن أن تكون سالبة.")
        return budget



class JourneyLocationForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ["venue_choice", "location"]
        labels = {
            "venue_choice": "وين بتكون مناسبتك؟",
            "location": "عنوان الموقع الخاص",
        }
        widgets = {
            "venue_choice": forms.RadioSelect,
        }
        help_texts = {
            "location": "هذا العنوان ما يظهر للعامة، ويُشارك فقط مع المزود المعني بعد موافقتك.",
        }

    def clean(self):
        cleaned = super().clean()
        venue_choice = cleaned.get("venue_choice")
        location = (cleaned.get("location") or "").strip()

        if venue_choice == "private":
            if not location:
                self.add_error("location", "اكتب عنوان الموقع الخاص.")
        else:
            cleaned["location"] = ""

        return cleaned