from django.conf import settings
from django.db import models


class NotificationBroadcast(models.Model):

    class Audience(models.TextChoices):

        ALL = "all", "جميع المستخدمين"

        CUSTOMERS = "customers", "جميع العملاء"

        PROVIDERS = "providers", "جميع مزودي الخدمات"

        INDIVIDUAL = "individual", "مستخدمون محددون"

    confirmation_id = models.UUIDField(
        unique=True,
        null=True,
        blank=True,
        editable=False,
    )

    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="notification_broadcasts",
        verbose_name="المرسل",
    )

    audience = models.CharField(
        max_length=20,
        choices=Audience.choices,
        verbose_name="الفئة المستهدفة",
    )

    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="targeted_broadcasts",
        verbose_name="المستخدم المستهدف",
    )

    title = models.CharField(
        max_length=150,
        verbose_name="عنوان الإشعار",
    )

    message = models.TextField(
        verbose_name="محتوى الإشعار",
    )

    notification_type = models.CharField(
        max_length=20,
        verbose_name="نوع الإشعار",
    )

    recipients_count = models.PositiveIntegerField(
        default=0,
        verbose_name="عدد المستلمين",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="تاريخ الإرسال",
    )

    class Meta:

        ordering = ["-created_at", "-pk"]

        verbose_name = "حملة إشعارات"

        verbose_name_plural = "حملات الإشعارات"

    def __str__(self):

        return self.title


class Notification(models.Model):

    class Type(models.TextChoices):

        GENERAL = "general", "إشعار عام"

        ACCOUNT = "account", "الحساب"

        PROVIDER = "provider", "مزود الخدمة"

        SERVICE = "service", "الخدمات"

        BOOKING = "booking", "الحجوزات"

        EVENT = "event", "المناسبات"

        REVIEW = "review", "التقييمات"

        SYSTEM = "system", "النظام"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
        verbose_name="المستلم",
    )

    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sent_notifications",
        verbose_name="المرسل",
    )

    broadcast = models.ForeignKey(
        NotificationBroadcast,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
        verbose_name="حملة الإشعارات",
    )

    title = models.CharField(
        max_length=150,
        verbose_name="عنوان الإشعار",
    )

    message = models.TextField(
        verbose_name="محتوى الإشعار",
    )

    notification_type = models.CharField(
        max_length=20,
        choices=Type.choices,
        default=Type.GENERAL,
        verbose_name="نوع الإشعار",
    )

    target_url = models.CharField(
        max_length=500,
        blank=True,
        verbose_name="الرابط المرتبط",
    )

    # ==========================================
    # NOTIFICATION DEDUPLICATION
    # ==========================================

    deduplication_key = models.CharField(
        max_length=180,
        null=True,
        blank=True,
        default=None,
        verbose_name="مفتاح منع التكرار",
    )

    is_read = models.BooleanField(
        default=False,
        verbose_name="تمت القراءة",
    )

    read_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="وقت القراءة",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="تاريخ الإنشاء",
    )

    class Meta:

        ordering = ["-created_at", "-pk"]

        verbose_name = "إشعار"

        verbose_name_plural = "الإشعارات"

        indexes = [
            models.Index(
                fields=[
                    "recipient",
                    "is_read",
                    "-created_at",
                ]
            ),
        ]

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "recipient",
                    "deduplication_key",
                ],
                condition=models.Q(
                    deduplication_key__isnull=False,
                ),
                name="unique_notification_recipient_key",
            ),
        ]

    def __str__(self):

        return f"{self.recipient.username} - {self.title}"