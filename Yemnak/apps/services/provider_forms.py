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


# ---------------------------------------------------------------------------
# Add / edit service form
# ---------------------------------------------------------------------------

from decimal import Decimal

from django.core.validators import FileExtensionValidator

from apps.providers.forms import CITIES

MAX_IMAGES = 6
MAX_IMAGE_MB = 2
MAX_FEATURES = 10
ALLOWED_IMAGE_EXTENSIONS = ["jpg", "jpeg", "png", "webp"]

PRICING_UNIT_CHOICES = [
    ("per_event", "للمناسبة"),
    ("per_hour", "للساعة"),
    ("per_guest", "للشخص"),
    ("per_day", "لليوم"),
    ("per_item", "للقطعة"),
]

PUBLISH_CHOICES = [
    ("draft", "مسودة"),
    ("published", "نشر الخدمة"),
]

# TODO: تنتقل لحقل fields_schema في موديل Category بعد اعتماد قاعدة البيانات.
# kind: int | decimal | text | bool
SPECS = {
    "venues": [
        {"name": "max_guests", "label": "الحد الأقصى للضيوف", "kind": "int", "required": True},
        {"name": "parking", "label": "مواقف سيارات متوفرة", "kind": "bool"},
        {"name": "facilities", "label": "المرافق", "kind": "text",
         "help": "مثال: قسم نساء منفصل، مطبخ تجهيز، إضاءة."},
    ],
    "hospitality": [
        {"name": "staff_count", "label": "عدد العاملين", "kind": "int", "required": True},
        {"name": "max_guests", "label": "الحد الأقصى للضيوف", "kind": "int"},
        {"name": "duration_hours", "label": "مدة الخدمة (ساعات)", "kind": "decimal"},
        {"name": "beverages", "label": "المشروبات المشمولة", "kind": "text"},
    ],
    "photography": [
        {"name": "duration_hours", "label": "مدة التصوير (ساعات)", "kind": "decimal", "required": True},
        {"name": "photographers_count", "label": "عدد المصورين", "kind": "int", "required": True},
        {"name": "deliverables", "label": "المخرجات", "kind": "text", "required": True,
         "help": "مثال: 300 صورة معدلة، ألبوم مطبوع، فيديو قصير."},
    ],
    "catering": [
        {"name": "min_guests", "label": "الحد الأدنى للضيوف", "kind": "int", "required": True},
        {"name": "menu", "label": "تفاصيل القائمة", "kind": "text", "required": True},
    ],
    "entertainment": [
        {"name": "duration_hours", "label": "مدة الفقرة (ساعات)", "kind": "decimal", "required": True},
        {"name": "requirements", "label": "متطلبات التجهيز", "kind": "text"},
    ],
    "decor": [
        {"name": "items_included", "label": "العناصر المشمولة", "kind": "text", "required": True},
        {"name": "setup_hours", "label": "مدة التركيب (ساعات)", "kind": "decimal"},
    ],
}


def _build_spec_field(spec):
    kind = spec["kind"]
    label = spec["label"]
    if kind == "int":
        field = forms.IntegerField(label=label, required=False,
                                   min_value=1, max_value=100000)
    elif kind == "decimal":
        field = forms.DecimalField(label=label, required=False,
                                   min_value=Decimal("0.5"), max_value=Decimal("72"),
                                   max_digits=4, decimal_places=1)
    elif kind == "bool":
        field = forms.BooleanField(label=label, required=False)
    else:
        field = forms.CharField(label=label, required=False, max_length=300,
                                widget=forms.Textarea(attrs={"rows": 3}))
    field.help_text = spec.get("help", "")
    # مطلوب فقط عند اختيار فئته، ويتحقق منه clean().
    field.is_conditional = bool(spec.get("required"))
    return field


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"accept": "image/*"}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        if not data:
            return []
        if not isinstance(data, (list, tuple)):
            data = [data]
        single_clean = super().clean
        return [single_clean(item, initial) for item in data]


