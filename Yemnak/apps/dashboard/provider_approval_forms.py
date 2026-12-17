
from django import forms
from django.core.exceptions import ValidationError

from .provider_services import (
    MAX_REASON_LENGTH,
    normalize_decision_reason,
)


# ==========================================
# BASE ADMIN DECISION FORM
# ==========================================

class BaseProviderDecisionForm(forms.Form):

    review_token = forms.CharField(
        required=True,
        max_length=2048,
        widget=forms.HiddenInput(),
        error_messages={
            "required": (
                "رمز المراجعة مطلوب. "
                "يرجى إعادة تحميل الصفحة."
            ),
            "max_length": (
                "رمز المراجعة غير صالح."
            ),
        },
    )


# ==========================================
# DECISIONS WITHOUT REASON
# ==========================================

class ProviderApproveForm(BaseProviderDecisionForm):

    pass


class ProviderReactivateForm(BaseProviderDecisionForm):

    pass


# ==========================================
# DECISIONS WITH REQUIRED REASON
# ==========================================

class ProviderReasonDecisionForm(BaseProviderDecisionForm):

    reason = forms.CharField(

        label="سبب الإجراء",

        required=True,

        strip=True,

        max_length=MAX_REASON_LENGTH,

        widget=forms.Textarea(
            attrs={
                "class": "review-decision-input",
                "rows": 5,
                "maxlength": MAX_REASON_LENGTH,
                "placeholder": "اكتب سبب اتخاذ هذا القرار...",
            },
        ),

        error_messages={
            "required": "يجب إدخال سبب الإجراء.",
            "max_length": (
                f"يجب ألا يتجاوز السبب "
                f"{MAX_REASON_LENGTH} حرف."
            ),
        },

    )

    def clean_reason(self):

        reason = self.cleaned_data["reason"]

        try:

            return normalize_decision_reason(
                reason,
            )

        except ValidationError as error:

            raise forms.ValidationError(
                error.messages,
            )


# ==========================================
# REJECT PROVIDER
# ==========================================

class ProviderRejectForm(ProviderReasonDecisionForm):

    def __init__(self, *args, **kwargs):

        super().__init__(*args, **kwargs)

        self.fields["reason"].label = (
            "سبب رفض الاعتماد"
        )

        self.fields["reason"].widget.attrs[
            "placeholder"
        ] = (
            "وضح البيانات التي تحتاج إلى تصحيح "
            "قبل إعادة تقديم الطلب..."
        )


# ==========================================
# SUSPEND PROVIDER
# ==========================================

class ProviderSuspendForm(ProviderReasonDecisionForm):

    def __init__(self, *args, **kwargs):

        super().__init__(*args, **kwargs)

        self.fields["reason"].label = (
            "سبب تعليق المزود"
        )

        self.fields["reason"].widget.attrs[
            "placeholder"
        ] = (
            "وضح سبب تعليق نشاط مزود الخدمة..."
        )


# ==========================================
# REQUEST REVERIFICATION
# ==========================================

class ProviderReverificationForm(ProviderReasonDecisionForm):

    def __init__(self, *args, **kwargs):

        super().__init__(*args, **kwargs)

        self.fields["reason"].label = (
            "سبب طلب إعادة الاعتماد"
        )

        self.fields["reason"].widget.attrs[
            "placeholder"
        ] = (
            "وضح سبب الحاجة إلى مراجعة "
            "واعتماد الملف التجاري مرة أخرى..."
        )
