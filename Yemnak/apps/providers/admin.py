from django.contrib import admin

from .models import ProviderProfile


@admin.register(ProviderProfile)
class ProviderProfileAdmin(admin.ModelAdmin):
    list_display = (
        "business_name", "user", "city",
        "status", "verification_status", "created_at",
    )
    list_filter = ("status", "verification_status", "city")
    search_fields = ("business_name", "user__username", "phone", "public_email")
    readonly_fields = (
        "created_at", "updated_at",
        "verification_submitted_at", "rejection_reason",
        "verification_updated_at", "verification_updated_by",
        "suspension_reason", "status_updated_at", "status_updated_by",
    )
    raw_id_fields = ("user",)
