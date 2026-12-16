import re
from urllib.parse import urlparse

from django import forms
from django.core.validators import FileExtensionValidator

from .models import ProviderProfile

CITIES = [
    "الرياض", "جدة", "مكة المكرمة", "المدينة المنورة", "الدمام", "الخبر",
    "الظهران", "الطائف", "أبها", "خميس مشيط", "تبوك", "بريدة", "حائل",
    "جازان", "نجران", "الجبيل", "ينبع", "الباحة",
]

MAX_IMAGE_MB = 2
ALLOWED_IMAGE_EXTENSIONS = ["jpg", "jpeg", "png", "webp"]
PHONE_RE = re.compile(r"^(05\d{8}|\+9665\d{8})$")

# حقول يجعلها الفورم مطلوبة (الموديل يسمح بتركها فاضية للمسودات).
REQUIRED_FIELDS = (
    "business_name", "description", "city",
    "address", "coverage_radius_km", "phone",
)


def validate_image_size(file):
    if file.size > MAX_IMAGE_MB * 1024 * 1024:
        raise forms.ValidationError(
            f"حجم الصورة يجب ألا يتجاوز {MAX_IMAGE_MB} ميجابايت."
        )


class BusinessProfileForm(forms.ModelForm):
    city = forms.ChoiceField(
        label="المدينة",
        choices=[("", "اختر المدينة")] + [(c, c) for c in CITIES],
    )

    class Meta:
        model = ProviderProfile
        # status و verification_status و user ليست هنا عمداً:
        # لا يستطيع المزوّد تغييرها حتى لو أرسل POST معدّل.
        fields = [
            "business_name", "description", "logo", "cover",
            "city", "address", "coverage_radius_km",
            "latitude", "longitude",
            "phone", "public_email", "instagram", "x_url", "website",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 5}),
            "latitude": forms.NumberInput(attrs={"step": "any", "min": "-90", "max": "90"}),
            "longitude": forms.NumberInput(attrs={"step": "any", "min": "-180", "max": "180"}),
        }
        help_texts = {
            "coverage_radius_km": "المسافة التي تخدمها من موقعك.",
            "phone": "مثال: 0512345678",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in REQUIRED_FIELDS:
            self.fields[name].required = True
        for name in ("logo", "cover"):
            field = self.fields[name]
            field.validators = [
                *field.validators,
                FileExtensionValidator(
                    ALLOWED_IMAGE_EXTENSIONS,
                    message="امتداد الصورة غير مسموح (المسموح: jpg, jpeg, png, webp).",
                ),
                validate_image_size,
            ]
            field.widget.attrs["accept"] = "image/*"
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "pv-input")

    def clean(self):
        cleaned = super().clean()
        lat, lng = cleaned.get("latitude"), cleaned.get("longitude")
        has_error = "latitude" in self.errors or "longitude" in self.errors
        if not has_error and (lat is None) != (lng is None):
            self.add_error(
                "longitude" if lng is None else "latitude",
                "\u0623\u062f\u062e\u0644 \u062e\u0637 \u0627\u0644\u0639\u0631\u0636 \u0648\u062e\u0637 \u0627\u0644\u0637\u0648\u0644 \u0645\u0639\u0627\u064b.",
            )
        return cleaned

    def clean_phone(self):
        phone = re.sub(r"[\s-]", "", self.cleaned_data["phone"])
        if not PHONE_RE.match(phone):
            raise forms.ValidationError(
                "أدخل رقم جوال سعودي صحيح (05xxxxxxxx أو +9665xxxxxxxx)."
            )
        return phone

    def _check_host(self, value, hosts, label):
        if value:
            host = (urlparse(value).hostname or "").lower()
            if not any(host == h or host.endswith("." + h) for h in hosts):
                raise forms.ValidationError(f"الرابط يجب أن يكون رابط {label}.")
        return value

    def clean_instagram(self):
        return self._check_host(
            self.cleaned_data["instagram"], ["instagram.com"], "إنستغرام"
        )

    def clean_x_url(self):
        return self._check_host(
            self.cleaned_data["x_url"], ["x.com", "twitter.com"], "منصة X"
        )
