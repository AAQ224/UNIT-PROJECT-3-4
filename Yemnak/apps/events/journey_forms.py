from django import forms

from apps.providers.forms import CITIES

from .forms import EventEditGuardMixin, EventValidationMixin
from .models import Event


class JourneyDetailsForm(EventEditGuardMixin, EventValidationMixin, forms.ModelForm):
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
        self.fields["city"] = forms.ChoiceField(
            label="المدينة",
            choices=[("", "اختر المدينة")] + [(c, c) for c in CITIES],
        )


class JourneyLocationForm(EventEditGuardMixin, forms.ModelForm):
    class Meta:
        model = Event
        fields = ["venue_choice", "location", "location_maps_url"]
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
            if not location and not cleaned.get("location_maps_url"):
                self.add_error("location", "اكتب عنوان الموقع الخاص أو أضف رابط الخرائط.")
            else:
                cleaned["location"] = location or "موقع محدد في خرائط قوقل"
        else:
            cleaned["location"] = ""
            cleaned["location_maps_url"] = ""

        return cleaned