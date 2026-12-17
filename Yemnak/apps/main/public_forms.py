from django import forms
from django.utils import timezone

from apps.services.models import Category


class ServiceFilterForm(forms.Form):
    SORT_CHOICES = [
        ("newest", "الأحدث"),
        ("price_asc", "السعر: الأقل أولاً"),
        ("price_desc", "السعر: الأعلى أولاً"),
    ]

    q = forms.CharField(
        label="بحث",
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={"placeholder": "ابحث عن خدمة"}),
    )
    category = forms.ModelChoiceField(
        label="الفئة",
        queryset=Category.objects.none(),
        required=False,
        empty_label="كل الفئات",
        to_field_name="slug",
    )
    city = forms.CharField(label="المدينة", required=False, max_length=60)
    min_price = forms.DecimalField(
        label="أقل سعر", required=False, min_value=0, max_digits=10, decimal_places=2
    )
    max_price = forms.DecimalField(
        label="أعلى سعر", required=False, min_value=0, max_digits=10, decimal_places=2
    )
    date = forms.DateField(
        label="تاريخ المناسبة",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    guests = forms.IntegerField(
        label="عدد الضيوف", required=False, min_value=1, max_value=999999
    )
    sort = forms.ChoiceField(
        label="الترتيب", required=False, choices=SORT_CHOICES, initial="newest"
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.filter(
            is_active=True
        ).order_by("order", "id")

    def clean_q(self):
        return (self.cleaned_data.get("q") or "").strip()

    def clean_city(self):
        return (self.cleaned_data.get("city") or "").strip()

    def clean_date(self):
        value = self.cleaned_data.get("date")
        if value and value < timezone.localdate():
            raise forms.ValidationError("لا يمكن اختيار تاريخ ماضٍ.")
        return value

    def clean(self):
        cleaned = super().clean()
        low = cleaned.get("min_price")
        high = cleaned.get("max_price")
        if low is not None and high is not None and low > high:
            raise forms.ValidationError("أقل سعر يجب ألا يتجاوز أعلى سعر.")
        return cleaned