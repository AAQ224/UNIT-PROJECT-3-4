import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.events.models import Event
from apps.services.models import Service


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "بانتظار الموافقة"
        CONFIRMED = "confirmed", "مؤكد"
        REJECTED = "rejected", "مرفوض"
        CANCELLED = "cancelled", "ملغي"
        COMPLETED = "completed", "مكتمل"

    event = models.ForeignKey(
        "events.Event",
        on_delete=models.PROTECT,
        related_name="bookings",
    )
    service = models.ForeignKey(
        "services.Service",
        on_delete=models.PROTECT,
        related_name="bookings",
    )
    submission_id = models.UUIDField(editable=False)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    rejection_reason = models.TextField(blank=True, default="")
    cancellation_reason = models.TextField(blank=True, default="")
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cancelled_bookings",
    )

    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    pricing_unit = models.CharField(max_length=20, choices=Service.PricingUnit.choices)
    quantity = models.PositiveIntegerField()
    total_price = models.DecimalField(max_digits=16, decimal_places=2)
    event_date = models.DateField()
    event_city = models.CharField(max_length=100)
    guests_count = models.PositiveIntegerField()
    venue_choice = models.CharField(max_length=20, choices=Event.VENUE_CHOICES)
    venue_name = models.CharField(max_length=120, blank=True, default="")
    venue_location = models.CharField(max_length=255, blank=True, default="")
    venue_maps_url = models.URLField("رابط موقع الحجز", max_length=2048, blank=True, default="")
    service_name = models.CharField(max_length=120)
    provider_name = models.CharField(max_length=120)
    cancellation_terms = models.TextField(blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1),
                name="booking_quantity_gte_1",
            ),
            models.CheckConstraint(
                condition=Q(guests_count__gte=1),
                name="booking_guests_gte_1",
            ),
            models.CheckConstraint(
                condition=Q(unit_price__gte=0),
                name="booking_unit_price_gte_0",
            ),
            models.CheckConstraint(
                condition=Q(total_price__gte=0),
                name="booking_total_price_gte_0",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["pending", "confirmed", "rejected", "cancelled", "completed"]),
                name="booking_valid_status",
            ),
            models.CheckConstraint(
                condition=Q(pricing_unit__in=["per_event", "per_hour", "per_guest", "per_day", "per_item"]),
                name="booking_valid_pricing_unit",
            ),
            models.UniqueConstraint(
                fields=["event", "service"],
                condition=Q(status__in=["pending", "confirmed", "completed"]),
                name="booking_unique_event_service_active",
            ),
            models.UniqueConstraint(
                fields=["service", "event_date"],
                condition=Q(status__in=["confirmed", "completed"]),
                name="booking_unique_service_day",
            ),
            models.UniqueConstraint(
                fields=["submission_id", "service"],
                name="booking_unique_submission_service",
            ),
            models.CheckConstraint(
                condition=~Q(status="rejected") | ~Q(rejection_reason=""),
                name="booking_rejection_reason_required",
            ),
            models.CheckConstraint(
                condition=~Q(status="cancelled") | ~Q(cancellation_reason=""),
                name="booking_cancel_reason_required",
            ),
        ]
        indexes = [
            models.Index(fields=["event", "status"], name="bkg_event_status_idx"),
            models.Index(fields=["service", "event_date", "status"], name="bkg_service_date_status_idx"),
            models.Index(fields=["status", "created_at"], name="bkg_status_created_idx"),
            models.Index(fields=["event_date"], name="bkg_event_date_idx"),
        ]

    def __str__(self):
        return f"{self.service_name} - {self.get_status_display()}"

class EventDemoPayment(models.Model):
    """One simulated checkout covering a set of accepted bookings."""
    event = models.ForeignKey(Event, on_delete=models.PROTECT, related_name="demo_payments")
    event_title = models.CharField(max_length=150)
    event_date = models.DateField()
    amount = models.DecimalField(max_digits=20, decimal_places=2)
    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(amount__gte=0), name="event_demo_payment_amount_gte_0"),
        ]


class DemoPayment(models.Model):
    """An immutable-by-workflow receipt for simulated money only."""
    booking = models.OneToOneField(
        Booking, on_delete=models.PROTECT, related_name="demo_payment",
    )
    event_payment = models.ForeignKey(
        EventDemoPayment, on_delete=models.PROTECT, null=True, blank=True, related_name="lines",
    )
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(amount__gte=0), name="demo_payment_amount_gte_0"),
        ]

    def __str__(self):
        return f"Demo payment #{self.booking_id}"
