
from decimal import Decimal
import hashlib

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.core.cache import cache
from django.db import models, transaction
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


# ==========================================
# SERVICE QUERYSET
# ==========================================

class ServiceQuerySet(models.QuerySet):

    def for_provider(self, profile):
        return self.filter(provider=profile)

    def public(self):
        """
        الخدمات المؤهلة للظهور والحجز لدى العملاء.

        حالة النشر مستقلة عن الحالة الرقابية.
        """
        return self.filter(
            status="published",
            moderation_status="active",
            provider__status="active",
            provider__verification_status="approved",
            category__is_active=True,
            provider__user__is_active=True,
            provider__user__role="provider",
            provider__user__is_staff=False,
            provider__user__is_superuser=False,
        )

    def administratively_active(self):
        return self.filter(
            moderation_status="active",
        )

    def administratively_suspended(self):
        return self.filter(
            moderation_status="suspended",
        )


# ==========================================
# SERVICE MODEL
# ==========================================

class Service(models.Model):

    class Status(models.TextChoices):
        DRAFT = "draft", "مسودة"
        PUBLISHED = "published", "منشورة"
        ARCHIVED = "archived", "مؤرشفة"

    class ModerationStatus(models.TextChoices):
        ACTIVE = "active", "نشطة رقابياً"
        SUSPENDED = "suspended", "موقوفة إدارياً"

    class PricingUnit(models.TextChoices):
        PER_EVENT = "per_event", "للمناسبة"
        PER_HOUR = "per_hour", "للساعة"
        PER_GUEST = "per_guest", "للشخص"
        PER_DAY = "per_day", "لليوم"
        PER_ITEM = "per_item", "للقطعة"

    # ======================================
    # SERVICE IDENTITY
    # ======================================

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

    name = models.CharField(
        "اسم الخدمة",
        max_length=120,
    )

    description = models.TextField(
        "الوصف",
        max_length=1500,
    )

    # ======================================
    # PRICING AND CAPACITY
    # ======================================

    base_price = models.DecimalField(
        "السعر الأساسي",
        max_digits=10,
        decimal_places=2,
        validators=[
            MinValueValidator(Decimal("0")),
        ],
    )

    pricing_unit = models.CharField(
        "وحدة التسعير",
        max_length=20,
        choices=PricingUnit.choices,
    )

    capacity = models.PositiveIntegerField(
        "السعة",
        null=True,
        blank=True,
    )

    # ======================================
    # LOCATION
    # ======================================

    city = models.CharField(
        "المدينة",
        max_length=60,
        blank=True,
    )

    address = models.CharField(
        "العنوان",
        max_length=255,
        blank=True,
    )

    latitude = models.DecimalField(
        "خط العرض",
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[
            MinValueValidator(-90),
            MaxValueValidator(90),
        ],
    )

    longitude = models.DecimalField(
        "خط الطول",
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[
            MinValueValidator(-180),
            MaxValueValidator(180),
        ],
    )

    coverage_radius_km = models.PositiveIntegerField(
        "نطاق التغطية (كم)",
        null=True,
        blank=True,
        validators=[
            MinValueValidator(1),
            MaxValueValidator(500),
        ],
    )

    # ======================================
    # DETAILS AND TERMS
    # ======================================

    details = models.JSONField(
        "تفاصيل الفئة",
        default=dict,
        blank=True,
    )

    features = models.JSONField(
        "المميزات",
        default=list,
        blank=True,
        validators=[validate_features],
    )

    booking_terms = models.TextField(
        "شروط الحجز",
        blank=True,
    )

    cancellation_terms = models.TextField(
        "شروط الإلغاء",
        blank=True,
    )

    # ======================================
    # PROVIDER PUBLICATION STATUS
    # ======================================

    status = models.CharField(
        "حالة النشر",
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )

    # ======================================
    # ADMINISTRATIVE MODERATION
    # ======================================

    moderation_status = models.CharField(
        "الحالة الرقابية",
        max_length=20,
        choices=ModerationStatus.choices,
        default=ModerationStatus.ACTIVE,
        db_index=True,
        editable=False,
    )

    moderation_reason = models.TextField(
        "سبب القرار الرقابي",
        max_length=1000,
        blank=True,
        default="",
        editable=False,
    )

    moderated_at = models.DateTimeField(
        "تاريخ آخر قرار رقابي",
        null=True,
        blank=True,
        editable=False,
    )

    moderated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="moderated_services",
        verbose_name="المسؤول عن آخر قرار رقابي",
        null=True,
        blank=True,
        editable=False,
    )

    # ======================================
    # TIMESTAMPS
    # ======================================

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    objects = ServiceQuerySet.as_manager()

    class Meta:
        verbose_name = "خدمة"
        verbose_name_plural = "الخدمات"
        ordering = ["-created_at"]

        constraints = [

            models.UniqueConstraint(
                fields=["provider", "name"],
                name="unique_service_name_per_provider",
            ),

            models.CheckConstraint(
                condition=Q(base_price__gte=0),
                name="service_price_non_negative",
            ),

            # Reject unsupported moderation states.
            models.CheckConstraint(
                condition=Q(
                    moderation_status__in=[
                        "active",
                        "suspended",
                    ],
                ),
                name="service_valid_moderation_status",
            ),

            # Suspended services must have a reason
            # and a recorded decision timestamp.
            models.CheckConstraint(
                condition=(
                    Q(moderation_status="active")
                    |
                    (
                        Q(moderation_status="suspended")
                        & ~Q(moderation_reason="")
                        & Q(moderated_at__isnull=False)
                    )
                ),
                name="service_suspension_requires_decision",
            ),

        ]

    def __str__(self):
        return self.name

    # ======================================
    # SERVICE VALIDATION
    # ======================================

    def clean(self):

        super().clean()

        if self.category_id:

            try:

                validate_details(
                    self.category.fields_schema,
                    self.details,
                    require_complete=(
                        self.status
                        == self.Status.PUBLISHED
                    ),
                )

            except ValidationError as error:

                raise ValidationError({
                    "details": error.messages,
                })

        from .pricing import (
            CAPACITY_REQUIRED_SLUGS,
            resolve_capacity,
        )

        slug = (
            self.category.slug
            if self.category_id
            else ""
        )

        try:

            resolve_capacity(
                capacity=self.capacity,
                max_guests=(
                    self.details or {}
                ).get("max_guests"),
                required=(
                    self.status == self.Status.PUBLISHED
                    and slug in CAPACITY_REQUIRED_SLUGS
                ),
            )

        except ValidationError as error:

            raise ValidationError({

                (
                    "capacity"
                    if field == "capacity"
                    else "details"
                ): messages

                for field, messages
                in error.message_dict.items()

            })

        if self.is_administratively_suspended:

            errors = {}

            if not (self.moderation_reason or "").strip():

                errors["moderation_reason"] = (
                    "سبب الإيقاف الإداري إلزامي."
                )

            if self.moderated_at is None:

                errors["moderated_at"] = (
                    "يجب تسجيل تاريخ قرار الإيقاف."
                )

            if errors:
                raise ValidationError(errors)

    # ======================================
    # MODERATION PROPERTIES
    # ======================================

    @property
    def is_administratively_suspended(self):

        return (
            self.moderation_status
            == self.ModerationStatus.SUSPENDED
        )

    @property
    def is_administratively_active(self):

        return (
            self.moderation_status
            == self.ModerationStatus.ACTIVE
        )

    # ======================================
    # BOOKING RELATION
    # ======================================

    def has_bookings(self):
        """
        هل للخدمة حجوزات فعلية؟

        يُحسب accessor الحجوزات فقط
        وفق عقد التكامل.
        """

        manager = getattr(
            self,
            "bookings",
            None,
        )

        return (
            manager is not None
            and manager.exists()
        )

    # ======================================
    # COVER IMAGE
    # ======================================

    @property
    def cover_image(self):

        images = list(
            self.images.all()
        )

        return next(
            (
                image
                for image in images
                if image.is_cover
            ),
            images[0] if images else None,
        )


