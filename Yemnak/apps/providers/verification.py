from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.notifications.domain_events import notify_provider_submitted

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
)


# Changing these fields sends verification back to pending (contract 12.2).
MATERIAL_FIELDS = frozenset({
    "business_name", "phone", "public_email", "instagram", "x_url",
    "website", "city", "address", "latitude", "longitude",
})


def reset_verification_if_material(provider, changed_fields):
    """Reset to pending and clear submitted_at if a material field changed.

    Modifies the object only (no save). Returns True when a reset happened.
    """
    if not MATERIAL_FIELDS.intersection(changed_fields):
        return False
    if get_verification_state(provider) == DRAFT:
        return False
    provider.verification_status = Verification.PENDING
    provider.verification_submitted_at = None
    return True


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

    latitude, longitude = provider.latitude, provider.longitude
    if (latitude is None) != (longitude is None):
        errors.append("أدخل خط العرض وخط الطول معاً.")
    if latitude is not None and not -90 <= latitude <= 90:
        errors.append("خط العرض: القيمة خارج النطاق المسموح.")
    if longitude is not None and not -180 <= longitude <= 180:
        errors.append("خط الطول: القيمة خارج النطاق المسموح.")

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
