import re
from urllib.parse import urlparse

from django import forms
from django.core.validators import FileExtensionValidator

CITIES = [
    "الرياض", "جدة", "مكة المكرمة", "المدينة المنورة", "الدمام", "الخبر",
    "الظهران", "الطائف", "أبها", "خميس مشيط", "تبوك", "بريدة", "حائل",
    "جازان", "نجران", "الجبيل", "ينبع", "الباحة",
]

MAX_IMAGE_MB = 2
PHONE_RE = re.compile(r"^(05\d{8}|\+9665\d{8})$")


def validate_image_size(file):
    if file.size > MAX_IMAGE_MB * 1024 * 1024:
        raise forms.ValidationError(
            f"حجم الصورة يجب ألا يتجاوز {MAX_IMAGE_MB} ميجابايت."
        )


def image_field(label):
    return forms.ImageField(
        label=label,
        required=False,
        validators=[
            FileExtensionValidator(["jpg", "jpeg", "png", "webp"]),
            validate_image_size,
        ],
        widget=forms.ClearableFileInput(attrs={"accept": "image/*"}),
    )


class BusinessProfileForm(forms.Form):
    business_name = forms.CharField(label="اسم النشاط التجاري", max_length=120)
    description = forms.CharField(
        label="وصف النشاط",
        max_length=1000,
        widget=forms.Textarea(attrs={"rows": 5}),
    )
    logo = image_field("الشعار")
    cover = image_field("صورة الغلاف")

    city = forms.ChoiceField(
        label="المدينة",
        choices=[("", "اختر المدينة")] + [(c, c) for c in CITIES],
    )
    address = forms.CharField(label="عنوان النشاط", max_length=255)
    coverage_radius_km = forms.IntegerField(
        label="نطاق التغطية (كم)",
        min_value=1,
        max_value=500,
        help_text="المسافة التي تخدمها من موقعك.",
    )

    phone = forms.CharField(
        label="رقم التواصل",
        max_length=15,
        help_text="مثال: 0512345678",
    )
    public_email = forms.EmailField(label="البريد العام", required=False)

    instagram = forms.URLField(label="إنستغرام", required=False)
    x_url = forms.URLField(label="منصة X", required=False)
    website = forms.URLField(label="الموقع الإلكتروني", required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "pv-input")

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
