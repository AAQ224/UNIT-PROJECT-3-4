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
    readonly_fields = ("created_at", "updated_at")
    raw_id_fields = ("user",)
