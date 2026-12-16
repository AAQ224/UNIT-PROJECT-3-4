from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from .validators import validate_details, validate_features, validate_fields_schema

MAX_IMAGES_PER_SERVICE = 6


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


class ServiceQuerySet(models.QuerySet):
    def for_provider(self, profile):
        return self.filter(provider=profile)

    def public(self):
        """ما يظهر للعملاء: منشورة، لمزوّد نشط ومعتمد، في فئة مفعّلة."""
        return self.filter(
            status="published",
            provider__status="active",
            provider__verification_status="approved",
            category__is_active=True,
            provider__user__is_active=True,
            provider__user__role="provider",
            provider__user__is_staff=False,
            provider__user__is_superuser=False,
        )


class Service(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "مسودة"
        PUBLISHED = "published", "منشورة"
        ARCHIVED = "archived", "مؤرشفة"

    class PricingUnit(models.TextChoices):
        PER_EVENT = "per_event", "للمناسبة"
        PER_HOUR = "per_hour", "للساعة"
        PER_GUEST = "per_guest", "للشخص"
        PER_DAY = "per_day", "لليوم"
        PER_ITEM = "per_item", "للقطعة"

    provider = models.ForeignKey(
        "providers.ProviderProfile",
        on_delete=models.CASCADE,
        related_name="services",
        verbose_name="المزوّد",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="services",
        verbose_name="الفئة",
    )
    name = models.CharField("اسم الخدمة", max_length=120)
    description = models.TextField("الوصف", max_length=1500)
    base_price = models.DecimalField(
        "السعر الأساسي", max_digits=10, decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )
    pricing_unit = models.CharField(
        "وحدة التسعير", max_length=20, choices=PricingUnit.choices,
    )
    capacity = models.PositiveIntegerField("السعة", null=True, blank=True)

    city = models.CharField("المدينة", max_length=60, blank=True)
    address = models.CharField("العنوان", max_length=255, blank=True)
    latitude = models.DecimalField(
        "خط العرض", max_digits=9, decimal_places=6, null=True, blank=True,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    longitude = models.DecimalField(
        "خط الطول", max_digits=9, decimal_places=6, null=True, blank=True,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )
    coverage_radius_km = models.PositiveIntegerField(
        "نطاق التغطية (كم)", null=True, blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(500)],
    )

    details = models.JSONField("تفاصيل الفئة", default=dict, blank=True)
    features = models.JSONField(
        "المميزات", default=list, blank=True, validators=[validate_features],
    )
    booking_terms = models.TextField("شروط الحجز", blank=True)
    cancellation_terms = models.TextField("شروط الإلغاء", blank=True)

    status = models.CharField(
        "حالة النشر", max_length=20,
        choices=Status.choices, default=Status.DRAFT, db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ServiceQuerySet.as_manager()

    class Meta:
        verbose_name = "خدمة"
        verbose_name_plural = "الخدمات"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "name"], name="unique_service_name_per_provider",
            ),
            models.CheckConstraint(
                condition=Q(base_price__gte=0), name="service_price_non_negative",
            ),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        super().clean()
        if self.category_id:
            try:
                validate_details(
                    self.category.fields_schema,
                    self.details,
                    require_complete=self.status == self.Status.PUBLISHED,
                )
            except ValidationError as error:
                raise ValidationError({"details": error.messages})

        from .pricing import CAPACITY_REQUIRED_SLUGS, resolve_capacity

        slug = self.category.slug if self.category_id else ""
        try:
            resolve_capacity(
                capacity=self.capacity,
                max_guests=(self.details or {}).get("max_guests"),
                required=(
                    self.status == self.Status.PUBLISHED
                    and slug in CAPACITY_REQUIRED_SLUGS
                ),
            )
        except ValidationError as error:
            raise ValidationError({
                ("capacity" if field == "capacity" else "details"): messages
                for field, messages in error.message_dict.items()
            })

    def has_bookings(self):
        """هل للخدمة حجوزات فعلية؟ يُحسب accessor الحجوزات فقط (العقد §5.3)."""
        manager = getattr(self, "bookings", None)
        return manager is not None and manager.exists()

    @property
    def cover_image(self):
        images = list(self.images.all())
        return next((i for i in images if i.is_cover), images[0] if images else None)


class ServiceImage(models.Model):
    service = models.ForeignKey(
        Service, on_delete=models.CASCADE, related_name="images",
        verbose_name="الخدمة",
    )
    image = models.ImageField("الصورة", upload_to="services/images/")
    alt_text = models.CharField("النص البديل", max_length=150, blank=True)
    order = models.PositiveSmallIntegerField("الترتيب", default=0)
    is_cover = models.BooleanField("صورة الغلاف", default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "صورة خدمة"
        verbose_name_plural = "صور الخدمات"
        ordering = ["order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["service"],
                condition=Q(is_cover=True),
                name="one_cover_image_per_service",
            ),
        ]

    def __str__(self):
        return f"{self.service} #{self.pk}"

    def clean(self):
        super().clean()
        if self._state.adding and self.service_id:
            if self.service.images.count() >= MAX_IMAGES_PER_SERVICE:
                raise ValidationError(
                    f"الحد الأقصى {MAX_IMAGES_PER_SERVICE} صور لكل خدمة."
                )


class ServiceAvailability(models.Model):
    class State(models.TextChoices):
        AVAILABLE = "available", "متاح"
        BLOCKED = "blocked", "محظور"

    service = models.ForeignKey(
        Service, on_delete=models.CASCADE, related_name="availability",
        verbose_name="الخدمة",
    )
    date = models.DateField("التاريخ")
    state = models.CharField("الحالة", max_length=20, choices=State.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "توفر خدمة"
        verbose_name_plural = "توفر الخدمات"
        ordering = ["date"]
        constraints = [
            models.UniqueConstraint(
                fields=["service", "date"], name="unique_availability_per_day",
            ),
        ]

    def __str__(self):
        return f"{self.service} - {self.date} ({self.state})"
