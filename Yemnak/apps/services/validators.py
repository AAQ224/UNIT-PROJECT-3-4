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


MAX_FEATURES = 10
MAX_FEATURE_LENGTH = 80
MAX_TEXT_DETAIL = 300


def validate_features(value):
    if not isinstance(value, list):
        raise ValidationError("المميزات يجب أن تكون قائمة.")
    if len(value) > MAX_FEATURES:
        raise ValidationError(f"الحد الأقصى {MAX_FEATURES} مميزات.")
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ValidationError("كل ميزة يجب أن تكون نصاً غير فارغ.")
        if len(item) > MAX_FEATURE_LENGTH:
            raise ValidationError(
                f"الميزة الواحدة يجب ألا تتجاوز {MAX_FEATURE_LENGTH} حرفاً."
            )


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_details(schema, details, require_complete=False):
    """يتحقق من حقول الخدمة الخاصة بالفئة حسب fields_schema (على مستوى الخادم)."""
    if not isinstance(details, dict):
        raise ValidationError("تفاصيل الخدمة يجب أن تكون كائناً.")

    fields = {field["name"]: field for field in schema}
    messages = []

    for key in details:
        if key not in fields:
            messages.append(f"الحقل «{key}» غير معرّف في هذه الفئة.")

    for name, field in fields.items():
        value = details.get(name)
        if value is None or value == "":
            if require_complete and field.get("required"):
                messages.append(f"«{field['label']}» مطلوب.")
            continue

        kind = field["kind"]
        if kind == "int":
            ok = isinstance(value, int) and not isinstance(value, bool) and value >= 1
        elif kind == "decimal":
            ok = _is_number(value) and value > 0
        elif kind == "bool":
            ok = isinstance(value, bool)
        else:
            ok = isinstance(value, str) and len(value) <= MAX_TEXT_DETAIL
        if not ok:
            messages.append(f"قيمة «{field['label']}» غير صالحة.")

    if messages:
        raise ValidationError(messages)
