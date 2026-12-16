from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class ProviderProfile(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "نشط"
        SUSPENDED = "suspended", "موقوف"

    class Verification(models.TextChoices):
        PENDING = "pending", "بانتظار الاعتماد"
        APPROVED = "approved", "معتمد"
        REJECTED = "rejected", "مرفوض"

    # حقول تدخل في حساب اكتمال الملف (بيانات حقيقية فقط).
    COMPLETION_FIELDS = (
        "business_name", "description", "logo", "cover",
        "city", "address", "phone", "coverage_radius_km",
    )

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="provider_profile",
        verbose_name="المستخدم",
    )
    business_name = models.CharField("اسم النشاط التجاري", max_length=120)
    description = models.TextField("وصف النشاط", max_length=1000, blank=True)
    logo = models.ImageField("الشعار", upload_to="providers/logos/", blank=True)
    cover = models.ImageField("صورة الغلاف", upload_to="providers/covers/", blank=True)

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

    phone = models.CharField("رقم التواصل", max_length=15, blank=True)
    public_email = models.EmailField("البريد العام", blank=True)
    instagram = models.URLField("إنستغرام", blank=True)
    x_url = models.URLField("منصة X", blank=True)
    website = models.URLField("الموقع الإلكتروني", blank=True)

    # تتغير من لوحة الأدمن فقط، ولا تظهر في أي فورم للمزوّد.
    status = models.CharField(
        "حالة النشاط", max_length=20,
        choices=Status.choices, default=Status.ACTIVE, db_index=True,
    )
    verification_status = models.CharField(
        "حالة الاعتماد", max_length=20,
        choices=Verification.choices, default=Verification.PENDING, db_index=True,
    )

    # بيانات الاعتماد والإيقاف (العقد 6.4). تتغير عبر دوال التقديم وقرارات الإدارة فقط.
    verification_submitted_at = models.DateTimeField(
        "وقت تقديم الاعتماد", null=True, blank=True,
    )
    rejection_reason = models.TextField("سبب الرفض", blank=True, default="")
    verification_updated_at = models.DateTimeField(
        "وقت قرار الاعتماد", null=True, blank=True,
    )
    verification_updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="processed_provider_verifications",
        verbose_name="منفذ قرار الاعتماد",
    )
    suspension_reason = models.TextField("سبب الإيقاف", blank=True, default="")
    status_updated_at = models.DateTimeField(
        "وقت تغيير حالة النشاط", null=True, blank=True,
    )
    status_updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="processed_provider_statuses",
        verbose_name="منفذ تغيير حالة النشاط",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "ملف مزوّد خدمة"
        verbose_name_plural = "ملفات مزودي الخدمة"
        ordering = ["-created_at"]

    def __str__(self):
        return self.business_name

    @property
    def is_approved(self):
        return (
            self.status == self.Status.ACTIVE
            and self.verification_status == self.Verification.APPROVED
        )

    @property
    def completion_percent(self):
        filled = sum(1 for name in self.COMPLETION_FIELDS if getattr(self, name))
        return int(filled * 100 / len(self.COMPLETION_FIELDS))
