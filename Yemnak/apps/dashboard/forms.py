
import json
import re

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from apps.notifications.models import (
    Notification,
    NotificationBroadcast,
)

from apps.services.models import Category, Service

from apps.services.validators import (
    validate_fields_schema,
    validate_details,
)


User = get_user_model()


# ==========================================
# USER EDIT FORM
# ==========================================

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
            email__iexact=email,
        ).exclude(
            pk=self.instance.pk,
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
        queryset=User.objects.none(),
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
                pk__in=valid_ids,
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


# ==========================================
# CATEGORY FORM
# ==========================================

class CategoryForm(forms.ModelForm):

    class Meta:

        model = Category

        fields = (
            "name",
            "slug",
            "description",
            "icon",
            "order",
            "is_active",
        )

        labels = {
            "name": "اسم التصنيف",
            "slug": "المعرف البرمجي",
            "description": "وصف التصنيف",
            "icon": "الأيقونة",
            "order": "ترتيب العرض",
            "is_active": "تصنيف مفعل",
        }

        widgets = {

            "name": forms.TextInput(
                attrs={
                    "class": "admin-input",
                    "placeholder": "مثال: قاعات الأفراح",
                    "maxlength": 100,
                }
            ),

            "slug": forms.TextInput(
                attrs={
                    "class": "admin-input",
                    "placeholder": "wedding-halls",
                    "dir": "ltr",
                    "maxlength": 60,
                }
            ),

            "description": forms.Textarea(
                attrs={
                    "class": "admin-input",
                    "placeholder": "أدخل وصف التصنيف...",
                    "rows": 4,
                }
            ),

            "icon": forms.TextInput(
                attrs={
                    "class": "admin-input",
                    "placeholder": "bi-grid",
                    "dir": "ltr",
                }
            ),

            "order": forms.NumberInput(
                attrs={
                    "class": "admin-input",
                    "min": 0,
                    "max": 32767,
                }
            ),

            "is_active": forms.CheckboxInput(),

        }

    def __init__(self, *args, **kwargs):

        super().__init__(*args, **kwargs)

        self.fields["name"].required = True

        self.fields["slug"].required = True

        self.fields["icon"].required = False

        self.fields["order"].min_value = 0

        self.fields["order"].max_value = 32767

        self.is_edit = bool(self.instance.pk)

        # Protect existing categories.

        if self.is_edit:

            self.fields["slug"].disabled = True

            self.fields["slug"].help_text = (
                "لا يمكن تغيير المعرف البرمجي بعد إنشاء التصنيف "
                "للمحافظة على تكامل المنصة."
            )

            # Status changes use the dedicated endpoint.

            self.fields.pop("is_active", None)

        else:

            self.fields["slug"].help_text = (
                "استخدم الحروف الإنجليزية الصغيرة والأرقام "
                "والشرطة (-) فقط."
            )


    # ==========================================
    # CATEGORY NAME VALIDATION
    # ==========================================

    def clean_name(self):

        name = self.cleaned_data["name"].strip()

        if not name:

            raise forms.ValidationError(
                "يجب إدخال اسم التصنيف."
            )

        exists = Category.objects.filter(
            name__iexact=name,
        ).exclude(
            pk=self.instance.pk,
        ).exists()

        if exists:

            raise forms.ValidationError(
                "يوجد تصنيف بهذا الاسم بالفعل."
            )

        return name


    # ==========================================
    # CATEGORY SLUG VALIDATION
    # ==========================================

    def clean_slug(self):

        if self.is_edit:

            return self.instance.slug

        slug = self.cleaned_data["slug"].strip().lower()

        if not re.fullmatch(
            r"[a-z0-9]+(?:-[a-z0-9]+)*",
            slug,
        ):

            raise forms.ValidationError(
                "المعرف البرمجي يجب أن يتكون من حروف إنجليزية "
                "صغيرة أو أرقام تفصل بينها شرطة."
            )

        exists = Category.objects.filter(
            slug__iexact=slug,
        ).exclude(
            pk=self.instance.pk,
        ).exists()

        if exists:

            raise forms.ValidationError(
                "المعرف البرمجي مستخدم بالفعل."
            )

        return slug


    # ==========================================
    # CATEGORY ICON VALIDATION
    # ==========================================

    def clean_icon(self):

        icon = self.cleaned_data.get(
            "icon",
            "",
        ).strip()

        if not icon:

            return "bi-grid"

        if not re.fullmatch(
            r"bi-[a-z0-9]+(?:-[a-z0-9]+)*",
            icon,
        ):

            raise forms.ValidationError(
                "يجب استخدام اسم أيقونة Bootstrap صالح، "
                "مثل bi-camera أو bi-grid."
            )

        return icon


    # ==========================================
    # DISPLAY ORDER VALIDATION
    # ==========================================

    def clean_order(self):

        order = self.cleaned_data["order"]

        if not 0 <= order <= 32767:

            raise forms.ValidationError(
                "ترتيب العرض يجب أن يكون بين 0 و32767."
            )

        return order


# ==========================================
# CATEGORY SCHEMA FORM
# ==========================================

class CategorySchemaForm(forms.Form):

    MAX_FIELDS = 30

    MAX_SCHEMA_LENGTH = 50000

    fields_schema = forms.CharField(
        label="الحقول الديناميكية",
        max_length=MAX_SCHEMA_LENGTH,
        widget=forms.HiddenInput(),
        required=True,
    )

    def __init__(self, *args, category, **kwargs):

        super().__init__(*args, **kwargs)

        self.category = category

        self.initial.setdefault(
            "fields_schema",
            json.dumps(
                category.fields_schema,
                ensure_ascii=False,
            ),
        )


    # ==========================================
    # SCHEMA VALIDATION
    # ==========================================

    def clean_fields_schema(self):

        raw_schema = self.cleaned_data["fields_schema"]

        try:

            schema = json.loads(raw_schema)

        except (ValueError, RecursionError):

            raise forms.ValidationError(
                "تعذر قراءة الحقول الديناميكية."
            )

        if not isinstance(schema, list):

            raise forms.ValidationError(
                "مخطط الحقول يجب أن يكون قائمة."
            )

        if len(schema) > self.MAX_FIELDS:

            raise forms.ValidationError(
                f"الحد الأقصى هو {self.MAX_FIELDS} حقلًا."
            )

        normalized_schema = []

        allowed_keys = {
            "name",
            "label",
            "kind",
            "required",
            "help",
        }

        for index, field in enumerate(schema, start=1):

            if not isinstance(field, dict):

                raise forms.ValidationError(
                    f"بيانات الحقل رقم {index} غير صالحة."
                )

            if set(field) - allowed_keys:

                raise forms.ValidationError(
                    f"الحقل رقم {index} يحتوي خصائص غير مدعومة."
                )

            name = field.get("name", "")

            label = field.get("label", "")

            kind = field.get("kind", "")

            required = field.get("required", False)

            help_text = field.get("help", "")

            if not all(
                isinstance(value, str)
                for value in (
                    name,
                    label,
                    kind,
                    help_text,
                )
            ):

                raise forms.ValidationError(
                    f"بيانات الحقل رقم {index} غير صالحة."
                )

            if not isinstance(required, bool):

                raise forms.ValidationError(
                    f"إلزامية الحقل رقم {index} غير صالحة."
                )

            name = name.strip()

            label = label.strip()

            kind = kind.strip()

            help_text = help_text.strip()

            if not re.fullmatch(
                r"[a-z][a-z0-9_]{0,39}",
                name,
            ):

                raise forms.ValidationError(
                    f"الاسم البرمجي للحقل رقم {index} غير صالح."
                )

            if not label or len(label) > 100:

                raise forms.ValidationError(
                    f"عنوان الحقل رقم {index} مطلوب "
                    "ويجب ألا يتجاوز 100 حرف."
                )

            if kind not in {
                "int",
                "decimal",
                "text",
                "bool",
            }:

                raise forms.ValidationError(
                    f"نوع الحقل رقم {index} غير مدعوم."
                )

            if len(help_text) > 300:

                raise forms.ValidationError(
                    f"النص المساعد للحقل رقم {index} "
                    "يجب ألا يتجاوز 300 حرف."
                )

            normalized_field = {
                "name": name,
                "label": label,
                "kind": kind,
                "required": required,
            }

            if help_text:

                normalized_field["help"] = help_text

            normalized_schema.append(
                normalized_field,
            )

        # Reuse existing service validators.

        validate_fields_schema(
            normalized_schema,
        )

        # Protect fields used by core platform logic.

        self.validate_protected_fields(
            normalized_schema,
        )

        # Protect existing service data.

        self.validate_existing_services(
            normalized_schema,
        )

        return normalized_schema


    # ==========================================
    # PROTECT INTEGRATION FIELDS
    # ==========================================

    def validate_protected_fields(self, new_schema):

        protected_fields = {

            "wedding-halls": {
                "max_guests": "int",
            },

            "chalets": {
                "max_guests": "int",
            },

        }

        rules = protected_fields.get(
            self.category.slug,
            {},
        )

        fields_by_name = {
            field["name"]: field
            for field in new_schema
        }

        for name, expected_kind in rules.items():

            field = fields_by_name.get(name)

            if (
                field is None
                or field["kind"] != expected_kind
                or not field.get("required", False)
            ):

                raise forms.ValidationError(
                    f"الحقل {name} مرتبط بمنطق المنصة، "
                    "ولا يمكن حذفه أو تغيير نوعه "
                    "أو جعله اختياريًا."
                )


    # ==========================================
    # EXISTING SERVICES COMPATIBILITY
    # ==========================================

    def validate_existing_services(self, new_schema):

        services = (
            self.category.services.only(
                "id",
                "name",
                "details",
                "status",
            ).order_by("pk")
        )

        incompatible_count = 0

        examples = []

        for service in services.iterator(
            chunk_size=200,
        ):

            try:

                validate_details(
                    new_schema,
                    service.details,
                    require_complete=(
                        service.status
                        == Service.Status.PUBLISHED
                    ),
                )

            except ValidationError as error:

                incompatible_count += 1

                if len(examples) < 5:

                    reasons = "، ".join(
                        error.messages,
                    )

                    examples.append(
                        f"#{service.pk} - "
                        f"{service.name}: {reasons}"
                    )

        if incompatible_count:

            errors = [

                "لا يمكن حفظ التعديلات؛ لأنها "
                f"تتعارض مع بيانات {incompatible_count} "
                "خدمة مرتبطة بهذا التصنيف."

            ]

            errors.extend(examples)

            raise forms.ValidationError(errors)
