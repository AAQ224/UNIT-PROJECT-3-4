from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db.models import Q

from apps.providers.forms import CITIES

from .maps_links import MapsLinkError, coordinates_from_link
from .models import MAX_IMAGES_PER_SERVICE, Category, Service, ServiceImage
from .pricing import MAX_CAPACITY, CAPACITY_REQUIRED_SLUGS, resolve_capacity
from .validators import MAX_FEATURE_LENGTH, MAX_FEATURES

MAX_IMAGE_MB = 2
ALLOWED_IMAGE_EXTENSIONS = ["jpg", "jpeg", "png", "webp"]

PUBLISH_CHOICES = [
    ("draft", "مسودة"),
    ("published", "نشر الخدمة"),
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
    category = forms.ModelChoiceField(
        label="الفئة",
        required=False,
        queryset=Category.objects.filter(is_active=True),
        to_field_name="slug",
        empty_label="كل الفئات",
    )
    status = forms.ChoiceField(
        label="الحالة",
        required=False,
        choices=[("", "كل الحالات")] + list(Service.Status.choices),
    )
    sort = forms.ChoiceField(label="الترتيب", required=False, choices=SORT_CHOICES)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "pv-input")

    def clean_q(self):
        return self.cleaned_data["q"].strip()


def build_spec_field(spec):
    kind = spec["kind"]
    label = spec["label"]
    if kind == "int":
        field = forms.IntegerField(
            label=label, required=False, min_value=1, max_value=100000
        )
    elif kind == "decimal":
        field = forms.DecimalField(
            label=label, required=False,
            min_value=Decimal("0.5"), max_value=Decimal("72"),
            max_digits=4, decimal_places=1,
        )
    elif kind == "bool":
        field = forms.BooleanField(label=label, required=False)
    else:
        field = forms.CharField(
            label=label, required=False, max_length=300,
            widget=forms.Textarea(attrs={"rows": 3}),
        )
    field.help_text = spec.get("help", "")
    # مطلوب عند النشر فقط، ويتحقق منه clean().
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
    category = forms.ModelChoiceField(
        label="الفئة",
        queryset=Category.objects.filter(is_active=True),
        to_field_name="slug",
        empty_label="اختر الفئة",
    )
    description = forms.CharField(
        label="وصف الخدمة", max_length=1500,
        widget=forms.Textarea(attrs={"rows": 5}),
    )
    base_price = forms.DecimalField(
        label="السعر الأساسي (ر.س)", min_value=0, max_digits=10, decimal_places=2,
    )
    pricing_unit = forms.ChoiceField(
        label="وحدة التسعير", choices=Service.PricingUnit.choices,
    )
    images = MultipleImageField(
        label="صور الخدمة",
        required=False,
        help_text=(
            f"حتى {MAX_IMAGES_PER_SERVICE} صور، كل صورة حتى {MAX_IMAGE_MB} "
            "ميجابايت (jpg, png, webp). أول صورة ترفعها تصير صورة الغلاف."
        ),
    )
    features = forms.CharField(
        label="المميزات", required=False,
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
    address = forms.CharField(label="موقع الخدمة", required=False, max_length=255)
    maps_link = forms.URLField(
        label="\u0631\u0627\u0628\u0637 \u0627\u0644\u0645\u0648\u0642\u0639 \u0645\u0646 \u0642\u0648\u0642\u0644 \u0645\u0627\u0628", required=False, max_length=500,
        help_text=(
            "\u0627\u0644\u0635\u0642 \u0631\u0627\u0628\u0637 \u0627\u0644\u0645\u0648\u0642\u0639 \u0645\u0646 \u062a\u0637\u0628\u064a\u0642 \u0642\u0648\u0642\u0644 \u0645\u0627\u0628 (\u0645\u0634\u0627\u0631\u0643\u0629 \u062b\u0645 \u0646\u0633\u062e \u0627\u0644\u0631\u0627\u0628\u0637). "
            "\u0625\u0630\u0627 \u0644\u0635\u0642\u062a\u0647 \u064a\u062d\u0644 \u0645\u062d\u0644 \u0627\u0644\u0646\u0642\u0637\u0629 \u0627\u0644\u0645\u062d\u062f\u062f\u0629 \u0639\u0644\u0649 \u0627\u0644\u062e\u0631\u064a\u0637\u0629."
        ),
        widget=forms.URLInput(attrs={"dir": "ltr", "placeholder": "https://maps.app.goo.gl/..."}),
    )
    latitude = forms.DecimalField(
        label="\u062e\u0637 \u0627\u0644\u0639\u0631\u0636", required=False,
        min_value=Decimal("-90"), max_value=Decimal("90"),
        max_digits=9, decimal_places=6,
        widget=forms.NumberInput(attrs={"step": "any"}),
    )
    longitude = forms.DecimalField(
        label="\u062e\u0637 \u0627\u0644\u0637\u0648\u0644", required=False,
        min_value=Decimal("-180"), max_value=Decimal("180"),
        max_digits=9, decimal_places=6,
        widget=forms.NumberInput(attrs={"step": "any"}),
    )
    capacity = forms.IntegerField(
        label="\u0627\u0644\u0633\u0639\u0629 (\u0639\u062f\u062f \u0627\u0644\u0636\u064a\u0648\u0641)",
        required=False, min_value=1, max_value=MAX_CAPACITY,
    )
    coverage_radius_km = forms.IntegerField(
        label="نطاق التغطية (كم)", required=False, min_value=1, max_value=500,
    )
    status = forms.ChoiceField(
        label="حالة النشر", choices=PUBLISH_CHOICES, initial="draft",
    )

    def __init__(self, *args, provider, instance=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.provider = provider
        self.instance = instance
        self.details = {}

        queryset = Category.objects.filter(is_active=True)
        if instance is not None:
            queryset = Category.objects.filter(
                Q(is_active=True) | Q(pk=instance.category_id)
            )
        self.fields["category"].queryset = queryset
        self._categories = list(queryset)

        # حقول كل فئة تُبنى من fields_schema المخزّن في القاعدة.
        self._dynamic = {}
        for category in self._categories:
            for spec in category.fields_schema:
                key = f"{category.slug}__{spec['name']}"
                self.fields[key] = build_spec_field(spec)
                self._dynamic[key] = (category.slug, spec["name"])

        for field in self.fields.values():
            is_check = isinstance(field.widget, forms.CheckboxInput)
            field.widget.attrs.setdefault("class", "pv-check" if is_check else "pv-input")

        if instance is not None and not self.is_bound:
            self._load_initial()

    def _load_initial(self):
        inst = self.instance
        self.initial.update({
            "name": inst.name,
            "category": inst.category,
            "description": inst.description,
            "base_price": inst.base_price,
            "pricing_unit": inst.pricing_unit,
            "features": "\n".join(inst.features or []),
            "booking_terms": inst.booking_terms,
            "cancellation_terms": inst.cancellation_terms,
            "city": inst.city,
            "address": inst.address,
            "coverage_radius_km": inst.coverage_radius_km,
            "latitude": inst.latitude,
            "longitude": inst.longitude,
            "capacity": inst.capacity,
            "status": inst.status if inst.status in ("draft", "published") else "draft",
        })
        for key, (slug, name) in self._dynamic.items():
            if slug == inst.category.slug and name in (inst.details or {}):
                self.initial[key] = inst.details[name]

    @property
    def category_sections(self):
        return [
            {
                "slug": category.slug,
                "label": category.name,
                "fields": [
                    self[f"{category.slug}__{spec['name']}"]
                    for spec in category.fields_schema
                ],
            }
            for category in self._categories
            if category.fields_schema
        ]

    def clean_images(self):
        images = self.cleaned_data.get("images") or []
        existing = self.instance.images.count() if self.instance is not None else 0
        if existing + len(images) > MAX_IMAGES_PER_SERVICE:
            raise forms.ValidationError(
                f"الحد الأقصى {MAX_IMAGES_PER_SERVICE} صور للخدمة الواحدة."
            )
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
        if any(len(line) > MAX_FEATURE_LENGTH for line in lines):
            raise forms.ValidationError(
                f"الميزة الواحدة يجب ألا تتجاوز {MAX_FEATURE_LENGTH} حرفاً."
            )
        return lines

    def clean(self):
        cleaned = super().clean()
        category = cleaned.get("category")

        # حقول الفئات الأخرى تُتجاهل بالكامل، حتى أخطاؤها.
        for key, (slug, _name) in self._dynamic.items():
            if category is None or slug != category.slug:
                self._errors.pop(key, None)
                cleaned.pop(key, None)

        details = {}
        if category is not None:
            for spec in category.fields_schema:
                value = cleaned.get(f"{category.slug}__{spec['name']}")
                if isinstance(value, Decimal):
                    value = float(value)
                if isinstance(value, str):
                    value = value.strip()
                if value is None or value == "":
                    continue
                details[spec["name"]] = value

        publishing = cleaned.get("status") == Service.Status.PUBLISHED
        if publishing:
            if not self.provider.is_approved:
                self.add_error(
                    "status",
                    "لا يمكن نشر الخدمة قبل اعتماد حسابك. احفظها كمسودة.",
                )
            if category is not None:
                for spec in category.fields_schema:
                    key = f"{category.slug}__{spec['name']}"
                    if (
                        spec.get("required")
                        and spec["name"] not in details
                        and key not in self._errors
                    ):
                        self.add_error(key, "هذا الحقل مطلوب لنشر الخدمة.")

        name = cleaned.get("name")
        if name:
            clash = Service.objects.filter(provider=self.provider, name=name)
            if self.instance is not None:
                clash = clash.exclude(pk=self.instance.pk)
            if clash.exists():
                self.add_error("name", "لديك خدمة بنفس هذا الاسم.")

        link = cleaned.get("maps_link")
        if link and "maps_link" not in self._errors:
            try:
                point = coordinates_from_link(link)
            except MapsLinkError as error:
                self.add_error("maps_link", error.message)
            else:
                cleaned["latitude"], cleaned["longitude"] = point
                self._errors.pop("latitude", None)
                self._errors.pop("longitude", None)

        lat, lng = cleaned.get("latitude"), cleaned.get("longitude")
        if "latitude" not in self._errors and "longitude" not in self._errors:
            if (lat is None) != (lng is None):
                self.add_error(
                    "longitude" if lng is None else "latitude",
                    "\u0623\u062f\u062e\u0644 \u062e\u0637 \u0627\u0644\u0639\u0631\u0636 \u0648\u062e\u0637 \u0627\u0644\u0637\u0648\u0644 \u0645\u0639\u0627\u064b.",
                )

        if "capacity" not in self._errors:
            slug = category.slug if category is not None else ""
            try:
                cleaned["capacity"] = resolve_capacity(
                    capacity=cleaned.get("capacity"),
                    max_guests=details.get("max_guests"),
                    required=publishing and slug in CAPACITY_REQUIRED_SLUGS,
                )
            except ValidationError as error:
                for field, messages in error.message_dict.items():
                    key = "capacity" if field == "capacity" else f"{slug}__max_guests"
                    if key in self.fields:
                        self.add_error(key, messages)

        self.details = details
        return cleaned

    def save(self):
        data = self.cleaned_data
        service = self.instance or Service(provider=self.provider)
        service.category = data["category"]
        service.name = data["name"]
        service.description = data["description"]
        service.base_price = data["base_price"]
        service.pricing_unit = data["pricing_unit"]
        service.city = data.get("city", "")
        service.address = data.get("address", "")
        service.coverage_radius_km = data.get("coverage_radius_km")
        service.latitude = data.get("latitude")
        service.longitude = data.get("longitude")
        service.capacity = data.get("capacity")
        service.features = data.get("features", [])
        service.booking_terms = data.get("booking_terms", "")
        service.cancellation_terms = data.get("cancellation_terms", "")
        service.status = data["status"]
        service.details = self.details

        # Provider-owned fields only.
        # Never overwrite administrative moderation fields.

        if service._state.adding:

            service.save()

        else:

            service.save(
                update_fields=[
                    "category",
                    "name",
                    "description",
                    "base_price",
                    "pricing_unit",
                    "city",
                    "address",
                    "coverage_radius_km",
                    "latitude",
                    "longitude",
                    "capacity",
                    "features",
                    "booking_terms",
                    "cancellation_terms",
                    "status",
                    "details",
                    "updated_at",
                ],
            )

        has_cover = service.images.filter(is_cover=True).exists()
        for image in data.get("images") or []:
            ServiceImage.objects.create(
                service=service,
                image=image,
                alt_text=service.name[:150],
                is_cover=not has_cover,
            )
            has_cover = True
        return service
