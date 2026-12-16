from django.db import models

from .validators import validate_fields_schema


class Category(models.Model):
    name = models.CharField("اسم الفئة", max_length=100)
    slug = models.SlugField("المعرّف", max_length=60, unique=True)
    icon = models.CharField("أيقونة", max_length=50, blank=True, default="bi-grid")
    description = models.TextField("الوصف", blank=True)
    fields_schema = models.JSONField(
        "مخطط حقول الفئة",
        default=list,
        blank=True,
        validators=[validate_fields_schema],
        help_text='قائمة حقول: [{"name": "max_guests", "label": "الحد الأقصى للضيوف", "kind": "int", "required": true}]',
    )
    is_active = models.BooleanField("مفعّلة", default=True)
    order = models.PositiveSmallIntegerField("الترتيب", default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "فئة خدمة"
        verbose_name_plural = "فئات الخدمات"
        ordering = ["order", "name"]

    def __str__(self):
        return self.name
