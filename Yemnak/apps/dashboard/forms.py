from django import forms
from django.contrib.auth import get_user_model


User = get_user_model()


class UserEditForm(forms.ModelForm):

    class Meta:
        model = User

        fields = (
            "first_name",
            "last_name",
            "username",
            "email",
        )

        labels = {
            "first_name": "الاسم الأول",
            "last_name": "اسم العائلة",
            "username": "اسم المستخدم",
            "email": "البريد الإلكتروني",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["email"].required = True

        for field in self.fields.values():
            field.widget.attrs["class"] = "admin-input"

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()

        exists = User.objects.filter(
            email__iexact=email
        ).exclude(
            pk=self.instance.pk
        ).exists()

        if exists:
            raise forms.ValidationError(
                "البريد الإلكتروني مستخدم بالفعل."
            )

        return email