from django import forms

# TODO: تُستبدل بموديل Category بعد اعتماد قاعدة البيانات.
CATEGORY_CHOICES = [
    ("venues", "القاعات والأماكن"),
    ("hospitality", "الضيافة"),
    ("photography", "التصوير"),
    ("catering", "التموين والبوفيهات"),
    ("entertainment", "الترفيه"),
    ("decor", "الديكور والورد"),
]

STATUS_CHOICES = [
    ("draft", "مسودة"),
    ("published", "منشورة"),
    ("archived", "مؤرشفة"),
]

SORT_CHOICES = [
    ("newest", "الأحدث"),
    ("name", "الاسم"),
    ("price_asc", "السعر: الأقل أولاً"),
    ("price_desc", "السعر: الأعلى أولاً"),
]


class ServiceFilterForm(forms.Form):
    q = forms.CharField(
        label="بحث",
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={"placeholder": "ابحث باسم الخدمة"}),
    )
    category = forms.ChoiceField(
        label="الفئة",
        required=False,
        choices=[("", "كل الفئات")] + CATEGORY_CHOICES,
    )
    status = forms.ChoiceField(
        label="الحالة",
        required=False,
        choices=[("", "كل الحالات")] + STATUS_CHOICES,
    )
    sort = forms.ChoiceField(
        label="الترتيب",
        required=False,
        choices=SORT_CHOICES,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "pv-input")

    def clean_q(self):
        return self.cleaned_data["q"].strip()
