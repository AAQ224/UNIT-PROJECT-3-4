from django.conf import settings
from django.db import models

from apps.services.event_maps import validate_event_maps_url


class Event(models.Model):
    EVENT_TYPES = [
        ("wedding", "زواج"),
        ("graduation", "حفل تخرج"),
        ("newborn", "مولود جديد"),
        ("engagement", "ملكة وخطوبة"),
        ("family", "اجتماع عائلي"),
        ("other", "مناسبة أخرى"),
    ]

    VENUE_CHOICES = [
        ("platform", "قاعة أو استراحة من المنصة"),
        ("private", "عندي موقع خاص"),
        ("later", "أحدد الموقع لاحقاً"),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="events",
    )
    title = models.CharField(max_length=150)
    event_type = models.CharField(max_length=20, choices=EVENT_TYPES)
    date = models.DateField()
    city = models.CharField(max_length=100, blank=True, default="")
    venue_choice = models.CharField(
        max_length=20,
        choices=VENUE_CHOICES,
        default="later",
    )
    location = models.CharField(max_length=200, blank=True, default="")
    location_maps_url = models.URLField("رابط موقع المناسبة", max_length=2048, blank=True, default="", validators=[validate_event_maps_url])
    guests_count = models.PositiveIntegerField()
    budget = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    notes = models.TextField(blank=True)
    coordinated_booking = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date"]

    def __str__(self):
        return self.title







class EventNeed(models.Model):
    CATEGORIES = [
        ("venue", "القاعة أو الاستراحة"),
        ("hospitality", "الضيافة والصبابين"),
        ("photography", "التصوير"),
        ("catering", "التموين"),
        ("folk_band", "الفرق الشعبية"),
        ("decoration", "الديكور"),
        ("flowers", "الورود"),
        ("sound_lighting", "الصوت والإضاءة"),
    ]

    STATUS_CHOICES = [
        ("pending", "أقرر لاحقاً"),
        ("needed", "أحتاجها"),
        ("prepared", "جهزتها مسبقاً"),
        ("skipped", "لا أحتاجها"),
    ]

    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name="needs",
    )
    category = models.CharField(max_length=30, choices=CATEGORIES)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
    )

    class Meta:
        unique_together = ["event", "category"]
        ordering = ["id"]

    def __str__(self):
        return f"{self.event.title} - {self.get_category_display()}"


NEEDS_BY_EVENT_TYPE = {
    "wedding": [
        "venue", "hospitality", "photography", "catering",
        "folk_band", "decoration", "flowers", "sound_lighting",
    ],
    "graduation": [
        "venue", "hospitality", "photography", "catering",
        "decoration", "flowers", "sound_lighting",
    ],
    "newborn": [
        "hospitality", "catering", "decoration", "flowers", "photography",
    ],
    "engagement": [
        "venue", "hospitality", "photography", "catering",
        "folk_band", "decoration", "flowers", "sound_lighting",
    ],
    "family": [
        "venue", "hospitality", "catering", "folk_band", "sound_lighting",
    ],
    "other": [
        "venue", "hospitality", "photography", "catering",
        "folk_band", "decoration", "flowers", "sound_lighting",
    ],
}


class EventService(models.Model):
    event = models.ForeignKey(
        "events.Event",
        on_delete=models.CASCADE,
        related_name="selected_services",
    )
    service = models.ForeignKey(
        "services.Service",
        on_delete=models.CASCADE,
        related_name="event_selections",
    )
    quantity = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["event", "service"],
                name="unique_event_selected_service",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1),
                name="event_service_quantity_gte_1",
            ),
        ]

    def __str__(self):
        return f"{self.event_id} - {self.service_id}"






