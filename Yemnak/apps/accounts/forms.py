from django import forms
from django.contrib.auth.forms import (
    UserCreationForm,
    AuthenticationForm,
)

from .models import User


class RegisterForm(UserCreationForm):

    first_name = forms.CharField(
        label="الاسم الأول",
        max_length=150,
        required=True,
    )

    last_name = forms.CharField(
        label="اسم العائلة",
        max_length=150,
        required=True,
    )

    email = forms.EmailField(
        label="البريد الإلكتروني",
        required=True,
    )

    role = forms.ChoiceField(
        label="نوع الحساب",
        choices=User.Role.choices,
        widget=forms.RadioSelect,
    )

    class Meta:
        model = User

        fields = (
            "first_name",
            "last_name",
            "username",
            "email",
            "role",
            "password1",
            "password2",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["username"].label = "اسم المستخدم"
        self.fields["password1"].label = "كلمة المرور"
        self.fields["password2"].label = "تأكيد كلمة المرور"

        for name, field in self.fields.items():
            if name != "role":
                field.widget.attrs["class"] = "auth-input"

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()

        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "البريد الإلكتروني مستخدم بالفعل."
            )

        return email


class LoginForm(AuthenticationForm):

    username = forms.CharField(
        label="اسم المستخدم",
        widget=forms.TextInput(
            attrs={
                "class": "auth-input",
                "placeholder": "أدخل اسم المستخدم",
                "autocomplete": "username",
            }
        ),
    )

    password = forms.CharField(
        label="كلمة المرور",
        widget=forms.PasswordInput(
            attrs={
                "class": "auth-input",
                "placeholder": "أدخل كلمة المرور",
                "autocomplete": "current-password",
            }
        ),
    )

    error_messages = {
        "invalid_login": "اسم المستخدم أو كلمة المرور غير صحيحة.",
        "inactive": "هذا الحساب غير نشط.",
    }