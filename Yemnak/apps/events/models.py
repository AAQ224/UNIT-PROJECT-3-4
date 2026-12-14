from django.conf import settings
from django.db import models


class Event(models.Model):
    EVENT_TYPES = [
        ("wedding", "زواج"),
        ("graduation", "حفل تخرج"),
        ("newborn", "مولود جديد"),
        ("engagement", "ملكة وخطوبة"),
        ("family", "اجتماع عائلي"),
        ("other", "مناسبة أخرى"),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="events",
    )
    title = models.CharField(max_length=150)
    event_type = models.CharField(max_length=20, choices=EVENT_TYPES)
    date = models.DateField()
    location = models.CharField(max_length=200)
    guests_count = models.PositiveIntegerField()
    budget = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date"]

    def __str__(self):
        return self.title