# ==========================================
# SERVICE IMAGE MODEL
# ==========================================

class ServiceImage(models.Model):

    service = models.ForeignKey(
        Service,
        on_delete=models.CASCADE,
        related_name="images",
        verbose_name="الخدمة",
    )

    image = models.ImageField(
        "الصورة",
        upload_to="services/images/",
    )

    thumbnail = models.ImageField(
        "صورة مصغرة", upload_to="services/thumbnails/", blank=True,
        max_length=150, editable=False,
    )

    alt_text = models.CharField(
        "النص البديل",
        max_length=150,
        blank=True,
    )

    order = models.PositiveSmallIntegerField(
        "الترتيب",
        default=0,
    )

    is_cover = models.BooleanField(
        "صورة الغلاف",
        default=False,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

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

    @property
    def card_url(self):
        field = self.thumbnail or self.image
        if not field:
            return ""
        if settings.DEBUG:
            return field.url
        key = "service-image-url:" + hashlib.sha256(field.name.encode()).hexdigest()
        # Reuse a signed URL for 15 minutes, well below its 60-minute validity.
        return cache.get_or_set(key, lambda: field.url, timeout=900)

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        new_upload = bool(self.image and not self.image._committed and
                          (update_fields is None or "image" in update_fields))
        previous = self.thumbnail.name if new_upload and self.thumbnail else ""
        if new_upload:
            self.thumbnail = ""
            if update_fields is not None:
                kwargs["update_fields"] = set(update_fields) | {"thumbnail"}
        super().save(*args, **kwargs)
        if new_upload:
            from .thumbnails import generate_thumbnail
            using, pk = self._state.db, self.pk
            if previous:
                storage = self.thumbnail.storage
                transaction.on_commit(lambda: storage.delete(previous), using=using, robust=True)
            original_name = self.image.name

            def create_thumbnail():
                name = generate_thumbnail(pk, using)
                if name and self.image.name == original_name:
                    self.thumbnail.name = name

            transaction.on_commit(create_thumbnail, using=using, robust=True)

    def clean(self):

        super().clean()

        if self._state.adding and self.service_id:

            if (
                self.service.images.count()
                >= MAX_IMAGES_PER_SERVICE
            ):

                raise ValidationError(
                    f"الحد الأقصى "
                    f"{MAX_IMAGES_PER_SERVICE} "
                    f"صور لكل خدمة."
                )


# ==========================================
# SERVICE AVAILABILITY MODEL
# ==========================================

class ServiceAvailability(models.Model):

    class State(models.TextChoices):
        AVAILABLE = "available", "متاح"
        BLOCKED = "blocked", "محظور"

    service = models.ForeignKey(
        Service,
        on_delete=models.CASCADE,
        related_name="availability",
        verbose_name="الخدمة",
    )

    date = models.DateField("التاريخ")

    state = models.CharField(
        "الحالة",
        max_length=20,
        choices=State.choices,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        verbose_name = "توفر خدمة"
        verbose_name_plural = "توفر الخدمات"
        ordering = ["date"]

        constraints = [

            models.UniqueConstraint(
                fields=["service", "date"],
                name="unique_availability_per_day",
            ),

        ]

    def __str__(self):

        return (
            f"{self.service} - "
            f"{self.date} "
            f"({self.state})"
        )
