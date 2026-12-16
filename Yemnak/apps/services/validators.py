import re

from django.core.exceptions import ValidationError

ALLOWED_KINDS = {"int", "decimal", "text", "bool"}
NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")


def validate_fields_schema(value):
    """مخطط حقول الفئة: قائمة من {name, label, kind, required?, help?}."""
    if not isinstance(value, list):
        raise ValidationError("المخطط يجب أن يكون قائمة حقول.")

    seen = set()
    for index, field in enumerate(value, start=1):
        if not isinstance(field, dict):
            raise ValidationError(f"الحقل رقم {index} يجب أن يكون كائناً.")

        name = field.get("name")
        if not isinstance(name, str) or not NAME_RE.match(name):
            raise ValidationError(
                f"اسم الحقل رقم {index} غير صالح (حروف إنجليزية صغيرة وأرقام و_)."
            )
        if name in seen:
            raise ValidationError(f"اسم الحقل «{name}» مكرر.")
        seen.add(name)

        label = field.get("label")
        if not isinstance(label, str) or not label.strip():
            raise ValidationError(f"الحقل «{name}» يحتاج عنواناً (label).")

        if field.get("kind") not in ALLOWED_KINDS:
            raise ValidationError(
                f"نوع الحقل «{name}» غير مدعوم. المدعوم: {', '.join(sorted(ALLOWED_KINDS))}."
            )

        if "required" in field and not isinstance(field["required"], bool):
            raise ValidationError(f"قيمة required للحقل «{name}» يجب أن تكون true أو false.")
