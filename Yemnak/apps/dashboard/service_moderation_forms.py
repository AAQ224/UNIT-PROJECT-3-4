
from django import forms

from .service_moderation import MAX_REASON_LENGTH


# ==========================================
# SERVICE MODERATION FORM
# ==========================================

class ServiceModerationForm(forms.Form):

    reason = forms.CharField(

        label="سبب القرار الرقابي",

        required=True,

        strip=True,

        min_length=1,

        max_length=MAX_REASON_LENGTH,

        widget=forms.Textarea(
            attrs={
                "class": "admin-input",
                "rows": 4,
                "maxlength": MAX_REASON_LENGTH,
                "placeholder": "اكتب سبب القرار الرقابي...",
                "autocomplete": "off",
            },
        ),

        error_messages={
            "required": "سبب القرار الرقابي إلزامي.",
            "max_length": (
                f"سبب القرار لا يتجاوز "
                f"{MAX_REASON_LENGTH} حرفاً."
            ),
        },

    )

    decision_token = forms.CharField(

        required=True,

        max_length=4096,

        strip=True,

        widget=forms.HiddenInput(),

        error_messages={
            "required": (
                "رمز تأكيد القرار مفقود. "
                "حدّث الصفحة وأعد المحاولة."
            ),
            "max_length": "رمز تأكيد القرار غير صالح.",
        },

    )

    confirmation = forms.BooleanField(

        label="أؤكد تنفيذ القرار الرقابي",

        required=True,

        widget=forms.CheckboxInput(
            attrs={
                "class": "admin-checkbox",
            },
        ),

        error_messages={
            "required": (
                "يجب تأكيد القرار قبل التنفيذ."
            ),
        },

    )

    def clean_reason(self):

        reason = self.cleaned_data["reason"].strip()

        if not reason:

            raise forms.ValidationError(
                "سبب القرار الرقابي إلزامي."
            )

        if "\x00" in reason:

            raise forms.ValidationError(
                "سبب القرار يحتوي على محارف غير صالحة."
            )

        return reason
