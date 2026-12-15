from django import forms
from django.contrib.auth import get_user_model
from apps.notifications.models import Notification, NotificationBroadcast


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

# ==========================================
# NOTIFICATION BROADCAST FORM
# ==========================================

class NotificationBroadcastForm(forms.Form):

    audience = forms.ChoiceField(
        label="الفئة المستهدفة",
        choices=NotificationBroadcast.Audience.choices,
        initial=NotificationBroadcast.Audience.ALL,
        widget=forms.RadioSelect(),
    )

    target_users = forms.ModelMultipleChoiceField(
        label="المستخدمون المستهدفون",
        queryset=get_user_model().objects.none(),
        required=False,
        widget=forms.MultipleHiddenInput(),
    )

    notification_type = forms.ChoiceField(
        label="نوع الإشعار",
        choices=Notification.Type.choices,
        initial=Notification.Type.GENERAL,
        widget=forms.Select(
            attrs={
                "class": "admin-input",
            }
        ),
    )

    title = forms.CharField(
        label="عنوان الإشعار",
        max_length=150,
        widget=forms.TextInput(
            attrs={
                "class": "admin-input",
                "placeholder": "أدخل عنوان الإشعار",
            }
        ),
    )

    message = forms.CharField(
        label="محتوى الإشعار",
        max_length=2000,
        widget=forms.Textarea(
            attrs={
                "class": "admin-input",
                "placeholder": "اكتب محتوى الإشعار هنا...",
                "rows": 6,
            }
        ),
    )

    def __init__(self, *args, **kwargs):

        super().__init__(*args, **kwargs)

        User = get_user_model()

        eligible_users = User.objects.filter(
            is_active=True,
            is_superuser=False,
            is_staff=False,
            role__in=["customer", "provider"],
        )

        self.fields["target_users"].queryset = (
            eligible_users
        )

        self.selected_users = []

        if self.is_bound:

            user_ids = self.data.getlist(
                "target_users"
            )

            valid_ids = [
                int(user_id)
                for user_id in user_ids
                if user_id.isascii()
                and user_id.isdigit()
                and len(user_id) <= 18
            ]

            selected_users = eligible_users.filter(
                pk__in=valid_ids
            ).order_by("username")

            self.selected_users = [
                {
                    "id": str(user.pk),
                    "name": (
                        user.get_full_name()
                        or user.username
                    ),
                    "username": user.username,
                    "email": user.email,
                    "role": user.role,
                    "role_label": user.get_role_display(),
                }
                for user in selected_users
            ]

    def clean(self):

        cleaned_data = super().clean()

        audience = cleaned_data.get("audience")

        target_users = cleaned_data.get(
            "target_users"
        )

        if (
            audience == NotificationBroadcast.Audience.INDIVIDUAL
            and not target_users
        ):

            self.add_error(
                "target_users",
                "يجب اختيار مستخدم واحد على الأقل.",
            )

        if audience != NotificationBroadcast.Audience.INDIVIDUAL:

            cleaned_data["target_users"] = (
                self.fields["target_users"].queryset.none()
            )

        return cleaned_data