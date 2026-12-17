from django import forms


class ReviewForm(forms.Form):
    RATING_CHOICES = [
        (5, "5 - ممتاز"),
        (4, "4 - جيد جدًا"),
        (3, "3 - جيد"),
        (2, "2 - مقبول"),
        (1, "1 - سيئ"),
    ]

    rating = forms.TypedChoiceField(
        label="التقييم",
        choices=RATING_CHOICES,
        coerce=int,
        widget=forms.RadioSelect,
        error_messages={"required": "اختر تقييمًا من 1 إلى 5."},
    )
    comment = forms.CharField(
        label="تعليقك (اختياري)",
        required=False,
        max_length=1000,
        widget=forms.Textarea(attrs={"rows": 4}),
    )