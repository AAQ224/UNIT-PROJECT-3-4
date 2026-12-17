import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.notifications.domain_events import (
    notify_provider_submitted,
    notify_provider_verification_changed,
)

from .forms import BusinessProfileForm
from .models import ProviderProfile

Verification = ProviderProfile.Verification

DRAFT = "draft"
SUBMITTED = "submitted"
APPROVED = "approved"
REJECTED = "rejected"

# حقول البيانات التي يتحقق منها التقديم (الشعار والغلاف اختياريان).
DATA_FIELDS = (
    "business_name", "description", "city", "address", "coverage_radius_km",
    "phone", "public_email", "instagram", "x_url", "website",
    "latitude", "longitude",
)


# Changing these fields sends verification back to pending (contract 12.2).
MATERIAL_FIELDS = (
    "business_name", "phone", "public_email", "instagram", "x_url",
    "website", "city", "address", "latitude", "longitude",
)
COORD_STEP = Decimal("0.000001")
MAX_RESET_ATTEMPTS = 3


def _norm_text(value):
    return " ".join(str(value or "").split())


def _norm_email(value):
    return str(value or "").strip().lower()


def _norm_phone(value):
    phone = re.sub(r"[\s-]", "", str(value or ""))
    if phone.startswith("+966"):
        phone = "0" + phone[4:]
    return phone


def _norm_url(value):
    value = str(value or "").strip()
    if not value:
        return ""
    parts = urlparse(value)
    host = (parts.hostname or "").lower()
    query = f"?{parts.query}" if parts.query else ""
    return f"{parts.scheme.lower()}://{host}{parts.path.rstrip('/')}{query}"


def _norm_decimal(value):
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value)).quantize(COORD_STEP)
    except InvalidOperation:
        return str(value)


_NORMALIZERS = {
    "business_name": _norm_text,
    "phone": _norm_phone,
    "public_email": _norm_email,
    "instagram": _norm_url,
    "x_url": _norm_url,
    "website": _norm_url,
    "city": _norm_text,
    "address": _norm_text,
    "latitude": _norm_decimal,
    "longitude": _norm_decimal,
}


def material_snapshot(profile):
    """Normalized values of the material fields, used to detect real changes."""
    return {
        name: _NORMALIZERS[name](getattr(profile, name)) for name in MATERIAL_FIELDS
    }


def get_verification_state(provider):
    """draft: مسودة، submitted: مقدّم وينتظر القرار، approved، rejected."""
    if provider.verification_status == Verification.APPROVED:
        return APPROVED
    if provider.verification_status == Verification.REJECTED:
        return REJECTED
    if provider.verification_submitted_at is not None:
        return SUBMITTED
    return DRAFT


def _validate_for_submission(provider):
    errors = []

    form = BusinessProfileForm({name: getattr(provider, name) for name in DATA_FIELDS})
    if not form.is_valid():
        for field, field_errors in form.errors.items():
            label = form.fields[field].label if field in form.fields else ""
            for message in field_errors:
                errors.append(f"{label}: {message}" if label else message)

    if errors:
        raise ValidationError(errors)


def submit_provider_for_verification(*, actor, provider):
    """تقديم صريح للاعتماد من المزوّد المالك، مع إشعار الإدارة مرة واحدة."""
    if (
        actor is None
        or not getattr(actor, "is_authenticated", False)
        or actor.pk != provider.user_id
        or not actor.is_provider
    ):
        raise PermissionDenied

    with transaction.atomic():
        current = ProviderProfile.objects.get(pk=provider.pk)
        state = get_verification_state(current)

        if state == APPROVED:
            raise ValidationError("ملفك معتمد بالفعل ولا يحتاج إلى تقديم.")
        if state == SUBMITTED:
            return current  # نفس النسخة المعلّقة: لا يتغير التوقيت ولا يتكرر الإشعار.

        _validate_for_submission(current)

        now = timezone.now()
        updated = ProviderProfile.objects.filter(
            pk=current.pk,
            verification_status=current.verification_status,
            verification_submitted_at=current.verification_submitted_at,
        ).update(
            verification_status=Verification.PENDING,
            verification_submitted_at=now,
            updated_at=now,
        )
        if not updated:
            current = ProviderProfile.objects.get(pk=current.pk)
            if get_verification_state(current) == SUBMITTED:
                return current
            raise ValidationError("تغيّرت حالة ملفك أثناء التقديم. أعد المحاولة.")

        current.refresh_from_db()
        notify_provider_submitted(current, str(uuid4()))
    return current


def _reset_after_material_change(pk):
    """Compare-and-swap reset: only changes the row if its state is unchanged."""
    for _ in range(MAX_RESET_ATTEMPTS):
        current = ProviderProfile.objects.get(pk=pk)
        if get_verification_state(current) == DRAFT:
            return False
        updated = ProviderProfile.objects.filter(
            pk=pk,
            verification_status=current.verification_status,
            verification_submitted_at=current.verification_submitted_at,
        ).update(
            verification_status=Verification.PENDING,
            verification_submitted_at=None,
            rejection_reason="",
            updated_at=timezone.now(),
        )
        if updated:
            current.refresh_from_db()
            # Automatic action: no admin as sender (not saved, in memory only).
            current.verification_updated_by = None
            notify_provider_verification_changed(current, str(uuid4()))
            return True
    raise ValidationError("\u062a\u063a\u064a\u0651\u0631\u062a \u062d\u0627\u0644\u0629 \u0645\u0644\u0641\u0643 \u0623\u062b\u0646\u0627\u0621 \u0627\u0644\u062d\u0641\u0638. \u0623\u0639\u062f \u0627\u0644\u0645\u062d\u0627\u0648\u0644\u0629.")


def save_profile(*, actor, form, before):
    """Save the profile form atomically. Returns (profile, reset).

    Only form fields are written, so admin decisions are never overwritten.
    A real (normalized) change to a material field sends the profile back to
    pending and notifies the provider, all inside one transaction.
    """
    with transaction.atomic():
        profile = form.save(commit=False)
        if profile.pk is None:
            profile.user = actor
            profile.save()
            return profile, False
        profile.save(update_fields=[*form.changed_data, "updated_at"])
        if before is None or material_snapshot(profile) == before:
            return profile, False
        return profile, _reset_after_material_change(profile.pk)
