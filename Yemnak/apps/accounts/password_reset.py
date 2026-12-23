"""Password reset using Django's tokens and Yemnak's existing email transport."""
import hashlib
import logging

from django.contrib.auth import views
from django.contrib.auth.forms import PasswordResetForm, SetPasswordForm
from django.core.cache import cache
from django.urls import reverse, reverse_lazy

from apps.notifications import email_delivery

logger = logging.getLogger(__name__)


class YemnakPasswordResetForm(PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].label = "البريد الإلكتروني"
        self.fields["email"].widget.attrs.update(
            {"class": "auth-input", "autocomplete": "email",
             "placeholder": "example@gmail.com"}
        )

    def save(self, *args, **kwargs):
        # Limit repeated sends to the same address without revealing account existence.
        digest = hashlib.sha256(
            self.cleaned_data["email"].strip().casefold().encode("utf-8")
        ).hexdigest()
        if cache.add("password-reset:" + digest, True, timeout=60):
            return super().save(*args, **kwargs)

    def send_mail(self, subject_template_name, email_template_name, context,
                  from_email, to_email, html_email_template_name=None):
        path = reverse("accounts:password_reset_confirm", kwargs={
            "uidb64": context["uid"], "token": context["token"],
        })
        try:
            # Uses the configured Gmail API (or SMTP in local development).
            # Do not route through notification toggles or the console mailer.
            if not email_delivery._absolute_url(path):
                raise email_delivery.EmailDeliveryError("Invalid public base URL")
            email_delivery._deliver(
                recipient=to_email,
                title="استعادة كلمة المرور",
                message=(
                    "وصلنا طلب لإعادة تعيين كلمة مرور حسابك في يمناك. "
                    "استخدم الرابط أدناه خلال 30 دقيقة. "
                    "إذا لم تطلب ذلك، تجاهل هذه الرسالة."
                ),
                kind="أمان الحساب",
                target_url=path,
                target_label="تعيين كلمة مرور جديدة",
            )
        except email_delivery.EmailDeliveryError:
            # No recipient, reset token or provider credentials in logs.
            logger.warning("Password reset email delivery failed.")


class YemnakSetPasswordForm(SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({"class": "auth-input", "autocomplete": "new-password"})


class PasswordResetView(views.PasswordResetView):
    form_class = YemnakPasswordResetForm
    template_name = "accounts/password_reset.html"
    success_url = reverse_lazy("accounts:password_reset_done")


class PasswordResetDoneView(views.PasswordResetDoneView):
    template_name = "accounts/password_reset_done.html"


class PasswordResetConfirmView(views.PasswordResetConfirmView):
    form_class = YemnakSetPasswordForm
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password_reset_complete")


class PasswordResetCompleteView(views.PasswordResetCompleteView):
    template_name = "accounts/password_reset_complete.html"
