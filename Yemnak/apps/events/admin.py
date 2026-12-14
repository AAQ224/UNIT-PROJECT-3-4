from django.contrib import admin

from .models import Event


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "event_type", "owner", "date", "guests_count", "budget")
    list_filter = ("event_type", "date")
    search_fields = ("title", "location", "owner__username")