class ServiceForm(forms.Form):
    name = forms.CharField(label="اسم الخدمة", max_length=120)
    category = forms.ChoiceField(
        label="الفئة",
        choices=[("", "اختر الفئة")] + CATEGORY_CHOICES,
    )
    description = forms.CharField(
        label="وصف الخدمة",
        max_length=1500,
        widget=forms.Textarea(attrs={"rows": 5}),
    )

    base_price = forms.DecimalField(
        label="السعر الأساسي (ر.س)",
        min_value=0, max_digits=10, decimal_places=2,
    )
    pricing_unit = forms.ChoiceField(label="وحدة التسعير", choices=PRICING_UNIT_CHOICES)

    images = MultipleImageField(
        label="صور الخدمة",
        required=False,
        help_text=f"حتى {MAX_IMAGES} صور، كل صورة حتى {MAX_IMAGE_MB} ميجابايت (jpg, png, webp).",
    )

    features = forms.CharField(
        label="المميزات",
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
        help_text=f"اكتب كل ميزة في سطر (حتى {MAX_FEATURES}).",
    )
    booking_terms = forms.CharField(
        label="شروط الحجز", required=False, max_length=1000,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    cancellation_terms = forms.CharField(
        label="شروط الإلغاء", required=False, max_length=1000,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    city = forms.ChoiceField(
        label="مدينة الخدمة", required=False,
        choices=[("", "اختر المدينة")] + [(c, c) for c in CITIES],
    )
    location = forms.CharField(label="موقع الخدمة", required=False, max_length=255)
    coverage_radius_km = forms.IntegerField(
        label="نطاق التغطية (كم)", required=False, min_value=1, max_value=500,
    )

    status = forms.ChoiceField(
        label="حالة النشر", choices=PUBLISH_CHOICES, initial="draft",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._conditional_keys = {}
        for slug, specs in SPECS.items():
            for spec in specs:
                key = f"{slug}__{spec['name']}"
                self.fields[key] = _build_spec_field(spec)
                self._conditional_keys[key] = slug
        for field in self.fields.values():
            css = "pv-check" if isinstance(field.widget, forms.CheckboxInput) else "pv-input"
            field.widget.attrs.setdefault("class", css)

    @property
    def category_sections(self):
        return [
            {
                "slug": slug,
                "label": label,
                "fields": [self[f"{slug}__{s['name']}"] for s in SPECS[slug]],
            }
            for slug, label in CATEGORY_CHOICES
            if SPECS.get(slug)
        ]

    def clean_images(self):
        images = self.cleaned_data.get("images") or []
        if len(images) > MAX_IMAGES:
            raise forms.ValidationError(f"الحد الأقصى {MAX_IMAGES} صور.")
        extension_check = FileExtensionValidator(
            ALLOWED_IMAGE_EXTENSIONS,
            message="امتداد الصورة غير مسموح (المسموح: jpg, jpeg, png, webp).",
        )
        for image in images:
            extension_check(image)
            if image.size > MAX_IMAGE_MB * 1024 * 1024:
                raise forms.ValidationError(
                    f"حجم كل صورة يجب ألا يتجاوز {MAX_IMAGE_MB} ميجابايت."
                )
        return images

    def clean_features(self):
        lines = [line.strip() for line in self.cleaned_data["features"].splitlines()]
        lines = [line for line in lines if line]
        if len(lines) > MAX_FEATURES:
            raise forms.ValidationError(f"الحد الأقصى {MAX_FEATURES} مميزات.")
        if any(len(line) > 80 for line in lines):
            raise forms.ValidationError("الميزة الواحدة يجب ألا تتجاوز 80 حرفاً.")
        return lines

    def clean(self):
        cleaned = super().clean()
        selected = cleaned.get("category")

        # حقول الفئات الأخرى تُتجاهل بالكامل، حتى أخطاؤها.
        for key, slug in self._conditional_keys.items():
            if slug != selected:
                self._errors.pop(key, None)
                cleaned.pop(key, None)

        for spec in SPECS.get(selected, []):
            if spec.get("required"):
                key = f"{selected}__{spec['name']}"
                if key not in self._errors and cleaned.get(key) in (None, ""):
                    self.add_error(key, "هذا الحقل مطلوب لهذه الفئة.")
        return cleaned

    def get_details(self):
        """الحقول الخاصة بالفئة المختارة فقط (تُخزَّن لاحقاً في Service.details)."""
        slug = self.cleaned_data.get("category")
        return {
            spec["name"]: self.cleaned_data.get(f"{slug}__{spec['name']}")
            for spec in SPECS.get(slug, [])
        }
