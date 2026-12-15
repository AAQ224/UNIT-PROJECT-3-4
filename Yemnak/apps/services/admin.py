from django.contrib import admin

from .models import Category, Service, ServiceAvailability, ServiceImage


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_active", "order")
    list_editable = ("is_active", "order")
    list_filter = ("is_active",)
    search_fields = ("name", "slug")
    readonly_fields = ("created_at", "updated_at")


class ServiceImageInline(admin.TabularInline):
    model = ServiceImage
    extra = 0


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ("name", "provider", "category", "base_price", "status", "created_at")
    list_filter = ("status", "category")
    search_fields = ("name", "provider__business_name")
    readonly_fields = ("created_at", "updated_at")
    raw_id_fields = ("provider",)
    inlines = [ServiceImageInline]


@admin.register(ServiceAvailability)
class ServiceAvailabilityAdmin(admin.ModelAdmin):
    list_display = ("service", "date", "state")
    list_filter = ("state",)
    raw_id_fields = ("service",)
